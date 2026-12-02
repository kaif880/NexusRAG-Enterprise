"""document ingestion."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '20261202_0002'
down_revision = '20261202_0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('document_collections',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('description', sa.String(length=500), server_default='', nullable=False),
        sa.Column('owner_id', sa.Uuid(), nullable=False),
        sa.Column('visibility', sa.String(length=12), nullable=False),
        sa.Column('department_id', sa.Uuid(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("(visibility = 'department' AND department_id IS NOT NULL) OR (visibility IN ('organization', 'private') AND department_id IS NULL)", name='ck_collection_scope'),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'], ),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_document_collections_department_id'), 'document_collections', ['department_id'], unique=False)
    op.create_index(op.f('ix_document_collections_owner_id'), 'document_collections', ['owner_id'], unique=False)
    op.create_index('uq_collection_owner_name', 'document_collections', ['owner_id', sa.literal_column('lower(name)')], unique=True)
    op.create_table('documents',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('collection_id', sa.Uuid(), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('current_version_id', sa.Uuid(), nullable=True),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('owner_id', sa.Uuid(), nullable=False),
        sa.Column('visibility', sa.String(length=12), nullable=False),
        sa.Column('department_id', sa.Uuid(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("(visibility = 'department' AND department_id IS NOT NULL) OR (visibility IN ('organization', 'private') AND department_id IS NULL)", name='ck_document_scope'),
        sa.ForeignKeyConstraint(['collection_id'], ['document_collections.id'], ),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'], ),

        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_documents_collection_id'), 'documents', ['collection_id'], unique=False)
    op.create_index(op.f('ix_documents_department_id'), 'documents', ['department_id'], unique=False)
    op.create_index(op.f('ix_documents_owner_id'), 'documents', ['owner_id'], unique=False)
    op.create_table('document_access_permissions',
        sa.Column('document_id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('granted_by', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ),
        sa.ForeignKeyConstraint(['granted_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('document_id', 'user_id')
    )
    op.create_index(op.f('ix_document_access_permissions_user_id'), 'document_access_permissions', ['user_id'], unique=False)
    op.create_table('document_versions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('document_id', sa.Uuid(), nullable=False),
        sa.Column('number', sa.Integer(), nullable=False),
        sa.Column('filename', sa.String(length=200), nullable=False),
        sa.Column('format', sa.String(length=8), nullable=False),
        sa.Column('checksum', sa.String(length=64), nullable=False),
        sa.Column('size_bytes', sa.Integer(), nullable=False),
        sa.Column('uploaded_by', sa.Uuid(), nullable=False),
        sa.Column('preview_text', sa.Text(), nullable=True),
        sa.Column('preview_truncated', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("format IN ('pdf', 'docx', 'txt', 'csv', 'md')", name='ck_document_version_format'),
        sa.CheckConstraint('number > 0 AND size_bytes > 0', name='ck_document_version_bounds'),
        sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ),
        sa.ForeignKeyConstraint(['uploaded_by'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('document_id', 'checksum', name='uq_document_version_checksum'),
        sa.UniqueConstraint('document_id', 'id', name='uq_document_version_parent'),
        sa.UniqueConstraint('document_id', 'number', name='uq_document_version_number')
    )
    op.create_index(op.f('ix_document_versions_checksum'), 'document_versions', ['checksum'], unique=False)
    op.create_foreign_key(
        'fk_document_published_version', 'documents', 'document_versions',
        ['id', 'current_version_id'], ['document_id', 'id'],
    )
    op.create_table('document_chunks',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('version_id', sa.Uuid(), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('source', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint('position >= 0 AND length(text) > 0', name='ck_document_chunk_bounds'),
        sa.ForeignKeyConstraint(['version_id'], ['document_versions.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('version_id', 'position', name='uq_document_chunk_order')
    )
    op.create_table('ingestion_jobs',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('version_id', sa.Uuid(), nullable=False),
        sa.Column('state', sa.String(length=12), server_default='pending', nullable=False),
        sa.Column('stage', sa.String(length=16), server_default='queued', nullable=False),
        sa.Column('attempts', sa.Integer(), server_default='0', nullable=False),
        sa.Column('error_code', sa.String(length=40), nullable=True),
        sa.Column('lease_token', sa.Uuid(), nullable=True),
        sa.Column('lease_until', sa.DateTime(timezone=True), nullable=True),
        sa.Column('request_id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("(state = 'processing' AND lease_token IS NOT NULL AND lease_until IS NOT NULL) OR (state <> 'processing' AND lease_token IS NULL AND lease_until IS NULL)", name='ck_ingestion_lease'),
        sa.CheckConstraint("stage IN ('queued', 'extracting', 'publishing', 'complete', 'failed')", name='ck_ingestion_stage'),
        sa.CheckConstraint("state IN ('pending', 'processing', 'ready', 'failed')", name='ck_ingestion_state'),
        sa.CheckConstraint('attempts >= 0', name='ck_ingestion_attempts'),
        sa.ForeignKeyConstraint(['version_id'], ['document_versions.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('version_id')
    )
    op.create_index('ix_ingestion_queue', 'ingestion_jobs', ['state', 'lease_until', 'created_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_ingestion_queue', table_name='ingestion_jobs')
    op.drop_table('ingestion_jobs')
    op.drop_table('document_chunks')
    op.drop_index(op.f('ix_document_versions_checksum'), table_name='document_versions')
    op.drop_constraint('fk_document_published_version', 'documents', type_='foreignkey')
    op.drop_table('document_versions')
    op.drop_index(op.f('ix_document_access_permissions_user_id'), table_name='document_access_permissions')
    op.drop_table('document_access_permissions')
    op.drop_index(op.f('ix_documents_owner_id'), table_name='documents')
    op.drop_index(op.f('ix_documents_department_id'), table_name='documents')
    op.drop_index(op.f('ix_documents_collection_id'), table_name='documents')
    op.drop_table('documents')
    op.drop_index('uq_collection_owner_name', table_name='document_collections')
    op.drop_index(op.f('ix_document_collections_owner_id'), table_name='document_collections')
    op.drop_index(op.f('ix_document_collections_department_id'), table_name='document_collections')
    op.drop_table('document_collections')
    # ### end Alembic commands ###
