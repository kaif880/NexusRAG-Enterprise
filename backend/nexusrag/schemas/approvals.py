from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from nexusrag.schemas.identity import Input
from nexusrag.schemas.investigations import DocumentEvidence, ResolutionAction, ResolutionEvidence

ApprovalState = Literal["pending", "approved", "rejected", "expired", "executed", "failed"]
DecisionValue = Literal["approved", "rejected"]


class DocumentSeal(Input):
    kind: Literal["document"] = "document"
    document_id: UUID
    chunk_id: UUID
    start: int = Field(ge=0)
    end: int = Field(ge=1)
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")


class ResolutionSeal(Input):
    kind: Literal["resolution"] = "resolution"
    incident_id: UUID
    event_id: int = Field(ge=1)
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")


EvidenceSeal = Annotated[DocumentSeal | ResolutionSeal, Field(discriminator="kind")]


class ProposalBinding(Input):
    id: UUID
    operation: Literal["record_resolution_plan"] = "record_resolution_plan"
    incident_id: UUID
    incident_version: int = Field(ge=1)
    requester_id: UUID
    recommendation: ResolutionAction
    risk: Literal["low", "moderate", "high"]
    template_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    runbook: DocumentSeal
    supporting_evidence: EvidenceSeal
    expires: int = Field(ge=1)


class SubmitProposal(Input):
    receipt: str = Field(min_length=1, max_length=4096)


class ProposalSummary(Input):
    id: UUID
    incident_id: UUID
    ticket_id: str
    requester_id: UUID
    recommendation: ResolutionAction
    risk: Literal["low", "moderate", "high"]
    state: ApprovalState
    expires_at: datetime
    approver_id: UUID | None
    outcome: str | None


class ProposalDetail(ProposalSummary):
    operation: Literal["record_resolution_plan"]
    incident_version: int
    step: str
    prerequisites: tuple[str, ...]
    verification: tuple[str, ...]
    rollback: str | None
    evidence: list[DocumentEvidence | ResolutionEvidence]
    evidence_current: bool
    available_actions: list[Literal["approve", "reject", "execute"]]
