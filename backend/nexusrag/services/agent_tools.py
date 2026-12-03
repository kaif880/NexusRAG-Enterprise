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
from nexusrag.models.identity import User
from nexusrag.repositories.database import Database
from nexusrag.repositories.embedding_queries import database_ready
from nexusrag.schemas.agents import AgentAction, AgentRequest, AgentResult, GroundedResult, RetrievalResult
from nexusrag.schemas.answers import AnswerQuery
from nexusrag.schemas.embeddings import SemanticQuery
from nexusrag.security.permissions import Permission, grant_permissions
from nexusrag.services.answer_provider import AnswerProvider
from nexusrag.services.answers import answer_from_sources, retrieve_sources, validate_citations
from nexusrag.services.audit import record_event
from nexusrag.services.retrieval import semantic_search

T = TypeVar("T")
_DATABASE_SLOTS = BoundedSemaphore(4)
_STATEMENT_TIMEOUT = text("SET LOCAL statement_timeout = '5s'")


@dataclass(frozen=True)
class AgentTools:
    database: Database
    authenticate: Callable[[Session], User] = field(repr=False)
    request_id: UUID
    model: EmbeddingModel
    provider: AnswerProvider | None
    embeddings_enabled: bool

    def authorize_read(self, db: Session) -> User:
        db.expire_all()
        actor = self.authenticate(db)
        if Permission.DOCUMENT_READ not in grant_permissions([role.code for role in actor.roles]):
            actor_id = actor.id
            db.rollback()
            db.execute(_STATEMENT_TIMEOUT)
            record_event(db, self.request_id, "permission_denied", "denied", actor_id=actor_id)
            db.commit()
            raise ApiError(403, "permission_denied", "You do not have permission to read documents.")
        return actor

    async def read(self, operation: Callable[[Session, User], T]) -> T:
        def execute() -> T:
            if not _DATABASE_SLOTS.acquire(blocking=False):
                raise ApiError(503, "agent_busy", "The read-only agent is busy.")
            try:
                # This worker owns its session, including after an HTTP cancellation.
                with self.database.sessions() as db:
                    db.execute(text("SET TRANSACTION READ ONLY"))
                    db.execute(_STATEMENT_TIMEOUT)
                    return operation(db, self.authorize_read(db))
            except SQLAlchemyError:
                raise ApiError(503, "agent_database_unavailable", "The agent could not read the database.") from None
            finally:
                _DATABASE_SLOTS.release()

        return await anyio.to_thread.run_sync(execute, abandon_on_cancel=True)

    def require_index(self, db: Session) -> None:
        if not self.embeddings_enabled or not database_ready(db):
            raise ApiError(503, "embedding_index_unavailable", "The embedding index is unavailable.")

    async def run(self, action: AgentAction, request: AgentRequest) -> AgentResult:
        if action != request.action:
            raise ApiError(422, "unsupported_agent_action", "Choose a supported read-only action.")
        filters = {"collection_id": request.collection_id, "document_id": request.document_id}
        if action == "retrieve":
            query = SemanticQuery(query=request.query, top_k=5, **filters)

            def retrieve(db: Session, actor: User):
                self.require_index(db)
                return semantic_search(db, actor.id, query, self.model, reauthorize=lambda: self.authorize_read(db))

            return RetrievalResult(data=await self.read(retrieve))

        if action != "answer":
            raise ApiError(422, "unsupported_agent_action", "Choose a supported read-only action.")
        query = AnswerQuery(question=request.query, **filters)
        provider = self.provider
        if provider is None:
            await self.read(lambda db, actor: None)
            raise ApiError(503, "answer_provider_disabled", "Local answer generation is disabled.")

        def prepare(db: Session, actor: User):
            self.require_index(db)
            return retrieve_sources(db, actor, query, self.model, reauthorize=lambda: self.authorize_read(db))

        async def retrieve_evidence():
            return await self.read(prepare)

        async def verify(sources, completion):
            return await self.read(lambda db, actor: validate_citations(db, sources, completion, lambda: actor))

        return GroundedResult(data=await answer_from_sources(provider, retrieve_evidence, verify))
