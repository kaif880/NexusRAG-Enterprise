from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from email_validator import validate_email
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr, StrictBool, StringConstraints, model_validator

from nexusrag.security.permissions import Permission, RoleCode


def normalize_email(value: str) -> str:
    validated = validate_email(value.strip(), allow_smtputf8=False, check_deliverability=False)
    return (validated.ascii_email or validated.normalized).lower()


AccountEmail = Annotated[str, Field(max_length=254), AfterValidator(normalize_email)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
NewPassword = Annotated[SecretStr, Field(min_length=12, max_length=128)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class LoginInput(Input):
    email: Annotated[str, Field(min_length=1, max_length=254)]
    password: Annotated[SecretStr, Field(min_length=1, max_length=128)]


class UserCreate(Input):
    email: AccountEmail
    display_name: Name
    password: NewPassword
    department_id: UUID | None = None


class UserUpdate(Input):
    display_name: Name | None = None
    department_id: UUID | None = None

    @model_validator(mode="after")
    def validate_change(self) -> "UserUpdate":
        if not self.model_fields_set or ("display_name" in self.model_fields_set and self.display_name is None):
            raise ValueError("Provide a valid profile change.")
        return self


class Activation(Input):
    is_active: StrictBool


class RolesUpdate(Input):
    roles: Annotated[list[RoleCode], Field(min_length=1, max_length=3)]

    @model_validator(mode="after")
    def unique_roles(self) -> "RolesUpdate":
        if len(set(self.roles)) != len(self.roles):
            raise ValueError("Role codes must be unique.")
        return self


class DepartmentInput(Input):
    name: Name


class UserView(BaseModel):
    id: UUID
    email: str
    display_name: str
    department_id: UUID | None
    is_active: bool
    roles: list[RoleCode]
    created_at: datetime


class Profile(UserView):
    permissions: list[Permission]
    department_name: str | None


class SessionView(BaseModel):
    token_type: Literal["bearer"] = "bearer"
    access_token: str
    expires_in: int
    user: Profile


class RoleView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: RoleCode
    name: str


class DepartmentView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    created_at: datetime


class AuditView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    actor_id: UUID | None
    target_id: UUID | None
    action: str
    outcome: Literal["success", "failure", "denied"]
    request_id: UUID
    created_at: datetime


class Page[Item](BaseModel):
    items: list[Item]
    total: int
    limit: int
    offset: int
