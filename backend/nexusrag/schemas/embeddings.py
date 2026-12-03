from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from nexusrag.schemas.identity import Input


class SemanticQuery(Input):
    query: str = Field(min_length=1, max_length=1200)
    top_k: int = Field(default=5, ge=1, le=50)
    collection_id: UUID | None = None
    document_id: UUID | None = None


class SourceHit(BaseModel):
    document_id: UUID
    collection_id: UUID
    collection: str
    title: str
    version_id: UUID
    version_number: int
    chunk_id: UUID
    chunk_position: int
    start_offset: int
    end_offset: int
    source: dict
    excerpt: str


class SemanticHit(SourceHit):
    passage_id: UUID
    passage_position: int
    similarity: float


class SemanticResults(BaseModel):
    results: list[SemanticHit]
    latency_ms: float


class RankedHit(SourceHit):
    keyword_rank: int | None = None
    semantic_rank: int | None = None
    rrf_score: float | None = None


class RankedResults(BaseModel):
    results: list[RankedHit]
    latency_ms: float


class EmbeddingReadiness(BaseModel):
    state: Literal["disabled", "database_unavailable", "model_unavailable", "available", "loaded"]
    model_id: str
    model_revision: str
    preprocessing_version: str
    dimension: int
    max_top_k: int


class IndexingStatus(BaseModel):
    version_id: UUID | None = None
    state: Literal["disabled", "awaiting_ingestion", "pending", "processing", "ready", "failed"]
    attempts: int = 0
    max_attempts: int
    passage_count: int = 0
    error_code: str | None = None
    can_retry: bool = False


class IndexingStats(BaseModel):
    enabled: bool
    ready: int = 0
    pending: int = 0
    processing: int = 0
    failed: int = 0


class BackfillReceipt(BaseModel):
    queued: int
