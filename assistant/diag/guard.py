"""Post-model safety: citation verification, read-only filter, template fallback."""
import re

from .state import Claim, DiagnosisReport

MUTATING = re.compile(
    r"\b(delete|rm\s+-|drop\s+table|truncate|restart|reboot|shutdown|stop-service|kill|scale|"
    r"rollout\s+undo|roll\s*back|rollback|apply|patch|edit|set\s+image|set\s+env|"
    r"systemctl\s+(stop|restart|disable|start)|format|chmod|chown|remove-item|new-item)\b", re.I)


def filter_safe_checks(checks: list[str]) -> list[str]:
    return [c for c in checks if not MUTATING.search(c)]


def verify_citations(r: DiagnosisReport, ids: set[str]) -> DiagnosisReport:
    dropped = 0

    def keep(items):
        nonlocal dropped
        out = []
        for c in items:
            good = [i for i in c.evidence_ids if i in ids]
            if good:
                out.append(c.model_copy(update={"evidence_ids": good}))
            else:
                dropped += 1
        return out

    r.timeline = keep(r.timeline)
    r.observations = keep(r.observations)
    r.hypotheses = keep(r.hypotheses)
    imp_ids = [i for i in r.impact.evidence_ids if i in ids]
    if not imp_ids:
        r.impact = Claim(text="Impact statement removed: it cited no valid evidence.", evidence_ids=[])
        dropped += 1
    else:
        r.impact.evidence_ids = imp_ids
    real_deploys = {i for i in ids if i.startswith("D")}
    r.deployment_evidence_ids = [i for i in r.deployment_evidence_ids if i in real_deploys]
    if not real_deploys and "no deployment" not in r.deployment_assessment.lower():
        r.deployment_assessment = "No deployment evidence exists for the affected services in the lookback window."
        dropped += 1
    if dropped:
        r.missing_information.append(f"{dropped} statement(s) removed or rewritten because they cited no valid evidence.")
        r.status = "degraded"
    return r


def fallback_report(state, reason: str) -> DiagnosisReport:
    ev = state.get("evidence", [])
    inc = state["context"]["incident"]
    g = next((e for e in ev if e.id == "G1"), None)
    deploys = [e for e in ev if e.kind == "deployment"]
    first = ev[0].id if ev else None
    return DiagnosisReport(
        status="degraded",
        summary=(f"[{reason}] {inc['alertname']} on {inc.get('service') or inc.get('host')} "
                 f"since {inc['starts_at']}. Evidence below is listed without interpretation."),
        timeline=[Claim(text=f"Alert started {inc['starts_at']}", evidence_ids=[first])] if first else [],
        observations=[Claim(text=e.summary, evidence_ids=[e.id]) for e in ev],
        hypotheses=[],
        impact=(Claim(text=g.summary, evidence_ids=["G1"]) if g
                else Claim(text="Impact unknown (no graph evidence).", evidence_ids=[])),
        deployment_assessment=("; ".join(d.summary for d in deploys) if deploys
                               else "No deployment evidence exists for the affected services in the lookback window."),
        deployment_evidence_ids=[d.id for d in deploys],
        missing_information=list(state.get("gaps", [])),
        safe_checks=["Open the Grafana dashboard 'Order placement' for the incident window",
                     "Re-run the evidence queries listed above in Grafana Explore"],
    )
