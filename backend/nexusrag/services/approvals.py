from datetime import UTC, datetime
from hmac import compare_digest

from sqlalchemy import and_, case, func, or_, select, true

from nexusrag.errors import ApiError
from nexusrag.models.approvals import ActionProposal, ApprovalDecision
from nexusrag.models.incidents import Incident, IncidentEvent
from nexusrag.repositories.incident_queries import department_scope, find_incident
from nexusrag.schemas.approvals import ProposalDetail, ProposalSummary
from nexusrag.schemas.identity import Page
from nexusrag.security.approval_receipts import decision_seal, read_receipt
from nexusrag.security.permissions import Permission, grant_permissions
from nexusrag.services.approval_evidence import lock_documents, read_evidence, template_digest
from nexusrag.services.audit import record_event
from nexusrag.services.identity import load_user
from nexusrag.services.resolution_recommendations import CATALOG

LIVE_STATES = ("pending", "approved")


def has_permission(actor, permission):
    return actor.is_active and permission in grant_permissions([role.code for role in actor.roles])


def reviewer(actor, department):
    return has_permission(actor, Permission.APPROVAL_DECIDE) and actor.department_id in (None, department)


def audit(db, actor, correlation, action, outcome, target=None):
    record_event(db, correlation, f"approval_{action}", outcome, actor_id=actor.id, target_id=target)


def deny(db, actor, correlation, action, target=None, *, status=403, code="approval_denied"):
    audit(db, actor, correlation, action, "denied", target)
    db.commit()
    raise ApiError(status, code, "This approval operation is unavailable.")


def queue_scope(actor):
    own = ActionProposal.requester_id == actor.id
    visible = own
    if has_permission(actor, Permission.APPROVAL_DECIDE):
        visible = true() if actor.department_id is None else or_(own, Incident.department_id == actor.department_id)
    department = true() if actor.department_id is None else Incident.department_id == actor.department_id
    return and_(visible, department, department_scope(actor, Incident.department_id))


def scoped_query(actor):
    return select(ActionProposal, Incident, ApprovalDecision).join(
        Incident, Incident.id == ActionProposal.incident_id,
    ).outerjoin(ApprovalDecision).where(queue_scope(actor))


def effective_state():
    return case(
        (and_(ActionProposal.state.in_(LIVE_STATES), ActionProposal.expires_at <= func.now()), "expired"),
        else_=ActionProposal.state,
    )


def summary(proposal, incident, decision):
    state = proposal.state
    if state in LIVE_STATES and proposal.expires_at <= datetime.now(UTC):
        state = "expired"
    return ProposalSummary(
        id=proposal.id, incident_id=proposal.incident_id, ticket_id=incident.ticket_id,
        requester_id=proposal.requester_id, recommendation=proposal.recommendation, risk=proposal.risk,
        state=state, expires_at=proposal.expires_at, approver_id=decision.approver_id if decision else None,
        outcome=proposal.outcome,
    )


def queue(db, actor, state, limit, offset):
    query = scoped_query(actor)
    if state is not None:
        query = query.where(effective_state() == state)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(ActionProposal.created_at.desc(), ActionProposal.id).limit(limit).offset(offset))
    return Page[ProposalSummary](items=[summary(*row) for row in rows], total=total, limit=limit, offset=offset)


def checked_binding(settings, proposal):
    binding = read_receipt(settings, proposal.receipt)
    if (
        (binding.id, binding.incident_id, binding.incident_version, binding.requester_id,
         binding.recommendation, binding.risk, binding.expires)
        != (proposal.id, proposal.incident_id, proposal.incident_version, proposal.requester_id,
            proposal.recommendation, proposal.risk, proposal.expires_at.timestamp())
    ):
        raise ApiError(409, "approval_payload_changed", "The stored proposal does not match its receipt.")
    return binding


def current_evidence(db, actor, binding, incident):
    if not current_template_and_ticket(binding, incident):
        return []
    return read_evidence(db, actor, binding, incident.department_id)


