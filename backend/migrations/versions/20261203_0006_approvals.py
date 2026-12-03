"""Add action proposals and human decisions."""

import sqlalchemy as sa
from alembic import op

revision = "20261203_0006"
down_revision = "20261203_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "action_proposals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("incident_id", sa.Uuid(), sa.ForeignKey("incidents.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("requester_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("incident_version", sa.Integer(), nullable=False),
        sa.Column("recommendation", sa.String(40), nullable=False),
        sa.Column("risk", sa.String(8), nullable=False),
        sa.Column("receipt", sa.String(4096), nullable=False),
        sa.Column("state", sa.String(10), server_default="pending", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("outcome", sa.String(40)),
        sa.CheckConstraint("state IN ('pending','approved','rejected','expired','executed','failed')",
                           name="ck_action_proposals_state"),
        sa.CheckConstraint("risk IN ('low','moderate','high')", name="ck_action_proposals_risk"),
        sa.CheckConstraint("incident_version > 0", name="ck_action_proposals_version"),
        sa.UniqueConstraint("incident_id", "incident_version", "requester_id", "recommendation",
                            name="uq_action_proposals_intent"),
    )
    op.create_index("ix_action_proposals_queue", "action_proposals", ["created_at", "id"])
    op.execute("""
        CREATE FUNCTION enforce_action_proposal_update() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF (NEW.id, NEW.incident_id, NEW.requester_id, NEW.incident_version, NEW.recommendation,
                NEW.risk, NEW.receipt, NEW.expires_at, NEW.created_at) IS DISTINCT FROM
               (OLD.id, OLD.incident_id, OLD.requester_id, OLD.incident_version, OLD.recommendation,
                OLD.risk, OLD.receipt, OLD.expires_at, OLD.created_at) THEN
                RAISE EXCEPTION 'Proposal parameters are immutable';
            END IF;
            IF NOT ((OLD.state = 'pending' AND NEW.state IN ('approved','rejected','expired'))
                    OR (OLD.state = 'approved' AND NEW.state IN ('executed','failed','expired'))) THEN
                RAISE EXCEPTION 'Invalid approval state transition';
            END IF;
            RETURN NEW;
        END $$;
    """)
    op.execute("""
        CREATE TRIGGER action_proposal_update BEFORE UPDATE ON action_proposals
        FOR EACH ROW EXECUTE FUNCTION enforce_action_proposal_update()
    """)
    op.create_table(
        "approval_decisions",
        sa.Column("proposal_id", sa.Uuid(), sa.ForeignKey("action_proposals.id", ondelete="RESTRICT"), primary_key=True),
        sa.Column("approver_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("decision", sa.String(10), nullable=False),
        sa.Column("seal", sa.String(64), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("decision IN ('approved','rejected')", name="ck_approval_decisions_value"),
    )
    op.drop_constraint("ck_incident_events_action", "incident_events")
    op.create_check_constraint("ck_incident_events_action", "incident_events",
                               "action IN ('created','assigned','classified','transitioned','plan_recorded')")


def downgrade() -> None:
    op.execute("LOCK TABLE action_proposals, approval_decisions IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM action_proposals) THEN
                RAISE EXCEPTION 'Cannot downgrade while action proposals exist';
            END IF;
        END $$;
    """)
    op.drop_constraint("ck_incident_events_action", "incident_events")
    op.create_check_constraint("ck_incident_events_action", "incident_events",
                               "action IN ('created','assigned','classified','transitioned')")
    op.drop_table("approval_decisions")
    op.drop_table("action_proposals")
    op.execute("DROP FUNCTION enforce_action_proposal_update()")
