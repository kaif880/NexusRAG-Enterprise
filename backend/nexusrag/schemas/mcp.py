from typing import Literal
from uuid import UUID

from pydantic import Field, SecretStr

from nexusrag.schemas.embeddings import SemanticQuery, SemanticResults
from nexusrag.schemas.identity import Input


class SearchArguments(SemanticQuery):
    query: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=5, ge=1, le=5, strict=True)
    distinct_versions: bool = False


class LookupArguments(Input):
    document_id: UUID


class HealthArguments(Input):
    pass


class DocumentLookup(Input):
    document_id: UUID
    title: str
    collection_id: UUID
    current_version_id: UUID | None


class ToolHealth(Input):
    status: Literal["ready"]


class LocalBinding(Input):
    database_url: SecretStr
    user_id: UUID
    family_id: UUID
    request_id: UUID
    embeddings_enabled: bool


TOOL_SCHEMAS = {
    "knowledge_search": (SearchArguments, SemanticResults),
    "document_lookup": (LookupArguments, DocumentLookup),
    "service_health": (HealthArguments, ToolHealth),
}
MAX_RESULT_BYTES = 32768
BINDING_ENV = "NEXUSRAG_MCP_PRIVATE_BINDING"
