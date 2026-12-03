from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator

from nexusrag.schemas.answers import AnswerResponse
from nexusrag.schemas.embeddings import SemanticResults
from nexusrag.schemas.identity import Input
from nexusrag.schemas.investigations import InvestigationReport

AgentAction = Literal["retrieve", "answer", "investigate"]


class AgentRequest(Input):
    action: AgentAction = "answer"
    query: str = Field(default="", max_length=500)
    collection_id: UUID | None = None
    document_id: UUID | None = None
    incident_id: UUID | None = None

    @model_validator(mode="after")
    def validate_action(self):
        if self.action == "investigate":
            if self.incident_id is None or self.query or self.collection_id or self.document_id:
                raise ValueError("An investigation requires only an incident ID.")
        elif not self.query or self.incident_id is not None:
            raise ValueError("A retrieval or answer requires a query.")
        return self


class RetrievalResult(Input):
    action: Literal["retrieve"] = "retrieve"
    data: SemanticResults


class GroundedResult(Input):
    action: Literal["answer"] = "answer"
    data: AnswerResponse


class InvestigationResult(Input):
    action: Literal["investigate"] = "investigate"
    data: InvestigationReport


AgentResult = Annotated[RetrievalResult | GroundedResult | InvestigationResult, Field(discriminator="action")]


class AgentEvent(Input):
    source: Literal["graph", "mcp"]
    tool: Literal[
        "retrieve", "answer", "investigate", "knowledge_search", "document_lookup", "service_health",
        "incident_details", "similar_incidents", "resolution_history", "incident_knowledge",
    ]
    outcome: Literal["succeeded", "failed", "denied", "timed_out", "cancelled", "rejected"]
    duration_ms: float


class AgentResponse(Input):
    request_id: UUID
    steps: int
    latency_ms: float
    result: AgentResult
    events: list[AgentEvent]
