from dataclasses import dataclass
from typing import Literal

from nexusrag.schemas.investigations import (
    Cause, EvidenceReference, InvestigationReport, ProposedResolution, ResolutionAction, ResolutionRecommendation,
)


@dataclass(frozen=True)
class ResolutionTemplate:
    category: Cause
    risk: Literal["low", "moderate", "high"]
    step: str
    prerequisites: tuple[str, ...]
    verification: tuple[str, ...]
    rollback: str | None


CATALOG: dict[ResolutionAction, ResolutionTemplate] = {
    "refresh_client_session": ResolutionTemplate(
        "access", "low", "Refresh the affected user's client session through the approved sign-in flow.",
        ("Confirm the issue is isolated to the affected session and save any unsaved work.",
         "Verify the user can sign in through the approved recovery process."),
        ("Confirm the affected user can sign in and access the originally affected resource.",), None,
    ),
    "restore_approved_configuration": ResolutionTemplate(
        "configuration", "moderate", "Restore the affected service's approved configuration baseline.",
        ("Confirm configuration drift and identify the approved baseline for the affected service.",
         "Record the current configuration and obtain change authorization."),
        ("Compare the resulting configuration to the approved baseline.",
         "Check service health and confirm the reported symptom has cleared."),
        "Restore the captured pre-change configuration under the change plan if service health worsens.",
    ),
    "restore_known_good_release": ResolutionTemplate(
        "service_availability", "high", "Restore the affected service's last known-good release.",
        ("Confirm the incident follows a release and verify compatibility with stored data.",
         "Identify the current and known-good releases and obtain change authorization."),
        ("Check service health and confirm the affected workflow works with the restored release.",),
        "Reinstate the pre-change release using the approved recovery plan if the restoration fails.",
    ),
}


def eligible_resolutions(evidence: list[EvidenceReference], scope: dict[int, str]) -> list[ProposedResolution]:
    eligible = []
    for item in evidence:
        if item.source.kind != "document":
            continue
        visible = scope[item.id]
        lines = visible.split("\n")
        # The last line may be incomplete at either the MCP or prompt excerpt limit.
        if len(visible) < len(item.source.excerpt) or len(item.source.excerpt) == 440:
            lines.pop()
        for action in CATALOG:
            directive = f"Resolution action: {action}"
            if directive in lines:
                eligible.append(ProposedResolution(action=action, evidence_id=item.id, quote=directive))
    return eligible


def recommendations(
    report: InvestigationReport, selections: list[ProposedResolution], eligible: list[ProposedResolution],
) -> list[ResolutionRecommendation]:
    supported_causes = {item.category for item in report.hypotheses}
    accepted = {}
    for selection in selections:
        template = CATALOG[selection.action]
        if selection in eligible and template.category in supported_causes:
            accepted.setdefault(selection.action, selection)
    risk_order = {"low": 0, "moderate": 1, "high": 2}
    ordered = sorted(accepted.values(), key=lambda item: risk_order[CATALOG[item.action].risk])
    result = []
    for priority, selection in enumerate(ordered, start=1):
        template = CATALOG[selection.action]
        result.append(ResolutionRecommendation(
            **selection.model_dump(), incident_id=report.incident.id, incident_version=report.incident.version,
            priority=priority, risk=template.risk, step=template.step, prerequisites=template.prerequisites,
            verification=template.verification, rollback=template.rollback,
        ))
    return result
