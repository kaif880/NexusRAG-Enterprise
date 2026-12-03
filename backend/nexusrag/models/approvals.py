from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from nexusrag.models.identity import Base


class ActionProposal(Base):
    __tablename__ = "action_proposals"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    incident_id: Mapped[UUID] = mapped_column(ForeignKey("incidents.id", ondelete="RESTRICT"))
    requester_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    incident_version: Mapped[int]
    recommendation: Mapped[str] = mapped_column(String(40))
    risk: Mapped[str] = mapped_column(String(8))
    receipt: Mapped[str] = mapped_column(String(4096))
    state: Mapped[str] = mapped_column(String(10), server_default="pending")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    outcome: Mapped[str | None] = mapped_column(String(40))

    __table_args__ = (
        CheckConstraint("state IN ('pending','approved','rejected','expired','executed','failed')",
                        name="ck_action_proposals_state"),
        CheckConstraint("risk IN ('low','moderate','high')", name="ck_action_proposals_risk"),
        CheckConstraint("incident_version > 0", name="ck_action_proposals_version"),
        Index("uq_action_proposals_live_intent", "incident_id", "incident_version", "requester_id", "recommendation",
              unique=True, postgresql_where=text("state IN ('pending','approved')")),
        Index("ix_action_proposals_queue", "created_at", "id"),
    )


class ApprovalDecision(Base):
    __tablename__ = "approval_decisions"

    proposal_id: Mapped[UUID] = mapped_column(ForeignKey("action_proposals.id", ondelete="RESTRICT"), primary_key=True)
    approver_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    decision: Mapped[str] = mapped_column(String(10))
    seal: Mapped[str] = mapped_column(String(64))
    request_id: Mapped[UUID]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("decision IN ('approved','rejected')", name="ck_approval_decisions_value"),
    )
