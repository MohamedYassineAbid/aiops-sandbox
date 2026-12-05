import os
from datetime import datetime, timedelta, timezone

from langgraph.graph import END, START, StateGraph

from . import tools
from .guard import fallback_report, filter_safe_checks, verify_citations
from .plans import build_plan
from .prompts import SYSTEM_PROMPT, render_packet
from .state import DiagnosisReport, DiagState, Evidence

MODEL = os.getenv("DIAG_MODEL", "groq:openai/gpt-oss-120b")  # "<provider>:<model>", any LangChain chat model id


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def _fmt(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_llm():
    """Separate function so tests can replace the model."""
    from langchain.chat_models import init_chat_model
    return init_chat_model(MODEL, max_tokens=int(os.getenv("DIAG_MAX_TOKENS", "3500")), timeout=60, max_retries=1)


def validate_alert(state: DiagState) -> DiagState:
    try:
        ctx = tools.get_context(state["incident_id"])
    except Exception as exc:
        return {"errors": [f"incident lookup failed: {exc}"]}
    return {"context": ctx, "errors": []}


def gather_evidence(state: DiagState) -> DiagState:
    ctx = state["context"]
    inc = ctx["incident"]
    start = _fmt(_parse(inc["starts_at"]) - timedelta(minutes=30))
    end = inc.get("ends_at") or _fmt(datetime.now(timezone.utc))
    ev, m, l = [], 0, 0
    signal, plan, gaps = build_plan(inc, ctx.get("impact", {}))
    for kind, q in plan:
        try:
            if kind == "metric":
                m += 1
                e = tools.prom_range(f"M{m}", q, start, end)
            else:
                l += 1
                e = tools.loki_lines(f"L{l}", q, start, end)
            ev.append(e)
            if e.empty:
                gaps.append(f"{e.id}: {e.summary} ({q})")
        except Exception as exc:
            gaps.append(f"query failed ({kind}): {q}: {type(exc).__name__}")
    for i, d in enumerate(ctx.get("deployments", []), 1):
        ev.append(Evidence(id=f"D{i}", kind="deployment", source="incident-service",
                           query=f"/incidents/{inc['id']}/context", window=(start, end),
                           summary=(f"{d['service']} {d['commit_sha'][:7]} {d['status']} "
                                    f"{d['minutes_before_incident']} min before incident start"),
                           data=d))
    if not ctx.get("deployments"):
        gaps.append("No deployment events for affected services in the lookback window.")
    try:
        ev.append(tools.coverage("C1", ctx.get("expected_hosts", []), end))
    except Exception as exc:
        gaps.append(f"coverage check failed: {type(exc).__name__}")
    return {"evidence": ev, "gaps": gaps, "signal": signal}


def assess_impact(state: DiagState) -> DiagState:
    imp = state["context"].get("impact", {})
    if imp.get("found"):
        summary = (f"affected services: {', '.join(imp['affected_services'])}; "
                   f"business flows: {', '.join(imp['business_flows']) or 'none mapped'}")
    else:
        summary = f"origin '{imp.get('origin')}' not found in dependency map"
    g = Evidence(id="G1", kind="graph", source="neo4j", query="graph/impact.cypher",
                 window=("", ""), summary=summary, data=imp)
    gaps = list(state.get("gaps", []))
    if not imp.get("found"):
        gaps.append("Impact unknown: alert origin is not in the dependency graph.")
    return {"evidence": state["evidence"] + [g], "gaps": gaps}


def check_sufficiency(state: DiagState) -> str:
    useful = [e for e in state["evidence"] if not e.empty and e.kind in ("metric", "log")]
    return "draft" if len(useful) >= 2 else "fallback"


def draft_report(state: DiagState) -> DiagState:
    try:
        structured = make_llm().with_structured_output(DiagnosisReport)
        report = structured.invoke([
            ("system", SYSTEM_PROMPT),
            ("user", render_packet(state["context"]["incident"], state["evidence"], state["gaps"])),
        ])
        return {"report": report}
    except Exception as exc:  # provider down, timeout, schema failure
        return {"report": fallback_report(state, reason=f"model unavailable: {type(exc).__name__}"
                                                    f"{' ' + str(exc.status_code) if getattr(exc, 'status_code', None) else ''}")}


def fallback(state: DiagState) -> DiagState:
    return {"report": fallback_report(state, reason="insufficient evidence for an automated narrative")}


def finalize(state: DiagState) -> DiagState:
    ids = {e.id for e in state["evidence"]}
    report = verify_citations(state["report"], ids)
    report.safe_checks = filter_safe_checks(report.safe_checks)
    return {"report": report}


def build_graph():
    g = StateGraph(DiagState)
    g.add_node("validate_alert", validate_alert)
    g.add_node("gather_evidence", gather_evidence)
    g.add_node("assess_impact", assess_impact)
    g.add_node("draft_report", draft_report)
    g.add_node("fallback", fallback)
    g.add_node("finalize", finalize)
    g.add_edge(START, "validate_alert")
    g.add_conditional_edges("validate_alert", lambda s: "stop" if s.get("errors") else "go",
                            {"stop": END, "go": "gather_evidence"})
    g.add_edge("gather_evidence", "assess_impact")
    g.add_conditional_edges("assess_impact", check_sufficiency,
                            {"draft": "draft_report", "fallback": "fallback"})
    g.add_edge("draft_report", "finalize")
    g.add_edge("fallback", "finalize")
    g.add_edge("finalize", END)
    return g.compile()
