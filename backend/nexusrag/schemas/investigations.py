from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from nexusrag.schemas.identity import Input
from nexusrag.schemas.incidents import Kind, Priority, Severity, Status

Cause = Literal["connectivity", "access", "configuration", "service_availability", "capacity", "dependency"]
ResolutionAction = Literal["refresh_client_session", "restore_approved_configuration", "restore_known_good_release"]


class IncidentReference(Input):
    incident_id: UUID


class InvestigationTicket(Input):
    id: UUID
    ticket_id: str
    kind: Kind
    title: str
    description: str = Field(max_length=600)
    status: Status
    severity: Severity
    priority: Priority
    department_id: UUID
    version: int


class RelatedIncidents(Input):
    incidents: list[InvestigationTicket] = Field(max_length=3)


class ResolutionEvidence(Input):
    kind: Literal["resolution"] = "resolution"
    id: int
    incident_id: UUID
    ticket_id: str
    title: str
    excerpt: str = Field(min_length=1, max_length=440)
    recorded_at: datetime


class DocumentEvidence(Input):
    kind: Literal["document"] = "document"
    document_id: UUID
    version_id: UUID
    chunk_id: UUID
    title: str
    start_offset: int = Field(ge=0)
    end_offset: int = Field(gt=0)
    source: dict
    excerpt: str = Field(min_length=1, max_length=440)


class IncidentResolutions(Input):
    resolutions: list[ResolutionEvidence] = Field(max_length=4)


class IncidentKnowledge(Input):
    documents: list[DocumentEvidence] = Field(max_length=3)


class EvidenceReference(Input):
    id: int = Field(ge=1, le=7, strict=True)
    source: Annotated[DocumentEvidence | ResolutionEvidence, Field(discriminator="kind")]


class ProposedCause(Input):
    category: Cause
    evidence_id: int = Field(ge=1, le=7, strict=True)
    quote: str = Field(min_length=12, max_length=160)


class ProposedResolution(Input):
    action: ResolutionAction
    evidence_id: int = Field(ge=1, le=7, strict=True)
    quote: str = Field(min_length=12, max_length=160)


class InvestigationPlan(Input):
    hypotheses: list[ProposedCause] = Field(max_length=2)
    recommendations: list[ProposedResolution] = Field(default_factory=list, max_length=2)


class ResolutionRecommendation(ProposedResolution):
    state: Literal["proposed"] = "proposed"
    incident_id: UUID
    incident_version: int
    priority: int = Field(ge=1, le=2)
    risk: Literal["low", "moderate", "high"]
    step: str
    prerequisites: tuple[str, ...]
    verification: tuple[str, ...]
    rollback: str | None
    review_receipt: str | None = None


class InvestigationHypothesis(ProposedCause):
    diagnostic_step: str


class InvestigationReport(Input):
    status: Literal["hypotheses_available", "insufficient_evidence", "analysis_unavailable"]
    incident: InvestigationTicket
    related_incidents: list[InvestigationTicket]
    evidence: list[EvidenceReference]
    hypotheses: list[InvestigationHypothesis]
    recommendations: list[ResolutionRecommendation] = Field(default_factory=list, max_length=2)
