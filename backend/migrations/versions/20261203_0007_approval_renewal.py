"""Allow a new signed request after an earlier proposal reaches a terminal state."""

from alembic import op
from sqlalchemy import text

revision = "20261203_0007"
down_revision = "20261203_0006"
branch_labels = None
depends_on = None

FIELDS = ["incident_id", "incident_version", "requester_id", "recommendation"]


def upgrade() -> None:
    op.create_index("uq_action_proposals_live_intent", "action_proposals", FIELDS, unique=True,
                    postgresql_where=text("state IN ('pending','approved')"))
    op.drop_constraint("uq_action_proposals_intent", "action_proposals", type_="unique")


def downgrade() -> None:
    op.create_unique_constraint("uq_action_proposals_intent", "action_proposals", FIELDS)
    op.drop_index("uq_action_proposals_live_intent", table_name="action_proposals")
