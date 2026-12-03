from typing import Literal
from uuid import UUID

from pydantic import Field, FiniteFloat, SecretStr, StrictBool

from nexusrag.schemas.embeddings import SemanticHit, SemanticQuery, SemanticResults
from nexusrag.schemas.identity import Input
from nexusrag.schemas.investigations import (
    IncidentKnowledge, IncidentReference, IncidentResolutions, InvestigationTicket, RelatedIncidents,
)


class SearchArguments(SemanticQuery):
    query: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=5, ge=1, le=5, strict=True)
    distinct_versions: StrictBool = False


class LookupArguments(Input):
    document_id: UUID


class SearchHit(SemanticHit, Input):
    similarity: FiniteFloat = Field(ge=-1, le=1)
    start_offset: int = Field(ge=0)
    end_offset: int = Field(gt=0)


class SearchResults(SemanticResults, Input):
    results: list[SearchHit] = Field(max_length=5)
    latency_ms: FiniteFloat = Field(ge=0)


class HealthArguments(Input):
    pass


class DocumentLookup(Input):
    document_id: UUID
    title: str
    collection_id: UUID
    current_version_id: UUID | None


class ToolHealth(Input):
    status: Literal["ready"]
    isolation: Literal["windows_job", "windows_parent_only", "posix_rlimit"] | None = None


class LocalBinding(Input):
    database_url: SecretStr
    user_id: UUID
    family_id: UUID
    request_id: UUID
    embeddings_enabled: bool
    cpu_seconds: int = Field(default=90, ge=15, le=180)
    memory_mib: int = Field(default=768, ge=256, le=1536)
    frame_bytes: int = Field(default=65536, ge=8192, le=65536)


TOOL_SCHEMAS = {
    "knowledge_search": (SearchArguments, SearchResults),
    "document_lookup": (LookupArguments, DocumentLookup),
    "service_health": (HealthArguments, ToolHealth),
    "incident_details": (IncidentReference, InvestigationTicket),
    "similar_incidents": (IncidentReference, RelatedIncidents),
    "resolution_history": (IncidentReference, IncidentResolutions),
    "incident_knowledge": (IncidentReference, IncidentKnowledge),
}
MAX_RESULT_BYTES = 32768
BINDING_ENV = "NEXUSRAG_MCP_PRIVATE_BINDING"
