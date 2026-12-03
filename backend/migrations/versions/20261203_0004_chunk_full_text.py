"""Index full-text search over the existing document chunks."""

from alembic import op
from sqlalchemy import text

revision = "20261203_0004"
down_revision = "20261202_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_document_chunks_search", "document_chunks",
        [text("to_tsvector('english'::regconfig, text)")], postgresql_using="gin",
    )


def downgrade() -> None:
    op.drop_index("ix_document_chunks_search", table_name="document_chunks")
