import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from threading import BoundedSemaphore
from typing import TypeVar
from uuid import UUID

import anyio
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from nexusrag.embeddings.model import EmbeddingModel
from nexusrag.errors import ApiError
from nexusrag.mcp_client import LocalMcpClient
from nexusrag.models.identity import User
from nexusrag.repositories.database import Database
from nexusrag.repositories.embedding_queries import database_ready, verify_passages
from nexusrag.schemas.agents import AgentAction, AgentRequest, AgentResult, GroundedResult, InvestigationResult, RetrievalResult
from nexusrag.schemas.answers import AnswerQuery
from nexusrag.schemas.embeddings import SemanticResults
from nexusrag.schemas.mcp import SearchArguments
from nexusrag.security.permissions import Permission, grant_permissions
from nexusrag.services.answer_provider import AnswerProvider
from nexusrag.services.answers import answer_from_sources, answer_question, collect_sources, validate_citations
from nexusrag.services.audit import record_event
from nexusrag.services.investigations import investigate
from nexusrag.services.observability import measure
from nexusrag.services.retrieval import semantic_search

T = TypeVar("T")
_DATABASE_SLOTS = BoundedSemaphore(4)
_STATEMENT_TIMEOUT = text("SET LOCAL statement_timeout = '5s'")
logger = logging.getLogger("nexusrag")


@dataclass(frozen=True)
class AgentTools:
    database: Database
    authenticate: Callable[[Session], User] = field(repr=False)
    request_id: UUID
    model: EmbeddingModel
    provider: AnswerProvider | None
    embeddings_enabled: bool
    mcp: LocalMcpClient | None = None
    audit_denials: bool = True

    def authorize_read(self, db: Session, *, incident: bool = False) -> User:
        db.expire_all()
        actor = self.authenticate(db)
        permissions = grant_permissions([role.code for role in actor.roles])
        required = {Permission.IT_WORKSPACE, Permission.DOCUMENT_READ}
        if incident:
            required.add(Permission.INCIDENT_READ)
        if not required <= permissions:
            if self.audit_denials:
                actor_id = actor.id
                db.rollback()
                db.execute(_STATEMENT_TIMEOUT)
                record_event(db, self.request_id, "permission_denied", "denied", actor_id=actor_id)
                db.commit()
            raise ApiError(403, "permission_denied", "You do not have permission to run this workflow.")
        return actor

    async def read(self, operation: Callable[[Session, User], T], *, incident: bool = False) -> T:
        def execute() -> T:
            if not _DATABASE_SLOTS.acquire(blocking=False):
                raise ApiError(503, "agent_busy", "The read-only agent is busy.")
            try:
                # This worker owns its session, including after an HTTP cancellation.
                with self.database.sessions() as db:
                    db.execute(text("SET TRANSACTION READ ONLY"))
                    db.execute(_STATEMENT_TIMEOUT)
                    return operation(db, self.authorize_read(db, incident=incident))
            except SQLAlchemyError:
                raise ApiError(503, "agent_database_unavailable", "The agent could not read the database.") from None
            finally:
                _DATABASE_SLOTS.release()

        return await anyio.to_thread.run_sync(execute, abandon_on_cancel=True)

    def require_index(self, db: Session) -> None:
        if not self.embeddings_enabled or not database_ready(db):
            raise ApiError(503, "embedding_index_unavailable", "The embedding index is unavailable.")

    async def search(self, query: SearchArguments):
        def retrieve(db: Session, actor: User):
            self.require_index(db)
            return semantic_search(db, actor.id, query, self.model, reauthorize=lambda: self.authorize_read(db),
                                   per_version=query.distinct_versions)

        return await self.read(retrieve)

    async def verified_search(self, client: LocalMcpClient, query: SearchArguments) -> SemanticResults:
        result = await client.call("knowledge_search", query)
        passage_ids = {hit.passage_id for hit in result.results}
        current = await self.read(lambda db, actor: verify_passages(
            db, actor, passage_ids, query.collection_id, query.document_id,
        ) if passage_ids else {})
        versions = {hit.version_id for hit in result.results}
        if (
            len(result.results) > query.top_k or len(passage_ids) != len(result.results)
            or (query.distinct_versions and len(versions) != len(result.results))
            or any(dict(current.get(hit.passage_id, {})) != hit.model_dump(exclude={"similarity"}) for hit in result.results)
        ):
            logger.warning("mcp_result_rejected", extra={"request_fields": {"request_id": str(self.request_id)}})
            raise ApiError(503, "mcp_result_unverified", "The local tool result could not be verified.")
        return result

    async def run(self, action: AgentAction, request: AgentRequest) -> AgentResult:
        if action != request.action or action not in {"retrieve", "answer", "investigate"}:
            raise ApiError(422, "unsupported_agent_action", "Choose a supported read-only action.")
        await self.read(lambda db, actor: None, incident=action == "investigate")
        if self.mcp is None:
            raise ApiError(503, "mcp_unavailable", "The local tool is unavailable.")
        client = self.mcp
        if action == "investigate":
            if request.incident_id is None:
                raise ApiError(422, "invalid_agent_request", "Choose an incident to investigate.")
            with measure("investigation"):
                return InvestigationResult(data=await investigate(self, client, request.incident_id))
        filters = {"collection_id": request.collection_id, "document_id": request.document_id}
        if action == "retrieve":
            return RetrievalResult(data=await self.verified_search(client, SearchArguments(query=request.query, **filters)))
        query = AnswerQuery(question=request.query, **filters)
        provider = self.provider
        if provider is None:
            raise ApiError(503, "answer_provider_disabled", "Local answer generation is disabled.")

        async def retrieve_evidence():
            question, blocked = answer_question(query.question)
            if blocked:
                return question, {}
            result = await self.verified_search(client, SearchArguments(
                query=question, top_k=4, distinct_versions=True, **filters,
            ))
            return question, collect_sources(hit.model_dump() for hit in result.results)

        async def verify(sources, completion):
            return await self.read(lambda db, actor: validate_citations(db, sources, completion, lambda: actor))

        return GroundedResult(data=await answer_from_sources(provider, retrieve_evidence, verify))
