import re

from sqlalchemy import and_, false, func, literal_column, select, true

from nexusrag.models.identity import Role, User
from nexusrag.models.incidents import Incident
from nexusrag.security.permissions import RoleCode

_SEARCH_CONFIG = literal_column("'simple'::regconfig")
_TICKET_ID = re.compile(r"(INC|REQ)-([0-9]{1,18})", re.IGNORECASE | re.ASCII)
ASSIGNABLE_ROLES = (RoleCode.ADMIN, RoleCode.IT_ENGINEER)


def department_scope(actor: User, department_column):
    roles = {role.code for role in actor.roles}
    if not actor.is_active:
        return false()
    if RoleCode.ADMIN in roles:
        return true()
    if RoleCode.IT_ENGINEER in roles and actor.department_id is not None:
        return department_column == actor.department_id
    return false()


def search_scope(actor, filters):
    predicates = [department_scope(actor, Incident.department_id)]
    for column in (Incident.kind, Incident.status, Incident.severity, Incident.priority, Incident.department_id):
        value = getattr(filters, column.key)
        if value is not None:
            predicates.append(column == value)
    if filters.q and (query := filters.q.strip()):
        ticket = _TICKET_ID.fullmatch(query)
        if ticket:
            prefix, number = ticket.groups()
            predicates.append(and_(Incident.ticket_number == int(number),
                                   Incident.kind == ("incident" if prefix.upper() == "INC" else "support")))
        else:
            predicates.append(Incident.search_vector.bool_op("@@")(func.plainto_tsquery(_SEARCH_CONFIG, query)))
    return predicates


def find_incident(db, actor, incident_id, *, lock=False):
    query = select(Incident).where(Incident.id == incident_id, department_scope(actor, Incident.department_id))
    return db.scalar(query.with_for_update() if lock else query)


def eligible_assignees(department_id):
    return select(User.id, User.display_name).where(
        User.is_active.is_(True), User.department_id == department_id,
        User.roles.any(Role.code.in_(ASSIGNABLE_ROLES)),
    )
