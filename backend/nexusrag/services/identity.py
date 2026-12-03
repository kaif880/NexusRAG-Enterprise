from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session, load_only, raiseload

from nexusrag.errors import ApiError
from nexusrag.models.identity import Department, RefreshSession, Role, User, user_roles
from nexusrag.schemas.identity import Profile, UserCreate, UserView
from nexusrag.security.credentials import hash_password
from nexusrag.security.permissions import RoleCode, grant_permissions

# All administrator mutations and bootstrap take this transaction-scoped lock first.
ADMIN_GUARD = 46375423011287511


def lock_admin_changes(db: Session) -> None:
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": ADMIN_GUARD})


def load_user(db: Session, user_id: UUID, *, lock: bool = False, restricted: bool = False) -> User | None:
    statement = select(User).where(User.id == user_id).execution_options(populate_existing=True)
    if restricted:
        statement = statement.options(load_only(User.id, User.is_active, User.department_id, raiseload=True),
                                      raiseload(User.department))
    return db.scalar(statement.with_for_update() if lock else statement)


def role_codes(user: User) -> list[RoleCode]:
    return sorted(RoleCode(role.code) for role in user.roles)


def user_view(user: User) -> UserView:
    return UserView(
        id=user.id, email=user.email, display_name=user.display_name, department_id=user.department_id,
        is_active=user.is_active, roles=role_codes(user), created_at=user.created_at,
    )


def profile(user: User) -> Profile:
    account = user_view(user)
    return Profile(
        **account.model_dump(), permissions=sorted(grant_permissions(account.roles)),
        department_name=user.department.name if user.department else None,
    )


def active_admin_count(db: Session, excluding: UUID | None = None) -> int:
    query = select(func.count()).select_from(User).join(user_roles).where(
        User.is_active.is_(True), user_roles.c.role_code == RoleCode.ADMIN,
    )
    if excluding is not None:
        query = query.where(User.id != excluding)
    return db.scalar(query) or 0


def require_department(db: Session, department_id: UUID | None) -> None:
    if department_id is not None and db.get(Department, department_id) is None:
        raise ApiError(404, "department_not_found", "Department not found.")


def create_user(db: Session, body: UserCreate, role: RoleCode = RoleCode.EMPLOYEE) -> User:
    require_department(db, body.department_id)
    assigned_role = db.get(Role, role)
    if assigned_role is None:
        raise ApiError(503, "identity_unavailable", "Identity roles are unavailable. Apply the database migrations.")
    user = User(
        email=body.email, display_name=body.display_name,
        password_hash=hash_password(body.password.get_secret_value()),
        department_id=body.department_id, roles=[assigned_role],
    )
    db.add(user)
    db.flush()
    return user


def revoke_sessions(db: Session, now: datetime, *, user_id: UUID | None = None, family_id: UUID | None = None) -> None:
    statement = update(RefreshSession).where(RefreshSession.revoked_at.is_(None))
    if family_id is None and user_id is None:
        raise ValueError("A user or session family is required.")
    if user_id is not None:
        statement = statement.where(RefreshSession.user_id == user_id)
    if family_id is not None:
        statement = statement.where(RefreshSession.family_id == family_id)
    db.execute(statement.values(revoked_at=now))


def deactivate(db: Session, user: User) -> None:
    user.is_active = False
    revoke_sessions(db, datetime.now(UTC), user_id=user.id)
