from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from nexusrag.schemas.identity import Input

Kind = Literal["incident", "support"]
Severity = Literal["critical", "high", "medium", "low"]
Priority = Literal["p1", "p2", "p3", "p4"]
Status = Literal["open", "in_progress", "resolved", "closed"]
Resolution = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000, pattern=r"^[^\x00]+$")]


class IncidentCreate(Input):
    kind: Kind = "incident"
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160, pattern=r"^[^\x00]+$")]
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000, pattern=r"^[^\x00]+$")]
    severity: Severity
    priority: Priority
    department_id: UUID | None = None


class IncidentQuery(Input):
    q: str | None = Field(default=None, max_length=120, pattern=r"^[^\x00]*$")
    kind: Kind | None = None
    status: Status | None = None
    severity: Severity | None = None
    priority: Priority | None = None
    department_id: UUID | None = None
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=100_000)


class IncidentChange(Input):
    version: int = Field(ge=1, strict=True)


class IncidentAssignment(IncidentChange):
    assignee_id: UUID | None


class IncidentClassification(IncidentChange):
    severity: Severity
    priority: Priority


class IncidentTransition(IncidentChange):
    status: Status
    resolution: Resolution | None = None


class IncidentSummary(BaseModel):
    id: UUID
    ticket_id: str
    kind: Kind
    title: str
    severity: Severity
    priority: Priority
    status: Status
    department_id: UUID
    department_name: str
    assignee_id: UUID | None
    assignee_name: str | None
    updated_at: datetime


class IncidentDetail(IncidentSummary):
    description: str
    created_by: UUID
    created_at: datetime
    version: int
    allowed_statuses: list[Status]


class IncidentHistory(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_name: str
    request_id: UUID
    action: Literal["created", "assigned", "classified", "transitioned", "plan_recorded"]
    changes: dict[str, tuple[str | None, str | None]]
    resolution: str | None
    created_at: datetime


class AssigneeView(BaseModel):
    id: UUID
    display_name: str
