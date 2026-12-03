from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, CheckConstraint, Computed, DateTime, ForeignKey, Identity, Index, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from nexusrag.models.identity import Base


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    ticket_number: Mapped[int] = mapped_column(BigInteger, Identity(always=True), unique=True)
    kind: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(12))
    priority: Mapped[str] = mapped_column(String(2))
    status: Mapped[str] = mapped_column(String(16), server_default="open")
    version: Mapped[int] = mapped_column(server_default="1")
    department_id: Mapped[UUID] = mapped_column(ForeignKey("departments.id", ondelete="RESTRICT"))
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    assignee_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR, Computed("to_tsvector('simple'::regconfig, title::text || ' '::text || description)", persisted=True),
        deferred=True,
    )

    __table_args__ = (
        CheckConstraint("kind IN ('incident', 'support')", name="ck_incidents_kind"),
        CheckConstraint("severity IN ('critical', 'high', 'medium', 'low')", name="ck_incidents_severity"),
        CheckConstraint("priority IN ('p1', 'p2', 'p3', 'p4')", name="ck_incidents_priority"),
        CheckConstraint("status IN ('open', 'in_progress', 'resolved', 'closed')", name="ck_incidents_status"),
        CheckConstraint("version > 0", name="ck_incidents_version"),
        CheckConstraint("length(btrim(title)) > 0 AND length(btrim(description)) BETWEEN 1 AND 4000",
                        name="ck_incidents_text"),
        Index("ix_incidents_department_updated", "department_id", "updated_at", "ticket_number"),
        Index("ix_incidents_updated", "updated_at", "ticket_number"),
        Index("ix_incidents_search", "search_vector", postgresql_using="gin"),
    )

    @property
    def ticket_id(self) -> str:
        return f"{'INC' if self.kind == 'incident' else 'REQ'}-{self.ticket_number:06d}"


class IncidentEvent(Base):
    __tablename__ = "incident_events"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    incident_id: Mapped[UUID] = mapped_column(ForeignKey("incidents.id", ondelete="RESTRICT"))
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    request_id: Mapped[UUID]
    action: Mapped[str] = mapped_column(String(20))
    changes: Mapped[dict] = mapped_column(JSONB)
    resolution: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("action IN ('created','assigned','classified','transitioned','plan_recorded')",
                        name="ck_incident_events_action"),
        CheckConstraint("resolution IS NULL OR length(btrim(resolution)) BETWEEN 1 AND 2000",
                        name="ck_incident_events_resolution"),
        Index("ix_incident_events_incident_id", "incident_id", "id"),
    )