def detail(db, actor, settings, proposal, incident, decision):
    base = summary(proposal, incident, decision)
    binding = checked_binding(settings, proposal)
    template = CATALOG[binding.recommendation]
    evidence = read_evidence(db, actor, binding, incident.department_id)
    current = bool(evidence) and current_template_and_ticket(binding, incident)
    actions = []
    if reviewer(actor, incident.department_id) and actor.id != proposal.requester_id:
        if base.state == "pending":
            actions = ["approve", "reject"] if current else ["reject"]
        elif base.state == "approved" and current and decision and decision.approver_id == actor.id:
            actions = ["execute"]
    return ProposalDetail(
        **base.model_dump(), operation=binding.operation, incident_version=binding.incident_version,
        step=template.step, prerequisites=template.prerequisites, verification=template.verification,
        rollback=template.rollback, evidence=evidence, evidence_current=current, available_actions=actions,
    )


def current_template_and_ticket(binding, incident):
    return (
        incident.version == binding.incident_version and incident.status != "closed"
        and CATALOG[binding.recommendation].risk == binding.risk
        and template_digest(binding.recommendation) == binding.template_digest
    )


def load_proposal(db, actor, proposal_id, correlation, action, *, lock=False):
    query = scoped_query(actor).where(ActionProposal.id == proposal_id)
    row = db.execute(query.with_for_update(of=ActionProposal) if lock else query).one_or_none()
    if row is None:
        deny(db, actor, correlation, action, proposal_id, status=404, code="approval_not_found")
    return row


def get(db, actor, settings, proposal_id, correlation):
    return detail(db, actor, settings, *load_proposal(db, actor, proposal_id, correlation, "read"))


def submit(db, actor, settings, receipt, correlation):
    try:
        binding = read_receipt(settings, receipt)
    except ApiError:
        deny(db, actor, correlation, "submit", status=422, code="approval_receipt_invalid")
    incident = find_incident(db, actor, binding.incident_id, lock=True)
    if binding.requester_id != actor.id or incident is None or actor.department_id not in (None, incident.department_id):
        deny(db, actor, correlation, "submit")
    replay = db.get(ActionProposal, binding.id)
    if replay is not None:
        if replay.receipt != receipt:
            deny(db, actor, correlation, "submit", status=409, code="approval_payload_changed")
        audit(db, actor, correlation, "submit_replay", "success", replay.id)
        db.commit()
        return summary(replay, incident, db.get(ApprovalDecision, replay.id))
    existing = db.scalar(select(ActionProposal).where(
        ActionProposal.incident_id == incident.id, ActionProposal.incident_version == binding.incident_version,
        ActionProposal.requester_id == actor.id, ActionProposal.recommendation == binding.recommendation,
        ActionProposal.state.in_(LIVE_STATES),
    ).with_for_update())
    if existing is not None:
        if existing.expires_at > datetime.now(UTC):
            deny(db, actor, correlation, "submit", existing.id, status=409, code="approval_pending_review")
        existing.state = "expired"
        audit(db, actor, correlation, "expired", "success", existing.id)
        db.flush()
    lock_documents(db, binding)
    if binding.expires <= datetime.now(UTC).timestamp() or not current_evidence(db, actor, binding, incident):
        deny(db, actor, correlation, "submit", status=409, code="approval_stale")
    item = ActionProposal(
        id=binding.id, incident_id=incident.id, requester_id=actor.id, receipt=receipt,
        incident_version=binding.incident_version, recommendation=binding.recommendation,
        risk=binding.risk, expires_at=datetime.fromtimestamp(binding.expires, UTC),
    )
    db.add(item)
    audit(db, actor, correlation, "submitted", "success", item.id)
    db.commit()
    return summary(item, incident, None)


