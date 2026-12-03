from nexusrag.errors import ApiError
from nexusrag.repositories.incident_queries import find_incident, recent_resolutions, similar_resolved_incidents
from nexusrag.schemas.embeddings import SemanticQuery
from nexusrag.schemas.investigations import (
    DocumentEvidence, IncidentKnowledge, IncidentResolutions, InvestigationTicket, RelatedIncidents, ResolutionEvidence,
)
from nexusrag.security.prompt_policy import has_prompt_injection
from nexusrag.services.retrieval import ranked_search


def require_incident(db, actor, incident_id):
    incident = find_incident(db, actor, incident_id)
    if incident is None:
        raise ApiError(404, "incident_not_found", "Ticket not found.")
    return incident


def snapshot(incident):
    return InvestigationTicket(
        id=incident.id, ticket_id=incident.ticket_id, kind=incident.kind, title=incident.title,
        description=incident.description[:600], status=incident.status, priority=incident.priority,
        severity=incident.severity, department_id=incident.department_id, version=incident.version,
    )


def related(db, actor, anchor):
    return RelatedIncidents(incidents=[snapshot(item) for item in similar_resolved_incidents(db, actor, anchor)])


def resolutions(db, actor, anchor, related_ids):
    items = [
        ResolutionEvidence(id=event.id, incident_id=ticket.id, ticket_id=ticket.ticket_id, title=ticket.title,
                           excerpt=event.resolution[:440], recorded_at=event.created_at)
        for event, ticket in recent_resolutions(db, actor, anchor, related_ids)
    ]
    return IncidentResolutions(resolutions=sorted(items, key=lambda item: item.id, reverse=True))


def knowledge(db, actor, anchor):
    if has_prompt_injection(anchor.title):
        return IncidentKnowledge(documents=[])
    hits = ranked_search(db, actor.id, SemanticQuery(query=anchor.title, top_k=3), reauthorize=lambda: actor)
    documents = []
    for hit in hits:
        if not hit.excerpt:
            continue
        excerpt = hit.excerpt[:440]
        documents.append(DocumentEvidence(
            document_id=hit.document_id, version_id=hit.version_id, chunk_id=hit.chunk_id, title=hit.title,
            start_offset=hit.start_offset, end_offset=hit.start_offset + len(excerpt), source=hit.source,
            excerpt=excerpt,
        ))
    return IncidentKnowledge(documents=documents)


def lookup(db, actor, incident_id):
    return snapshot(require_incident(db, actor, incident_id))


def similar(db, actor, incident_id):
    return related(db, actor, require_incident(db, actor, incident_id))


def resolution_history(db, actor, incident_id):
    anchor = require_incident(db, actor, incident_id)
    candidates = related(db, actor, anchor)
    return resolutions(db, actor, anchor, [item.id for item in candidates.incidents])


def knowledge_search(db, actor, incident_id):
    return knowledge(db, actor, require_incident(db, actor, incident_id))
