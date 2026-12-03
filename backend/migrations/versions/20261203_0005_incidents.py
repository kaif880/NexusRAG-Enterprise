"""Add scoped incidents, support tickets, and lifecycle history."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR

revision = "20261203_0005"
down_revision = "20261203_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "incidents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("ticket_number", sa.BigInteger(), sa.Identity(always=True), nullable=False, unique=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("severity", sa.String(12), nullable=False),
        sa.Column("priority", sa.String(2), nullable=False),
        sa.Column("status", sa.String(16), server_default="open", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("department_id", sa.Uuid(), sa.ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("assignee_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("search_vector", TSVECTOR(), sa.Computed(
            "to_tsvector('simple'::regconfig, title::text || ' '::text || description)", persisted=True,
        ), nullable=False),
        sa.CheckConstraint("kind IN ('incident', 'support')", name="ck_incidents_kind"),
        sa.CheckConstraint("severity IN ('critical', 'high', 'medium', 'low')", name="ck_incidents_severity"),
        sa.CheckConstraint("priority IN ('p1', 'p2', 'p3', 'p4')", name="ck_incidents_priority"),
        sa.CheckConstraint("status IN ('open', 'in_progress', 'resolved', 'closed')", name="ck_incidents_status"),
        sa.CheckConstraint("version > 0", name="ck_incidents_version"),
        sa.CheckConstraint("length(btrim(title)) > 0 AND length(btrim(description)) BETWEEN 1 AND 4000",
                           name="ck_incidents_text"),
    )
    op.create_index("ix_incidents_department_updated", "incidents", ["department_id", "updated_at", "ticket_number"])
    op.create_index("ix_incidents_updated", "incidents", ["updated_at", "ticket_number"])
    op.create_index("ix_incidents_search", "incidents", ["search_vector"], postgresql_using="gin")
    op.create_table(
        "incident_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("incident_id", sa.Uuid(), sa.ForeignKey("incidents.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("changes", JSONB(), nullable=False),
        sa.Column("resolution", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("action IN ('created', 'assigned', 'classified', 'transitioned')",
                           name="ck_incident_events_action"),
        sa.CheckConstraint("resolution IS NULL OR length(btrim(resolution)) BETWEEN 1 AND 2000",
                           name="ck_incident_events_resolution"),
    )
    op.create_index("ix_incident_events_incident_id", "incident_events", ["incident_id", "id"])


def downgrade() -> None:
    op.execute("LOCK TABLE incidents, incident_events IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM incidents) THEN
                RAISE EXCEPTION 'Cannot downgrade while incident records exist';
            END IF;
        END $$;
    """)
    op.drop_table("incident_events")
    op.drop_table("incidents")
