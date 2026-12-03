from sqlalchemy import Float, cast, func, literal, select, union_all

from nexusrag.models.documents import (
    SEARCH_LANGUAGE, Document, DocumentChunk, DocumentCollection, DocumentVersion, IngestionJob, chunk_search_vector,
)
from nexusrag.repositories.document_queries import published_search_filters
from nexusrag.repositories.embedding_queries import ranking_statement

RRF_CONSTANT = 60
SOURCE_COLUMNS = (
    "document_id", "collection_id", "title", "collection", "version_id", "version_number",
    "chunk_id", "chunk_position", "start_offset", "end_offset", "source", "excerpt",
)


def any_lexeme_query(language, vector):
    terms = func.unnest(func.tsvector_to_array(vector)).column_valued("term")
    lexemes = select(func.string_agg(func.quote_literal(terms), " | ")).scalar_subquery()
    return func.to_tsquery(language, lexemes)


def keyword_statement(actor, query, limit, collection_id=None, document_id=None):
    # PostgreSQL-normalized lexemes allow a partial match on natural-language questions.
    tsquery = any_lexeme_query(SEARCH_LANGUAGE, chunk_search_vector(query))
    vector = chunk_search_vector(DocumentChunk.text)
    score = func.ts_rank_cd(vector, tsquery).label("keyword_score")
    best = select(
        Document.id.label("document_id"), Document.collection_id, Document.title,
        DocumentCollection.name.label("collection"), DocumentVersion.id.label("version_id"),
        DocumentVersion.number.label("version_number"), DocumentChunk.id.label("chunk_id"),
        DocumentChunk.position.label("chunk_position"), literal(0).label("start_offset"),
        func.char_length(DocumentChunk.text).label("end_offset"), DocumentChunk.source,
        DocumentChunk.text.label("excerpt"), score,
    ).select_from(DocumentChunk).join(
        DocumentVersion, DocumentVersion.id == DocumentChunk.version_id,
    ).join(Document, Document.current_version_id == DocumentVersion.id).join(
        DocumentCollection, DocumentCollection.id == Document.collection_id,
    ).join(IngestionJob, IngestionJob.version_id == DocumentVersion.id).where(
        *published_search_filters(actor, collection_id, document_id), vector.bool_op("@@")(tsquery),
    ).distinct(DocumentVersion.id).order_by(DocumentVersion.id, score.desc(), DocumentChunk.id).subquery()
    return select(best).order_by(best.c.keyword_score.desc(), best.c.chunk_id).limit(limit)


def ranked_branch(candidates, order, channel):
    return select(
        *(candidates.c[name] for name in SOURCE_COLUMNS),
        literal(channel).label("channel"),
        func.row_number().over(order_by=order).label("rank"),
    )


def hybrid_statement(actor, query, vector, top_k, collection_id=None, document_id=None):
    depth = max(20, 4 * top_k)
    keywords = keyword_statement(actor, query, depth, collection_id, document_id).subquery()
    semantic = ranking_statement(actor, vector, depth, collection_id, document_id, per_version=True).subquery()
    candidates = union_all(
        ranked_branch(keywords, (keywords.c.keyword_score.desc(), keywords.c.chunk_id), "keyword"),
        ranked_branch(semantic, (semantic.c.distance, semantic.c.passage_id), "semantic"),
    ).cte("ranked_sources")

    # Keep one source per version. Within a version present the semantic passage when available.
    version = candidates.c.version_id
    semantic_rank = func.min(candidates.c.rank).filter(candidates.c.channel == "semantic").over(partition_by=version)
    keyword_rank = func.min(candidates.c.rank).filter(candidates.c.channel == "keyword").over(partition_by=version)
    fused = select(
        *(candidates.c[name] for name in SOURCE_COLUMNS),
        func.sum(1.0 / cast(RRF_CONSTANT + candidates.c.rank, Float)).over(partition_by=version).label("rrf_score"),
        semantic_rank.label("semantic_rank"), keyword_rank.label("keyword_rank"),
        func.row_number().over(
            partition_by=version, order_by=(candidates.c.channel == "semantic").desc(),
        ).label("source_order"),
    ).subquery()
    return select(
        *(fused.c[name] for name in SOURCE_COLUMNS), fused.c.rrf_score, fused.c.semantic_rank, fused.c.keyword_rank,
    ).where(fused.c.source_order == 1).order_by(
        fused.c.rrf_score.desc(), fused.c.semantic_rank.nulls_last(), fused.c.keyword_rank.nulls_last(), fused.c.version_id,
    ).limit(top_k)


def search_keyword(db, actor, query, top_k, collection_id=None, document_id=None):
    return db.execute(keyword_statement(actor, query, top_k, collection_id, document_id)).mappings().all()


def search_hybrid(db, actor, query, vector, top_k, collection_id=None, document_id=None):
    return db.execute(hybrid_statement(actor, query, vector, top_k, collection_id, document_id)).mappings().all()
