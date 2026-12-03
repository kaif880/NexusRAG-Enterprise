from enum import StrEnum


class RoleCode(StrEnum):
    ADMIN = "admin"
    IT_ENGINEER = "it_engineer"
    EMPLOYEE = "employee"


class Permission(StrEnum):
    WORKSPACE_ACCESS = "workspace:access"
    IT_WORKSPACE = "it:workspace"
    ADMINISTRATION_PREVIEW = "administration:preview"
    USERS_MANAGE = "users:manage"
    ROLES_ASSIGN = "roles:assign"
    DEPARTMENTS_MANAGE = "departments:manage"
    AUDIT_READ = "audit:read"
    MONITORING_READ = "monitoring:read"
    DOCUMENT_READ = "documents:read"
    DOCUMENT_MANAGE = "documents:manage"
    DOCUMENT_PERMISSIONS = "documents:permissions"
    EMBEDDINGS_MANAGE = "embeddings:manage"
    INCIDENT_READ = "incidents:read"
    INCIDENT_WRITE = "incidents:write"
    APPROVAL_REQUEST = "approvals:request"
    APPROVAL_DECIDE = "approvals:decide"


ROLE_PERMISSIONS = {
    RoleCode.EMPLOYEE: frozenset({Permission.WORKSPACE_ACCESS, Permission.DOCUMENT_READ}),
    RoleCode.IT_ENGINEER: frozenset({
        Permission.WORKSPACE_ACCESS, Permission.IT_WORKSPACE, Permission.DOCUMENT_READ, Permission.DOCUMENT_MANAGE,
        Permission.INCIDENT_READ, Permission.INCIDENT_WRITE, Permission.APPROVAL_REQUEST,
    }),
    RoleCode.ADMIN: frozenset(Permission),
}


def grant_permissions(roles: list[str]) -> set[Permission]:
    return {permission for role in roles for permission in ROLE_PERMISSIONS.get(role, ())}
