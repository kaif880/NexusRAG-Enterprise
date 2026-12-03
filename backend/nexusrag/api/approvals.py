from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import text

from nexusrag.api.dependencies import AuthSettings, Credentials, Db, get_current_user, request_id, require_permission
from nexusrag.errors import ApiError
from nexusrag.models.identity import User
from nexusrag.schemas.approvals import ApprovalState, ProposalDetail, ProposalSummary, SubmitProposal
from nexusrag.schemas.identity import Page
from nexusrag.security.permissions import Permission
from nexusrag.services import approvals


def require_schema(db: Db) -> None:
    if not db.scalar(text("SELECT to_regclass('action_proposals') IS NOT NULL")):
        raise ApiError(503, "approval_schema_unavailable", "Apply the approval database migration.")


router = APIRouter(prefix="/approvals", tags=["Ticket action approvals"])
Read = Annotated[User, Depends(require_permission(Permission.APPROVAL_REQUEST))]
Submit = Annotated[User, Depends(require_permission(Permission.APPROVAL_REQUEST, mutation=True))]
Decide = Annotated[User, Depends(require_permission(Permission.APPROVAL_DECIDE, mutation=True))]
Schema = Annotated[None, Depends(require_schema)]


@router.get("")
def queue(db: Db, actor: Read, _schema: Schema, state: ApprovalState | None = None,
          limit: Annotated[int, Query(ge=1, le=100)] = 20,
          offset: Annotated[int, Query(ge=0, le=100_000)] = 0) -> Page[ProposalSummary]:
    return approvals.queue(db, actor, state, limit, offset)


@router.get("/{proposal_id}")
def detail(proposal_id: UUID, request: Request, db: Db, actor: Read, settings: AuthSettings,
           _schema: Schema) -> ProposalDetail:
    return approvals.get(db, actor, settings, proposal_id, request_id(request))


@router.post("")
def submit(body: SubmitProposal, request: Request, db: Db, actor: Submit, settings: AuthSettings,
           _schema: Schema) -> ProposalSummary:
    return approvals.submit(db, actor, settings, body.receipt, request_id(request))


@router.post("/{proposal_id}/{action}")
def advance(proposal_id: UUID, action: Literal["approve", "reject", "execute"], request: Request, db: Db,
            actor: Decide, settings: AuthSettings, credentials: Credentials, _schema: Schema) -> ProposalSummary:
    result = approvals.advance(db, actor, settings, proposal_id, action, request_id(request),
                               lambda: get_current_user(settings, db, credentials))
    if action == "execute" and result.state != "executed":
        request.state.monitoring_outcome = "failed"
    return result
