from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from nexusrag.schemas.answers import AnswerResponse
from nexusrag.schemas.embeddings import SemanticResults
from nexusrag.schemas.identity import Input

AgentAction = Literal["retrieve", "answer"]


class AgentRequest(Input):
    action: AgentAction = "answer"
    query: str = Field(min_length=1, max_length=500)
    collection_id: UUID | None = None
    document_id: UUID | None = None


class RetrievalResult(Input):
    action: Literal["retrieve"] = "retrieve"
    data: SemanticResults


class GroundedResult(Input):
    action: Literal["answer"] = "answer"
    data: AnswerResponse


AgentResult = Annotated[RetrievalResult | GroundedResult, Field(discriminator="action")]


class AgentEvent(Input):
    source: Literal["graph", "mcp"]
    tool: Literal["retrieve", "answer", "knowledge_search", "document_lookup", "service_health"]
    outcome: Literal["succeeded", "failed", "denied", "timed_out", "cancelled"]
    duration_ms: float


class AgentResponse(Input):
    request_id: UUID
    steps: int
    latency_ms: float
    result: AgentResult
    events: list[AgentEvent]
