"""Add a versioned embedding queue and 384-dimensional passages."""

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector


revision = "20261202_0003"
down_revision = "20261202_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_unique_constraint("uq_document_chunk_version_id", "document_chunks", ["version_id", "id"])
    op.create_table(
        "embedding_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("version_id", sa.Uuid(), sa.ForeignKey("document_versions.id"), nullable=False),
        sa.Column("model_id", sa.String(120), nullable=False),
        sa.Column("model_revision", sa.String(40), nullable=False),
        sa.Column("preprocessing_version", sa.String(32), nullable=False),
        sa.Column("dimension", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(12), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("passage_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.String(40)),
        sa.Column("lease_token", sa.Uuid()),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("version_id", "model_id", "model_revision", "preprocessing_version", name="uq_embedding_job_profile"),
        sa.UniqueConstraint("version_id", "id", name="uq_embedding_job_version_id"),
        sa.CheckConstraint("state IN ('pending', 'processing', 'ready', 'failed')", name="ck_embedding_job_state"),
        sa.CheckConstraint("dimension = 384 AND attempts >= 0 AND passage_count >= 0", name="ck_embedding_job_bounds"),
        sa.CheckConstraint(
            "(state = 'processing' AND lease_token IS NOT NULL AND lease_until IS NOT NULL) OR "
            "(state <> 'processing' AND lease_token IS NULL AND lease_until IS NULL)", name="ck_embedding_job_lease",
        ),
    )
    op.create_index("ix_embedding_jobs_queue", "embedding_jobs", ["state", "lease_until", "created_at"])
    op.create_table(
        "embedding_passages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("chunk_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("start_offset", sa.Integer(), nullable=False),
        sa.Column("end_offset", sa.Integer(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("embedding", Vector(384), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["version_id", "job_id"], ["embedding_jobs.version_id", "embedding_jobs.id"], name="fk_embedding_passage_job", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["version_id", "chunk_id"], ["document_chunks.version_id", "document_chunks.id"], name="fk_embedding_passage_chunk"),
        sa.UniqueConstraint("job_id", "chunk_id", "position", name="uq_embedding_passage_order"),
        sa.CheckConstraint(
            "position >= 0 AND start_offset >= 0 AND end_offset > start_offset AND token_count BETWEEN 1 AND 256",
            name="ck_embedding_passage_bounds",
        ),
    )
    op.create_index("ix_embedding_passage_version_chunk", "embedding_passages", ["version_id", "chunk_id"])


def downgrade() -> None:
    op.drop_table("embedding_passages")
    op.drop_table("embedding_jobs")
    op.drop_constraint("uq_document_chunk_version_id", "document_chunks", type_="unique")
