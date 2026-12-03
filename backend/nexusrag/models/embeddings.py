from datetime import datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, String,
    UniqueConstraint, Uuid, func,
)
from sqlalchemy.orm import Mapped, mapped_column

from nexusrag.embeddings.profile import DIMENSION
from nexusrag.models.identity import Base


class EmbeddingJob(Base):
    __tablename__ = "embedding_jobs"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    version_id: Mapped[UUID] = mapped_column(ForeignKey("document_versions.id"))
    model_id: Mapped[str] = mapped_column(String(120))
    model_revision: Mapped[str] = mapped_column(String(40))
    preprocessing_version: Mapped[str] = mapped_column(String(32))
    dimension: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(12), server_default="pending")
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    passage_count: Mapped[int] = mapped_column(Integer, server_default="0")
    error_code: Mapped[str | None] = mapped_column(String(40))
    lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("version_id", "model_id", "model_revision", "preprocessing_version", name="uq_embedding_job_profile"),
        UniqueConstraint("version_id", "id", name="uq_embedding_job_version_id"),
        CheckConstraint("state IN ('pending', 'processing', 'ready', 'failed')", name="ck_embedding_job_state"),
        CheckConstraint(f"dimension = {DIMENSION} AND attempts >= 0 AND passage_count >= 0", name="ck_embedding_job_bounds"),
        CheckConstraint(
            "(state = 'processing' AND lease_token IS NOT NULL AND lease_until IS NOT NULL) OR "
            "(state <> 'processing' AND lease_token IS NULL AND lease_until IS NULL)",
            name="ck_embedding_job_lease",
        ),
        Index("ix_embedding_jobs_queue", "state", "lease_until", "created_at"),
    )


class EmbeddingPassage(Base):
    __tablename__ = "embedding_passages"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    job_id: Mapped[UUID] = mapped_column(Uuid)
    version_id: Mapped[UUID] = mapped_column(Uuid)
    chunk_id: Mapped[UUID] = mapped_column(Uuid)
    position: Mapped[int] = mapped_column(Integer)
    start_offset: Mapped[int] = mapped_column(Integer)
    end_offset: Mapped[int] = mapped_column(Integer)
    token_count: Mapped[int] = mapped_column(Integer)
    embedding: Mapped[list[float]] = mapped_column(Vector(DIMENSION))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        ForeignKeyConstraint(["version_id", "job_id"], ["embedding_jobs.version_id", "embedding_jobs.id"], name="fk_embedding_passage_job", ondelete="CASCADE"),
        ForeignKeyConstraint(["version_id", "chunk_id"], ["document_chunks.version_id", "document_chunks.id"], name="fk_embedding_passage_chunk"),
        UniqueConstraint("job_id", "chunk_id", "position", name="uq_embedding_passage_order"),
        CheckConstraint(
            "position >= 0 AND start_offset >= 0 AND end_offset > start_offset AND token_count BETWEEN 1 AND 256",
            name="ck_embedding_passage_bounds",
        ),
        Index("ix_embedding_passage_version_chunk", "version_id", "chunk_id"),
    )
