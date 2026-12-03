from typing import Literal
from uuid import UUID

from pydantic import Field

from nexusrag.schemas.identity import Input


class AnswerQuery(Input):
    question: str = Field(min_length=1, max_length=500)
    collection_id: UUID | None = None
    document_id: UUID | None = None


class EvidenceSelection(Input):
    source_id: int = Field(ge=1, le=4, strict=True)
    quote: str = Field(min_length=12, max_length=400)


class ModelAnswer(Input):
    evidence: list[EvidenceSelection] = Field(max_length=3)


class AnswerCitation(Input):
    document_id: UUID
    version_id: UUID
    chunk_id: UUID
    title: str
    start_offset: int
    end_offset: int
    source: dict
    quote: str


class AnswerTiming(Input):
    retrieval_ms: float
    model_ms: float | None = None
    total_ms: float
    model_load_ms: float | None = None
    model_decode_ms: float | None = None


class AnswerResponse(Input):
    status: Literal["answered", "insufficient_evidence"]
    answer: str
    citations: list[AnswerCitation]
    timing: AnswerTiming
