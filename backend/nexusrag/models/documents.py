from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, String,
    Text, UniqueConstraint, Uuid, false, func, literal_column,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import text as sql_text

from nexusrag.models.identity import Base

SEARCH_LANGUAGE = literal_column("'english'::regconfig")


def chunk_search_vector(value):
    return func.to_tsvector(SEARCH_LANGUAGE, value)


class Scoped:
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    visibility: Mapped[str] = mapped_column(String(12))
    department_id: Mapped[UUID | None] = mapped_column(ForeignKey("departments.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


SCOPE_CHECK = (
    "(visibility = 'department' AND department_id IS NOT NULL) OR "
    "(visibility IN ('organization', 'private') AND department_id IS NULL)"
)


class DocumentCollection(Scoped, Base):
    __tablename__ = "document_collections"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(500), server_default="")

    __table_args__ = (
        CheckConstraint(SCOPE_CHECK, name="ck_collection_scope"),
        Index("uq_collection_owner_name", "owner_id", func.lower(name), unique=True),
    )


class Document(Scoped, Base):
    __tablename__ = "documents"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    collection_id: Mapped[UUID] = mapped_column(ForeignKey("document_collections.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    current_version_id: Mapped[UUID | None] = mapped_column(Uuid)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(SCOPE_CHECK, name="ck_document_scope"),
        ForeignKeyConstraint(
            ["id", "current_version_id"], ["document_versions.document_id", "document_versions.id"],
            name="fk_document_published_version", use_alter=True,
        ),
    )


class DocumentVersion(Base):
    __tablename__ = "document_versions"

    # This UUID also identifies the immutable, private file on disk.
    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(ForeignKey("documents.id"))
    number: Mapped[int] = mapped_column(Integer)
    filename: Mapped[str] = mapped_column(String(200))
    format: Mapped[str] = mapped_column(String(8))
    checksum: Mapped[str] = mapped_column(String(64), index=True)
    size_bytes: Mapped[int] = mapped_column(Integer)
    uploaded_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    preview_text: Mapped[str | None] = mapped_column(Text, deferred=True)
    preview_truncated: Mapped[bool] = mapped_column(Boolean, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("document_id", "id", name="uq_document_version_parent"),
        UniqueConstraint("document_id", "number", name="uq_document_version_number"),
        UniqueConstraint("document_id", "checksum", name="uq_document_version_checksum"),
        CheckConstraint("number > 0 AND size_bytes > 0", name="ck_document_version_bounds"),
        CheckConstraint("format IN ('pdf', 'docx', 'txt', 'csv', 'md')", name="ck_document_version_format"),
    )


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    version_id: Mapped[UUID] = mapped_column(ForeignKey("document_versions.id"))
    position: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[dict] = mapped_column(JSONB)

    __table_args__ = (
        UniqueConstraint("version_id", "position", name="uq_document_chunk_order"),
        UniqueConstraint("version_id", "id", name="uq_document_chunk_version_id"),
        CheckConstraint("position >= 0 AND length(text) > 0", name="ck_document_chunk_bounds"),
        Index("ix_document_chunks_search", sql_text("to_tsvector('english'::regconfig, text)"), postgresql_using="gin"),
    )


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    version_id: Mapped[UUID] = mapped_column(ForeignKey("document_versions.id"), unique=True)
    state: Mapped[str] = mapped_column(String(12), server_default="pending")
    stage: Mapped[str] = mapped_column(String(16), server_default="queued")
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    error_code: Mapped[str | None] = mapped_column(String(40))
    lease_token: Mapped[UUID | None] = mapped_column(Uuid)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    request_id: Mapped[UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("state IN ('pending', 'processing', 'ready', 'failed')", name="ck_ingestion_state"),
        CheckConstraint("stage IN ('queued', 'extracting', 'publishing', 'complete', 'failed')", name="ck_ingestion_stage"),
        CheckConstraint("attempts >= 0", name="ck_ingestion_attempts"),
        CheckConstraint(
            "(state = 'processing' AND lease_token IS NOT NULL AND lease_until IS NOT NULL) OR "
            "(state <> 'processing' AND lease_token IS NULL AND lease_until IS NULL)",
            name="ck_ingestion_lease",
        ),
        Index("ix_ingestion_queue", "state", "lease_until", "created_at"),
    )


class DocumentAccess(Base):
    __tablename__ = "document_access_permissions"

    document_id: Mapped[UUID] = mapped_column(ForeignKey("documents.id"), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)
    granted_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
