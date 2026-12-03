from typing import Annotated

from fastapi import APIRouter, Depends, Request

from nexusrag.api.dependencies import require_permission
from nexusrag.models.identity import User
from nexusrag.schemas.observability import MonitoringSnapshot
from nexusrag.security.permissions import Permission

router = APIRouter(prefix="/monitoring", tags=["Observability"])
Read = Annotated[User, Depends(require_permission(Permission.MONITORING_READ))]


@router.get("/metrics")
def metrics(request: Request, _actor: Read) -> MonitoringSnapshot:
    return request.app.state.observability.snapshot()
