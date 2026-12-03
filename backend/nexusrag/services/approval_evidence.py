from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from uuid import uuid4

from sqlalchemy import select

from nexusrag.models.documents import Document, DocumentCollection
from nexusrag.models.incidents import Incident, IncidentEvent
from nexusrag.repositories.document_queries import published_chunks
from nexusrag.repositories.incident_queries import department_scope
from nexusrag.schemas.approvals import DocumentSeal, ProposalBinding, ResolutionSeal
from nexusrag.schemas.investigations import DocumentEvidence, ResolutionEvidence
from nexusrag.security.approval_receipts import evidence_digest, issue_receipt
from nexusrag.security.permissions import Permission, grant_permissions
from nexusrag.services.resolution_recommendations import CATALOG


def template_digest(action):
    return sha256(json.dumps(asdict(CATALOG[action]), sort_keys=True).encode()).hexdigest()


def attach_receipts(settings, requester_id, report):
    evidence = {item.id: item.source for item in report.evidence}
    expires = int((datetime.now(UTC) + timedelta(minutes=30)).timestamp())
    for item in report.recommendations:
        template = CATALOG[item.action]
        hypothesis = next(cause for cause in report.hypotheses if cause.category == template.category)
        binding = ProposalBinding(
            id=uuid4(), incident_id=item.incident_id, incident_version=item.incident_version,
            requester_id=requester_id, recommendation=item.action, risk=item.risk, expires=expires,
            template_digest=template_digest(item.action),
            runbook=seal(evidence[item.evidence_id]), supporting_evidence=seal(evidence[hypothesis.evidence_id]),
        )
        item.review_receipt = issue_receipt(settings, binding)


def seal(source):
    digest = evidence_digest(source)
    if isinstance(source, DocumentEvidence):
        return DocumentSeal(document_id=source.document_id, chunk_id=source.chunk_id,
                            start=source.start_offset, end=source.end_offset, digest=digest)
    return ResolutionSeal(incident_id=source.incident_id, event_id=source.id, digest=digest)


def lock_documents(db, binding):
    ids = {item.document_id for item in (binding.runbook, binding.supporting_evidence)
           if isinstance(item, DocumentSeal)}
    collections = select(Document.collection_id).where(Document.id.in_(ids))
    db.execute(select(DocumentCollection.id).where(DocumentCollection.id.in_(collections))
               .order_by(DocumentCollection.id).with_for_update(read=True)).all()
    db.execute(select(Document.id).where(Document.id.in_(ids)).order_by(Document.id)
               .with_for_update(read=True)).all()


def read_evidence(db, actor, binding, department_id):
    permissions = grant_permissions([role.code for role in actor.roles])
    if not {Permission.DOCUMENT_READ, Permission.INCIDENT_READ} <= permissions:
        return []
    seals = (binding.runbook, binding.supporting_evidence)
    chunks = published_chunks(db, actor, {item.chunk_id for item in seals if isinstance(item, DocumentSeal)})
    verified = []
    for proof in seals:
        if isinstance(proof, DocumentSeal):
            row = chunks.get(proof.chunk_id)
            if row is None or row["document_id"] != proof.document_id or not proof.start < proof.end <= len(row["text"]):
                return []
            source = DocumentEvidence(
                document_id=row["document_id"], version_id=row["version_id"], chunk_id=proof.chunk_id,
                title=row["title"], start_offset=proof.start, end_offset=proof.end, source=row["source"],
                excerpt=row["text"][proof.start:proof.end],
            )
        else:
            row = db.execute(select(IncidentEvent, Incident).join(
                Incident, Incident.id == IncidentEvent.incident_id,
            ).where(IncidentEvent.id == proof.event_id, Incident.id == proof.incident_id,
                    Incident.department_id == department_id, department_scope(actor, Incident.department_id),
                    IncidentEvent.resolution.is_not(None))).one_or_none()
            if row is None:
                return []
            event, incident = row
            source = ResolutionEvidence(id=event.id, incident_id=incident.id, ticket_id=incident.ticket_id,
                                        title=incident.title, excerpt=event.resolution[:440], recorded_at=event.created_at)
        if evidence_digest(source) != proof.digest:
            return []
        if source not in verified:
            verified.append(source)
    return verified
