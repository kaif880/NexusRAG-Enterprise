from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from nexusrag.api.dependencies import Db, request_id, require_permission
from nexusrag.models.identity import User
from nexusrag.schemas.identity import (
    Activation, AuditView, DepartmentInput, DepartmentView, Page, RoleView, RolesUpdate,
    UserCreate, UserUpdate, UserView,
)
from nexusrag.security.permissions import Permission
from nexusrag.services import administration

router = APIRouter(tags=["Administration"])
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=100_000)]
ReadUsers = Annotated[User, Depends(require_permission(Permission.USERS_MANAGE))]
ManageUsers = Annotated[User, Depends(require_permission(Permission.USERS_MANAGE, mutation=True))]
AssignRoles = Annotated[User, Depends(require_permission(Permission.ROLES_ASSIGN, mutation=True))]
ReadDepartments = Annotated[User, Depends(require_permission(Permission.DEPARTMENTS_MANAGE))]
ManageDepartments = Annotated[User, Depends(require_permission(Permission.DEPARTMENTS_MANAGE, mutation=True))]
ReadAudit = Annotated[User, Depends(require_permission(Permission.AUDIT_READ))]


@router.get("/users")
def list_users(
    db: Db, _actor: ReadUsers, limit: Limit = 20, offset: Offset = 0,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> Page[UserView]:
    return administration.list_users(db, limit, offset, q)


@router.post("/users", status_code=201)
def add_user(body: UserCreate, request: Request, db: Db, actor: ManageUsers) -> UserView:
    return administration.add_user(body, request_id(request), db, actor)


@router.patch("/users/{user_id}")
def update_user(user_id: UUID, body: UserUpdate, request: Request, db: Db, actor: ManageUsers) -> UserView:
    return administration.update_user(user_id, body, request_id(request), db, actor)


@router.patch("/users/{user_id}/status")
def set_status(user_id: UUID, body: Activation, request: Request, db: Db, actor: ManageUsers) -> UserView:
    return administration.set_status(user_id, body, request_id(request), db, actor)


@router.get("/roles")
def list_roles(db: Db, _actor: ReadUsers) -> list[RoleView]:
    return administration.list_roles(db)


@router.put("/users/{user_id}/roles")
def replace_roles(user_id: UUID, body: RolesUpdate, request: Request, db: Db, actor: AssignRoles) -> UserView:
    return administration.replace_roles(user_id, body, request_id(request), db, actor)


@router.get("/departments")
def list_departments(db: Db, _actor: ReadDepartments, limit: Limit = 20, offset: Offset = 0) -> Page[DepartmentView]:
    return administration.list_departments(db, limit, offset)


@router.post("/departments", status_code=201)
def add_department(body: DepartmentInput, request: Request, db: Db, actor: ManageDepartments) -> DepartmentView:
    return administration.add_department(body, request_id(request), db, actor)


@router.patch("/departments/{department_id}")
def rename_department(
    department_id: UUID, body: DepartmentInput, request: Request, db: Db, actor: ManageDepartments,
) -> DepartmentView:
    return administration.rename_department(department_id, body, request_id(request), db, actor)


@router.get("/audit-logs")
def list_audit_events(db: Db, _actor: ReadAudit, limit: Limit = 20, offset: Offset = 0,
                      category: Literal["ai", "approvals"] | None = None) -> Page[AuditView]:
    return administration.list_audit_events(db, limit, offset, category)
