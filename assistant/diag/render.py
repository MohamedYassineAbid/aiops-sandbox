from .state import DiagnosisReport


def _cite(ids):
    return f" [{', '.join(ids)}]" if ids else ""


def to_markdown(incident_id: str, alertname: str, r: DiagnosisReport, evidence=None) -> str:
    out = [f"# {incident_id}: {alertname} (status: {r.status})", "", f"**Summary:** {r.summary}", ""]
    out += ["## Timeline"] + [f"- {c.text}{_cite(c.evidence_ids)}" for c in r.timeline] + [""]
    out += ["## Observations"] + [f"- {c.text}{_cite(c.evidence_ids)}" for c in r.observations] + [""]
    out += ["## Hypotheses"]
    for i, h in enumerate(r.hypotheses, 1):
        out += [f"{i}. **{h.text} ({h.confidence}).**{_cite(h.evidence_ids)}", f"   Verify: {h.how_to_verify}"]
    out += ["", "## Impact", f"{r.impact.text}{_cite(r.impact.evidence_ids)}", ""]
    out += ["## Deployment assessment", f"{r.deployment_assessment}{_cite(r.deployment_evidence_ids)}", ""]
    out += ["## Missing information"] + [f"- {m}" for m in r.missing_information] + [""]
    out += ["## Safe checks"] + [f"- {s}" for s in r.safe_checks] + [""]
    if evidence:
        out += ["## Evidence", "| ID | Source | Query | Summary |", "|---|---|---|---|"]
        for e in evidence:
            q = e.query.replace("|", "\\|")
            out.append(f"| {e.id} | {e.source} | `{q}` | {e.summary.replace('|', '/')} |")
    return "\n".join(out) + "\n"
