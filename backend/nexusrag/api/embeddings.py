from datetime import UTC, datetime
from time import perf_counter
from typing import Annotated
from uuid import UUID

from anyio import fail_after
from fastapi import APIRouter, Depends, Request
from pydantic import ValidationError
from sqlalchemy import and_, func, select

from nexusrag.api.dependencies import AuthSettings, Db, request_id, require_permission
from nexusrag.embeddings.profile import DIMENSION, MODEL_ID, MODEL_REVISION, PREPROCESSING_VERSION
from nexusrag.errors import ApiError
from nexusrag.models.documents import Document, DocumentCollection
from nexusrag.models.embeddings import EmbeddingJob
from nexusrag.models.identity import User
from nexusrag.repositories import document_queries as documents
from nexusrag.repositories.embedding_queries import database_ready, enqueue_current, profile, search_passages
from nexusrag.schemas.embeddings import (
    BackfillReceipt, EmbeddingReadiness, IndexingStats, IndexingStatus, RankedResults, SemanticHit, SemanticQuery,
    SemanticResults,
)
from nexusrag.security.permissions import Permission
from nexusrag.services.audit import record_event
from nexusrag.services.retrieval import current_search_actor, encode_query, normalized_query, ranked_search

router = APIRouter(tags=["Semantic retrieval"])
Read = Annotated[User, Depends(require_permission(Permission.DOCUMENT_READ))]
Manage = Annotated[User, Depends(require_permission(Permission.DOCUMENT_MANAGE))]
Admin = Annotated[User, Depends(require_permission(Permission.EMBEDDINGS_MANAGE, mutation=True))]
SEARCH_BODY = {"requestBody": {"required": True, "content": {"application/json": {"schema": SemanticQuery.model_json_schema()}}}}


def require_index(db, settings) -> None:
    if not settings.embeddings_enabled or not database_ready(db):
        raise ApiError(503, "embedding_index_unavailable", "The embedding index is unavailable.")


def validate_result_limit(body: SemanticQuery, settings) -> None:
    if body.top_k > settings.semantic_max_top_k:
        raise ApiError(422, "invalid_semantic_top_k", "Choose a result count within the configured limit.")


@router.get("/semantic/readiness")
def readiness(request: Request, settings: AuthSettings, db: Db, _actor: Read) -> EmbeddingReadiness:
    model = request.app.state.embedding_model
    if not settings.embeddings_enabled:
        state = "disabled"
    elif not database_ready(db):
        state = "database_unavailable"
    elif model.loaded:
        state = "loaded"
    elif not model.assets_present() or model.load_failed:
        state = "model_unavailable"
    else:
        state = "available"
    return EmbeddingReadiness(state=state, model_id=MODEL_ID, model_revision=MODEL_REVISION,
                              preprocessing_version=PREPROCESSING_VERSION, dimension=DIMENSION, max_top_k=settings.semantic_max_top_k)


async def search_body(request: Request, _actor: Read) -> SemanticQuery:
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
        raise ApiError(415, "invalid_search_content_type", "Send the search request as JSON.")
    data = bytearray()
    try:
        with fail_after(8):
            async for part in request.stream():
                if len(data) + len(part) > 8192:
                    raise ApiError(413, "search_body_too_large", "The search request is too large.")
                data.extend(part)
        return SemanticQuery.model_validate_json(data)
    except ValidationError:
        raise ApiError(422, "invalid_semantic_query", "Check the query, filters, and result count.") from None
    except TimeoutError:
        raise ApiError(408, "search_body_timeout", "The search request timed out.") from None


@router.post("/semantic/search", openapi_extra=SEARCH_BODY)
def search(body: Annotated[SemanticQuery, Depends(search_body)], request: Request, settings: AuthSettings, db: Db, actor: Read) -> SemanticResults:
    require_index(db, settings)
    validate_result_limit(body, settings)
    start = perf_counter()
    vector = encode_query(request.app.state.embedding_model, normalized_query(body.query))
    actor = current_search_actor(db, actor.id)
    rows = search_passages(db, actor, vector, body.top_k, body.collection_id, body.document_id)
    results = []
    for row in rows:
        values = dict(row)
        similarity = 1.0 - values.pop("distance")
        results.append(SemanticHit(**values, similarity=max(-1.0, min(1.0, similarity))))
    return SemanticResults(results=results, latency_ms=round((perf_counter() - start) * 1000, 2))


