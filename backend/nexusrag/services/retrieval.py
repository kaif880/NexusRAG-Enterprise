from time import perf_counter

from nexusrag.embeddings.model import EmbeddingFailure, normalize_query
from nexusrag.errors import ApiError
from nexusrag.repositories.embedding_queries import ranking_statement, search_passages
from nexusrag.repositories.hybrid_queries import search_hybrid, search_keyword
from nexusrag.schemas.embeddings import RankedHit, SemanticHit, SemanticQuery, SemanticResults
from nexusrag.services.authentication import unauthorized
from nexusrag.services.identity import load_user
from nexusrag.services.observability import measure_retrieval


def normalized_query(value: str) -> str:
    try:
        return normalize_query(value)
    except EmbeddingFailure:
        raise ApiError(422, "invalid_semantic_query", "Enter a non-empty search query.") from None


def encode_query(model, query: str) -> list[float]:
    try:
        return model.encode([query])[0]
    except EmbeddingFailure as error:
        if error.code in {"invalid_semantic_query", "embedding_token_limit", "invalid_embedding_input"}:
            raise ApiError(422, "invalid_semantic_query", "Enter a query that fits within 256 model tokens.") from None
        if error.code == "embedding_busy":
            raise ApiError(503, error.code, "The model is processing another query. Try again shortly.") from None
        raise ApiError(503, "embedding_model_unavailable", "The local embedding model is unavailable.") from None


def current_search_actor(db, user_id):
    db.expire_all()
    actor = load_user(db, user_id)
    if actor is None or not actor.is_active:
        raise unauthorized()
    return actor


@measure_retrieval
def semantic_search(db, user_id, body: SemanticQuery, model, *, reauthorize=None, per_version=False) -> SemanticResults:
    start = perf_counter()
    vector = encode_query(model, normalized_query(body.query))
    actor = reauthorize() if reauthorize else current_search_actor(db, user_id)
    rows = (
        db.execute(ranking_statement(actor, vector, body.top_k, body.collection_id, body.document_id,
                                     per_version=True)).mappings()
        if per_version else search_passages(db, actor, vector, body.top_k, body.collection_id, body.document_id)
    )
    results = []
    for row in rows:
        values = dict(row)
        similarity = 1.0 - values.pop("distance")
        results.append(SemanticHit(**values, similarity=max(-1.0, min(1.0, similarity))))
    return SemanticResults(results=results, latency_ms=round((perf_counter() - start) * 1000, 2))


@measure_retrieval
def ranked_search(db, user_id, body: SemanticQuery, model=None, *, reauthorize=None) -> list[RankedHit]:
    query = normalized_query(body.query)
    vector = encode_query(model, query) if model is not None else None
    actor = reauthorize() if reauthorize else current_search_actor(db, user_id)
    if vector is None:
        rows = search_keyword(db, actor, query, body.top_k, body.collection_id, body.document_id)
        return [RankedHit(**row, keyword_rank=rank) for rank, row in enumerate(rows, 1)]
    rows = search_hybrid(db, actor, query, vector, body.top_k, body.collection_id, body.document_id)
    return [RankedHit(**row) for row in rows]