def valid_for_participants(db, actor, binding, incident):
    requester = load_user(db, binding.requester_id)
    return (
        requester is not None and has_permission(requester, Permission.APPROVAL_REQUEST)
        and requester.department_id in (None, incident.department_id)
        and find_incident(db, requester, incident.id) is not None
        and bool(current_evidence(db, actor, binding, incident))
        and bool(current_evidence(db, requester, binding, incident))
    )


def finish(db, actor, proposal, incident, decision, correlation, state, outcome="success", code=None):
    proposal.state, proposal.outcome = state, code
    audit(db, actor, correlation, state, outcome, proposal.id)
    db.commit()
    return summary(proposal, incident, decision)


def advance(db, actor, settings, proposal_id, action, correlation, reauthenticate):
    proposal, incident, decision = load_proposal(db, actor, proposal_id, correlation, action, lock=True)
    if not reviewer(actor, incident.department_id) or actor.id == proposal.requester_id:
        deny(db, actor, correlation, action, proposal.id)
    try:
        binding = checked_binding(settings, proposal)
    except ApiError:
        deny(db, actor, correlation, action, proposal.id, status=409, code="approval_payload_changed")
    if proposal.state in LIVE_STATES and binding.expires <= datetime.now(UTC).timestamp():
        return finish(db, actor, proposal, incident, decision, correlation, "expired")

    if action in ("approve", "reject"):
        if proposal.state != "pending" or decision is not None:
            deny(db, actor, correlation, action, proposal.id, status=409, code="approval_transition_invalid")
        if action == "approve":
            incident = find_incident(db, actor, incident.id, lock=True)
            lock_documents(db, binding)
            if not valid_for_participants(db, actor, binding, incident):
                deny(db, actor, correlation, action, proposal.id, status=409, code="approval_stale")
        if binding.expires <= datetime.now(UTC).timestamp():
            return finish(db, actor, proposal, incident, decision, correlation, "expired")
        value = "approved" if action == "approve" else "rejected"
        decision = ApprovalDecision(
            proposal_id=proposal.id, approver_id=actor.id, decision=value, request_id=correlation,
            seal=decision_seal(settings, proposal.receipt, actor.id, value),
        )
        db.add(decision)
        return finish(db, actor, proposal, incident, decision, correlation, value)

    if (
        decision is None or decision.approver_id != actor.id or decision.decision != "approved"
        or not compare_digest(decision.seal, decision_seal(settings, proposal.receipt, actor.id, "approved"))
    ):
        deny(db, actor, correlation, action, proposal.id)
    if proposal.state in ("executed", "failed"):
        audit(db, actor, correlation, "execute_replay", "success", proposal.id)
        db.commit()
        return summary(proposal, incident, decision)
    if proposal.state != "approved":
        deny(db, actor, correlation, action, proposal.id, status=409, code="approval_transition_invalid")
    incident = find_incident(db, actor, incident.id, lock=True)
    lock_documents(db, binding)
    if not valid_for_participants(db, actor, binding, incident):
        return finish(db, actor, proposal, incident, decision, correlation, "failed", "failure", "stale_scope_or_evidence")
    try:
        actor = reauthenticate()
    except ApiError:
        deny(db, actor, correlation, action, proposal.id, status=401, code="authentication_required")
    if not reviewer(actor, incident.department_id) or not has_permission(actor, Permission.INCIDENT_WRITE):
        deny(db, actor, correlation, action, proposal.id)
    if binding.expires <= datetime.now(UTC).timestamp():
        return finish(db, actor, proposal, incident, decision, correlation, "expired")
    # The sole operation records the review. The recommendation itself is always manual.
    db.add(IncidentEvent(incident_id=incident.id, actor_id=actor.id, request_id=correlation, action="plan_recorded",
                         changes={"proposal_id": [None, str(proposal.id)],
                                  "recommendation": [None, binding.recommendation]}))
    incident.version += 1
    incident.updated_at = func.clock_timestamp()
    return finish(db, actor, proposal, incident, decision, correlation, "executed", code="plan_recorded")
