from sqlalchemy import func, select

from nexusrag.errors import ApiError
from nexusrag.models.identity import Department, User
from nexusrag.models.incidents import Incident, IncidentEvent
from nexusrag.repositories.incident_queries import department_scope, eligible_assignees, find_incident, search_scope
from nexusrag.schemas.identity import DepartmentView, Page
from nexusrag.schemas.incidents import AssigneeView, IncidentDetail, IncidentHistory, IncidentSummary
from nexusrag.services.audit import record_event

TRANSITIONS = {"open": ("in_progress",), "in_progress": ("resolved",),
               "resolved": ("in_progress", "closed"), "closed": ()}


def summary(ticket, department_name, assignee_name):
    return IncidentSummary(
        id=ticket.id, ticket_id=ticket.ticket_id, kind=ticket.kind, title=ticket.title, status=ticket.status,
        severity=ticket.severity, priority=ticket.priority, department_id=ticket.department_id,
        department_name=department_name, assignee_id=ticket.assignee_id, assignee_name=assignee_name,
        updated_at=ticket.updated_at,
    )


def detail(db, ticket):
    department = db.get(Department, ticket.department_id)
    assignee_name = db.scalar(select(User.display_name).where(User.id == ticket.assignee_id)) if ticket.assignee_id else None
    return IncidentDetail(
        **summary(ticket, department.name, assignee_name).model_dump(),
        description=ticket.description, created_at=ticket.created_at, created_by=ticket.created_by,
        version=ticket.version, allowed_statuses=list(TRANSITIONS[ticket.status]),
    )


def deny(db, actor, correlation, action, *, target=None):
    record_event(db, correlation, action, "denied", actor_id=actor.id, target_id=target)
    db.commit()


def scoped_ticket(db, actor, incident_id, correlation, *, lock=False):
    ticket = find_incident(db, actor, incident_id, lock=lock)
    if ticket is None:
        deny(db, actor, correlation, "incident_access_denied", target=incident_id)
        raise ApiError(404, "incident_not_found", "Ticket not found.")
    return ticket


def list_incidents(db, actor, filters):
    """Read only and scoped to the authenticated actor supplied by the caller."""
    predicates = search_scope(actor, filters)
    total = db.scalar(select(func.count()).select_from(Incident).where(*predicates))
    rows = db.execute(select(Incident, Department.name, User.display_name).join(
        Department, Department.id == Incident.department_id,
    ).outerjoin(User, User.id == Incident.assignee_id).where(*predicates).order_by(
        Incident.updated_at.desc(), Incident.ticket_number.desc(),
    ).limit(filters.limit).offset(filters.offset))
    return Page[IncidentSummary](items=[summary(*row) for row in rows], total=total,
                                 limit=filters.limit, offset=filters.offset)


def get_incident(db, actor, incident_id, correlation):
    return detail(db, scoped_ticket(db, actor, incident_id, correlation))


def list_departments(db, actor, q, limit, offset):
    predicates = [department_scope(actor, Department.id)]
    if q:
        predicates.append(Department.name.icontains(q, autoescape=True))
    total = db.scalar(select(func.count()).select_from(Department).where(*predicates))
    rows = db.scalars(select(Department).where(*predicates).order_by(Department.name, Department.id)
                      .limit(limit).offset(offset))
    return Page[DepartmentView](items=[DepartmentView.model_validate(item) for item in rows], total=total,
                                limit=limit, offset=offset)


def list_assignees(db, actor, incident_id, correlation, q, limit):
    ticket = scoped_ticket(db, actor, incident_id, correlation)
    query = eligible_assignees(ticket.department_id)
    if q:
        query = query.where(User.display_name.icontains(q, autoescape=True))
    rows = db.execute(query.order_by(User.display_name, User.id).limit(limit)).mappings()
    return [AssigneeView.model_validate(row) for row in rows]


def history(db, actor, incident_id, correlation, limit, offset):
    ticket = scoped_ticket(db, actor, incident_id, correlation)
    predicate = IncidentEvent.incident_id == ticket.id
    total = db.scalar(select(func.count()).select_from(IncidentEvent).where(predicate))
    rows = db.execute(select(IncidentEvent, User.display_name).join(
        User, User.id == IncidentEvent.actor_id,
    ).where(predicate).order_by(IncidentEvent.id.desc()).limit(limit).offset(offset))
    return Page[IncidentHistory](items=[
        IncidentHistory(id=event.id, actor_name=name, request_id=event.request_id, action=event.action,
                        changes=event.changes, resolution=event.resolution, created_at=event.created_at)
        for event, name in rows
    ], total=total, limit=limit, offset=offset)


def save(db, actor, ticket, correlation, action, changes, resolution=None):
    db.add(IncidentEvent(incident_id=ticket.id, actor_id=actor.id, request_id=correlation,
                         action=action, changes=changes, resolution=resolution))
    record_event(db, correlation, f"incident_{action}", "success", actor_id=actor.id, target_id=ticket.id)
    db.flush()
    result = detail(db, ticket)
    db.commit()
    return result


def create(db, actor, body, correlation):
    department_id = body.department_id or actor.department_id
    if department_id is None:
        raise ApiError(422, "incident_department_required", "Choose a department for the ticket.")
    department = db.scalar(select(Department.id).where(
        Department.id == department_id, department_scope(actor, Department.id),
    ))
    if department is None:
        deny(db, actor, correlation, "incident_department_denied")
        raise ApiError(404, "department_not_found", "Department not found.")
    ticket = Incident(**body.model_dump(exclude={"department_id"}), department_id=department_id, created_by=actor.id)
    db.add(ticket)
    db.flush()
    return save(db, actor, ticket, correlation, "created",
                {name: [None, getattr(ticket, name)] for name in ("status", "severity", "priority")})


def update(db, actor, incident_id, correlation, body, action):
    ticket = scoped_ticket(db, actor, incident_id, correlation, lock=True)
    if ticket.version != body.version:
        raise ApiError(409, "incident_version_conflict", "The ticket changed. Reload it and try again.")
    if ticket.status == "closed":
        raise ApiError(409, "incident_closed", "Closed tickets cannot be changed.")
    resolution = None
    if action == "assigned":
        if body.assignee_id is not None and db.execute(
            eligible_assignees(ticket.department_id).where(User.id == body.assignee_id),
        ).first() is None:
            deny(db, actor, correlation, "incident_assignment_denied", target=incident_id)
            raise ApiError(422, "incident_assignee_ineligible", "Choose an active IT assignee in this department.")
        values = {"assignee_id": body.assignee_id}
    elif action == "classified":
        values = {"severity": body.severity, "priority": body.priority}
    else:
        if body.status not in TRANSITIONS[ticket.status]:
            raise ApiError(409, "incident_transition_invalid", "This status change is unavailable.")
        resolution = body.resolution
        if (body.status == "resolved") != bool(resolution):
            raise ApiError(422, "incident_resolution_invalid", "Enter a resolution only when resolving the ticket.")
        values = {"status": body.status}

    changes = {}
    for name, value in values.items():
        previous = getattr(ticket, name)
        if previous != value:
            changes[name] = [str(previous) if previous is not None else None, str(value) if value is not None else None]
            setattr(ticket, name, value)
    if not changes:
        return detail(db, ticket)
    ticket.version += 1
    ticket.updated_at = func.clock_timestamp()
    return save(db, actor, ticket, correlation, action, changes, resolution)
