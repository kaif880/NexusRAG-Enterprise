from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import text

from nexusrag.api.dependencies import Db, request_id, require_permission
from nexusrag.errors import ApiError
from nexusrag.models.identity import User
from nexusrag.schemas.identity import DepartmentView, Page
from nexusrag.schemas.incidents import (
    AssigneeView, IncidentAssignment, IncidentClassification, IncidentCreate, IncidentDetail, IncidentHistory,
    IncidentQuery, IncidentSummary, IncidentTransition,
)
from nexusrag.security.permissions import Permission
from nexusrag.services import incidents

def require_schema(db: Db) -> None:
    if not db.scalar(text("SELECT to_regclass('incidents') IS NOT NULL AND to_regclass('incident_events') IS NOT NULL")):
        raise ApiError(503, "incident_schema_unavailable", "Apply the incident database migration.")


router = APIRouter(prefix="/incidents", tags=["Incidents and tickets"])
Read = Annotated[User, Depends(require_permission(Permission.INCIDENT_READ))]
Write = Annotated[User, Depends(require_permission(Permission.INCIDENT_WRITE, mutation=True))]
Schema = Annotated[None, Depends(require_schema)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=100_000)]
NameQuery = Annotated[str | None, Query(max_length=100, pattern=r"^[^\x00]*$")]


@router.get("")
def search(db: Db, actor: Read, _schema: Schema, filters: Annotated[IncidentQuery, Query()]) -> Page[IncidentSummary]:
    return incidents.list_incidents(db, actor, filters)


@router.post("", status_code=201)
def create(body: IncidentCreate, request: Request, db: Db, actor: Write, _schema: Schema) -> IncidentDetail:
    return incidents.create(db, actor, body, request_id(request))


@router.get("/departments")
def departments(db: Db, actor: Read, q: NameQuery = None, limit: Limit = 20, offset: Offset = 0) -> Page[DepartmentView]:
    return incidents.list_departments(db, actor, q, limit, offset)


@router.get("/{incident_id}")
def get(incident_id: UUID, request: Request, db: Db, actor: Read, _schema: Schema) -> IncidentDetail:
    return incidents.get_incident(db, actor, incident_id, request_id(request))


@router.get("/{incident_id}/history")
def history(incident_id: UUID, request: Request, db: Db, actor: Read, _schema: Schema, limit: Limit = 20,
            offset: Offset = 0) -> Page[IncidentHistory]:
    return incidents.history(db, actor, incident_id, request_id(request), limit, offset)


@router.get("/{incident_id}/assignees")
def assignees(incident_id: UUID, request: Request, db: Db, actor: Read, _schema: Schema, q: NameQuery = None,
              limit: Limit = 30) -> list[AssigneeView]:
    return incidents.list_assignees(db, actor, incident_id, request_id(request), q, limit)


@router.patch("/{incident_id}/assignment")
def assign(incident_id: UUID, body: IncidentAssignment, request: Request, db: Db, actor: Write,
           _schema: Schema) -> IncidentDetail:
    return incidents.update(db, actor, incident_id, request_id(request), body, "assigned")


@router.patch("/{incident_id}/classification")
def classify(incident_id: UUID, body: IncidentClassification, request: Request, db: Db, actor: Write,
             _schema: Schema) -> IncidentDetail:
    return incidents.update(db, actor, incident_id, request_id(request), body, "classified")


@router.patch("/{incident_id}/status")
def transition(incident_id: UUID, body: IncidentTransition, request: Request, db: Db, actor: Write,
               _schema: Schema) -> IncidentDetail:
    return incidents.update(db, actor, incident_id, request_id(request), body, "transitioned")
