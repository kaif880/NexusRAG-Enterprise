from collections.abc import Callable
from typing import TypeVar
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from nexusrag.errors import ApiError
from nexusrag.models.identity import AuditEvent, Department, Role, User
from nexusrag.repositories.pagination import select_page
from nexusrag.schemas.identity import (
    Activation, AuditView, DepartmentInput, DepartmentView, Page, RoleView, RolesUpdate,
    UserCreate, UserUpdate, UserView,
)
from nexusrag.security.permissions import RoleCode
from nexusrag.services.audit import record_event
from nexusrag.services.identity import (
    active_admin_count, create_user, deactivate, load_user, require_department, role_codes, user_view,
)

Record = TypeVar("Record")
View = TypeVar("View")


def paginate(
    db: Session, query: Select[tuple[Record]], limit: int, offset: int, convert: Callable[[Record], View],
) -> Page[View]:
    rows, total = select_page(db, query, limit, offset)
    return Page(items=[convert(row) for row in rows], total=total, limit=limit, offset=offset)


def find_user(db: Session, user_id: UUID, *, lock: bool = False) -> User:
    user = load_user(db, user_id, lock=lock)
    if user is None:
        raise ApiError(404, "user_not_found", "User not found.")
    return user


def protect_last_admin(db: Session, event_id: UUID, actor: User, target: User, action: str) -> None:
    if target.is_active and RoleCode.ADMIN in role_codes(target) and active_admin_count(db, target.id) == 0:
        record_event(db, event_id, action, "denied", actor_id=actor.id, target_id=target.id)
        db.commit()
        raise ApiError(409, "last_active_administrator", "At least one active administrator is required.")


def list_users(
    db: Session, limit: int, offset: int, q: str | None,
) -> Page[UserView]:
    query = select(User).order_by(User.email, User.id)
    if q and q.strip():
        term = q.strip()
        query = query.where(User.email.icontains(term, autoescape=True) | User.display_name.icontains(term, autoescape=True))
    return paginate(db, query, limit, offset, user_view)


def add_user(body: UserCreate, event_id: UUID, db: Session, actor: User) -> UserView:
    user = create_user(db, body)
    record_event(db, event_id, "user_created", "success", actor_id=actor.id, target_id=user.id)
    db.commit()
    return user_view(user)


def update_user(user_id: UUID, body: UserUpdate, event_id: UUID, db: Session, actor: User) -> UserView:
    user = find_user(db, user_id, lock=True)
    if body.display_name is not None:
        user.display_name = body.display_name
    if "department_id" in body.model_fields_set:
        require_department(db, body.department_id)
        user.department_id = body.department_id
    record_event(db, event_id, "user_updated", "success", actor_id=actor.id, target_id=user.id)
    db.commit()
    return user_view(user)


def set_status(user_id: UUID, body: Activation, event_id: UUID, db: Session, actor: User) -> UserView:
    user = find_user(db, user_id, lock=True)
    action = "account_activated" if body.is_active else "account_deactivated"
    if body.is_active:
        user.is_active = True
    else:
        protect_last_admin(db, event_id, actor, user, action)
        deactivate(db, user)
    record_event(db, event_id, action, "success", actor_id=actor.id, target_id=user.id)
    db.commit()
    return user_view(user)


def list_roles(db: Session) -> list[RoleView]:
    return [RoleView.model_validate(role) for role in db.scalars(select(Role).order_by(Role.code))]


def replace_roles(user_id: UUID, body: RolesUpdate, event_id: UUID, db: Session, actor: User) -> UserView:
    user = find_user(db, user_id, lock=True)
    if RoleCode.ADMIN not in body.roles:
        protect_last_admin(db, event_id, actor, user, "roles_changed")
    assigned = list(db.scalars(select(Role).where(Role.code.in_(body.roles)).order_by(Role.code)))
    if len(assigned) != len(body.roles):
        raise ApiError(503, "identity_unavailable", "Identity roles are unavailable. Apply the database migrations.")
    user.roles = assigned
    record_event(db, event_id, "roles_changed", "success", actor_id=actor.id, target_id=user.id)
    db.commit()
    return user_view(user)


def list_departments(db: Session, limit: int, offset: int) -> Page[DepartmentView]:
    query = select(Department).order_by(func.lower(Department.name), Department.id)
    return paginate(db, query, limit, offset, DepartmentView.model_validate)


def add_department(body: DepartmentInput, event_id: UUID, db: Session, actor: User) -> DepartmentView:
    department = Department(name=body.name)
    db.add(department)
    db.flush()
    record_event(db, event_id, "department_created", "success", actor_id=actor.id, target_id=department.id)
    db.commit()
    return DepartmentView.model_validate(department)


def rename_department(
    department_id: UUID, body: DepartmentInput, event_id: UUID, db: Session, actor: User,
) -> DepartmentView:
    department = db.get(Department, department_id, with_for_update=True)
    if department is None:
        raise ApiError(404, "department_not_found", "Department not found.")
    department.name = body.name
    record_event(db, event_id, "department_updated", "success", actor_id=actor.id, target_id=department.id)
    db.commit()
    return DepartmentView.model_validate(department)


def list_audit_events(db: Session, limit: int, offset: int, category=None) -> Page[AuditView]:
    query = select(AuditEvent)
    if category == "ai":
        query = query.where(AuditEvent.action.startswith("ai_", autoescape=True)
                            | AuditEvent.action.startswith("mcp_", autoescape=True))
    elif category == "approvals":
        query = query.where(AuditEvent.action.startswith("approval_", autoescape=True))
    query = query.order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
    return paginate(db, query, limit, offset, AuditView.model_validate)
