from uuid import UUID

from sqlalchemy.orm import Session

from nexusrag.models.identity import AuditEvent


def record_event(
    db: Session, request_id: UUID, action: str, outcome: str,
    *, actor_id: UUID | None = None, target_id: UUID | None = None,
) -> None:
    db.add(AuditEvent(
        request_id=request_id, action=action, outcome=outcome, actor_id=actor_id, target_id=target_id,
    ))