@router.post("/hybrid/search", openapi_extra=SEARCH_BODY)
def hybrid_search(
    body: Annotated[SemanticQuery, Depends(search_body)], request: Request, settings: AuthSettings, db: Db, actor: Read,
) -> RankedResults:
    require_index(db, settings)
    validate_result_limit(body, settings)
    start = perf_counter()
    results = ranked_search(db, actor.id, body, request.app.state.embedding_model)
    return RankedResults(results=results, latency_ms=round((perf_counter() - start) * 1000, 2))


@router.post("/keyword/search", openapi_extra=SEARCH_BODY)
def keyword_search(
    body: Annotated[SemanticQuery, Depends(search_body)], settings: AuthSettings, db: Db, actor: Read,
) -> RankedResults:
    validate_result_limit(body, settings)
    start = perf_counter()
    results = ranked_search(db, actor.id, body)
    return RankedResults(results=results, latency_ms=round((perf_counter() - start) * 1000, 2))


@router.get("/semantic/stats")
def stats(settings: AuthSettings, db: Db, actor: Read) -> IndexingStats:
    if not settings.embeddings_enabled or not database_ready(db):
        return IndexingStats(enabled=False)
    state = func.coalesce(EmbeddingJob.state, "pending")
    rows = db.execute(select(state, func.count()).select_from(Document).join(DocumentCollection).outerjoin(
        EmbeddingJob, and_(EmbeddingJob.version_id == Document.current_version_id, *profile()),
    ).where(Document.current_version_id.is_not(None), Document.archived_at.is_(None),
            documents.scope_query(Document, actor), documents.scope_query(DocumentCollection, actor)).group_by(state))
    return IndexingStats(enabled=True, **{name: count for name, count in rows})


def status_view(settings, item, job, actor) -> IndexingStatus:
    if item.current_version_id is None:
        return IndexingStatus(state="awaiting_ingestion", max_attempts=settings.embedding_max_attempts)
    if job is None:
        return IndexingStatus(state="pending", version_id=item.current_version_id, max_attempts=settings.embedding_max_attempts)
    return IndexingStatus(
        version_id=item.current_version_id, state=job.state, attempts=job.attempts,
        max_attempts=settings.embedding_max_attempts, passage_count=job.passage_count if job.state == "ready" else 0,
        error_code=job.error_code, can_retry=(item.archived_at is None and job.state == "failed"
                                             and job.attempts < settings.embedding_max_attempts and documents.can_manage(item, actor)),
    )


def current_job(db, item, *, lock=False):
    query = select(EmbeddingJob).where(EmbeddingJob.version_id == item.current_version_id, *profile())
    return db.scalar(query.with_for_update() if lock else query)


@router.get("/documents/{document_id}/indexing")
def document_indexing(document_id: UUID, request: Request, settings: AuthSettings, db: Db, actor: Read) -> IndexingStatus:
    item = documents.scoped_document(db, actor, document_id, request_id(request))
    if not settings.embeddings_enabled or not database_ready(db):
        return IndexingStatus(state="disabled", max_attempts=settings.embedding_max_attempts)
    return status_view(settings, item, current_job(db, item), actor)


@router.post("/documents/{document_id}/indexing/retry", status_code=202)
def retry(document_id: UUID, request: Request, settings: AuthSettings, db: Db, actor: Manage) -> IndexingStatus:
    require_index(db, settings)
    item = documents.scoped_document(db, actor, document_id, request_id(request), lock=True)
    if not documents.can_manage(item, actor):
        documents.denied(db, actor, request_id(request), document_id)
    job = current_job(db, item, lock=True)
    if not status_view(settings, item, job, actor).can_retry:
        raise ApiError(409, "indexing_retry_unavailable", "This version cannot be requeued for indexing.")
    job.state = "pending"
    job.error_code = None
    job.updated_at = datetime.now(UTC)
    record_event(db, request_id(request), "embedding_retried", "success", actor_id=actor.id, target_id=item.id)
    result = status_view(settings, item, job, actor)
    db.commit()
    return result


@router.post("/semantic/backfill", status_code=202)
def backfill(request: Request, settings: AuthSettings, db: Db, actor: Admin) -> BackfillReceipt:
    require_index(db, settings)
    queued = enqueue_current(db, 250)
    record_event(db, request_id(request), "embedding_backfill", "success", actor_id=actor.id)
    db.commit()
    return BackfillReceipt(queued=queued)
