from sqlalchemy import Uuid, any_, cast, exists, func, literal, select, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from nexusrag.embeddings.profile import DIMENSION, MODEL_ID, MODEL_REVISION, PREPROCESSING_VERSION
from nexusrag.models.documents import Document, DocumentChunk, DocumentCollection, DocumentVersion, IngestionJob
from nexusrag.models.embeddings import EmbeddingJob, EmbeddingPassage
from nexusrag.repositories.document_queries import published_search_filters


def profile():
    return (
        EmbeddingJob.model_id == MODEL_ID,
        EmbeddingJob.model_revision == MODEL_REVISION,
        EmbeddingJob.preprocessing_version == PREPROCESSING_VERSION,
        EmbeddingJob.dimension == DIMENSION,
    )


def database_ready(db: Session) -> bool:
    return bool(db.scalar(text("""
        SELECT to_regclass('embedding_jobs') IS NOT NULL
           AND to_regclass('embedding_passages') IS NOT NULL
           AND EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')
    """)))


def enqueue_current(db: Session, limit: int) -> int:
    candidates = select(
        func.gen_random_uuid(), Document.current_version_id, literal(MODEL_ID), literal(MODEL_REVISION),
        literal(PREPROCESSING_VERSION), literal(DIMENSION),
    ).join(IngestionJob, IngestionJob.version_id == Document.current_version_id).where(
        Document.archived_at.is_(None), IngestionJob.state == "ready",
        ~exists().where(EmbeddingJob.version_id == Document.current_version_id, *profile()),
    ).order_by(Document.id).limit(limit)
    statement = insert(EmbeddingJob).from_select(
        ["id", "version_id", "model_id", "model_revision", "preprocessing_version", "dimension"], candidates,
    ).on_conflict_do_nothing(constraint="uq_embedding_job_profile").returning(EmbeddingJob.id)
    return len(db.scalars(statement).all())


def passage_filters(actor, collection_id, document_id):
    return [*published_search_filters(actor, collection_id, document_id), EmbeddingJob.state == "ready", *profile()]


def published_passages(actor, collection_id, document_id):
    return select(
        EmbeddingPassage.id.label("passage_id"), Document.id.label("document_id"), Document.title,
        Document.collection_id, DocumentCollection.name.label("collection"), DocumentVersion.id.label("version_id"),
        DocumentVersion.number.label("version_number"), DocumentChunk.id.label("chunk_id"),
        DocumentChunk.position.label("chunk_position"), EmbeddingPassage.position.label("passage_position"),
        EmbeddingPassage.start_offset, EmbeddingPassage.end_offset, DocumentChunk.source,
        func.substr(DocumentChunk.text, EmbeddingPassage.start_offset + 1,
                    EmbeddingPassage.end_offset - EmbeddingPassage.start_offset).label("excerpt"),
    ).select_from(EmbeddingPassage).join(
        EmbeddingJob, EmbeddingJob.id == EmbeddingPassage.job_id,
    ).join(DocumentChunk, DocumentChunk.id == EmbeddingPassage.chunk_id).join(
        DocumentVersion, DocumentVersion.id == EmbeddingPassage.version_id,
    ).join(Document, Document.current_version_id == DocumentVersion.id).join(
        DocumentCollection, DocumentCollection.id == Document.collection_id,
    ).join(IngestionJob, IngestionJob.version_id == DocumentVersion.id).where(
        *passage_filters(actor, collection_id, document_id),
    )


def ranking_statement(actor, vector, top_k, collection_id=None, document_id=None, *, approximate=False, per_version=False):
    candidates = published_passages(actor, collection_id, document_id)

    if approximate:
        eligible = select(func.array_agg(EmbeddingJob.id)).select_from(EmbeddingJob).join(
            Document, Document.current_version_id == EmbeddingJob.version_id,
        ).join(DocumentCollection, DocumentCollection.id == Document.collection_id).join(
            IngestionJob, IngestionJob.version_id == EmbeddingJob.version_id,
        ).where(*passage_filters(actor, collection_id, document_id)).scalar_subquery()
        distance = EmbeddingPassage.embedding.cosine_distance(vector)
        nearest = select(EmbeddingPassage.id, distance.label("distance")).where(
            EmbeddingPassage.job_id == any_(cast(eligible, ARRAY(Uuid))),
        ).order_by(distance).limit(top_k).cte("nearest_allowed")
        return candidates.join(nearest, nearest.c.id == EmbeddingPassage.id).add_columns(nearest.c.distance).order_by(nearest.c.distance, nearest.c.id)
    authorized = candidates.add_columns(EmbeddingPassage.embedding).cte("authorized_passages").prefix_with("MATERIALIZED")
    distance = authorized.c.embedding.cosine_distance(vector).label("distance")
    public_columns = [column for column in authorized.c if column.key != "embedding"]
    ranked = select(*public_columns, distance)
    if per_version:
        best = ranked.distinct(authorized.c.version_id).order_by(
            authorized.c.version_id, distance, authorized.c.passage_id,
        ).subquery()
        return select(best).order_by(best.c.distance, best.c.passage_id).limit(top_k)
    return ranked.order_by(distance, authorized.c.passage_id).limit(top_k)


def search_passages(db, actor, vector, top_k, collection_id=None, document_id=None, *, approximate=False):
    if approximate:
        # Internal evaluation only. Iterative scan can continue past up-front scope exclusions.
        db.execute(text("SET LOCAL hnsw.iterative_scan = 'strict_order'"))
    statement = ranking_statement(actor, vector, top_k, collection_id, document_id, approximate=approximate)
    return db.execute(statement).mappings().all()


def verify_passages(db, actor, passage_ids, collection_id, document_id):
    statement = published_passages(actor, collection_id, document_id).where(EmbeddingPassage.id.in_(passage_ids))
    return {row["passage_id"]: row for row in db.execute(statement).mappings()}
