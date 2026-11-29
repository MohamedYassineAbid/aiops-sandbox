"""Deterministic correlation: graph impact + deployments in a time window + expected coverage."""
import json
import os
from datetime import timedelta
from pathlib import Path

from . import ts

_driver = None


def _impact_cypher() -> str:
    # In the image the query is copied next to this file; in the repo it lives in graph/.
    for p in (Path(__file__).with_name("impact.cypher"),
              Path(__file__).resolve().parents[2] / "graph" / "impact.cypher"):
        if p.exists():
            return p.read_text()
    raise FileNotFoundError("impact.cypher")


def graph_impact(origin: str) -> dict:
    global _driver
    from neo4j import GraphDatabase  # imported lazily so unit tests don't need Neo4j
    if _driver is None:
        _driver = GraphDatabase.driver(os.environ["NEO4J_URI"],
                                       auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]))
    with _driver.session(default_access_mode="READ") as s:
        rec = s.run(_impact_cypher(), origin=origin).single()
    if rec is None:
        return {"origin": origin, "found": False, "affected_services": [origin], "business_flows": [],
                "paths": [], "dependencies": [], "dependency_hosts": [], "oldest_fact": None}
    d = rec.data()
    for k in ("dependencies", "dependency_hosts"):      # pattern comprehensions repeat ids
        d[k] = list(dict.fromkeys(d.get(k) or []))
    d["found"] = True
    return d


def build_context(inc: dict, conn, impact_fn=None) -> dict:
    impact_fn = impact_fn or graph_impact
    lookback = timedelta(hours=int(os.getenv("DEPLOY_LOOKBACK_HOURS", "2")))
    lookahead = timedelta(minutes=10)
    expected_hosts = json.loads(os.getenv("EXPECTED_HOSTS", '["linux-inventory-01","win-integration-01"]'))

    origin = inc.get("service") or inc.get("host")
    if origin:
        try:
            impact = impact_fn(origin)
        except Exception as exc:  # graph down must not break the incident view
            impact = {"origin": origin, "found": False, "affected_services": [origin],
                      "business_flows": [], "paths": [], "dependencies": [], "dependency_hosts": [],
                      "error": f"graph unavailable: {exc}"}
    else:
        impact = {"origin": None, "found": False, "affected_services": [], "business_flows": [], "paths": [],
                  "dependencies": [], "dependency_hosts": []}

    start = ts.parse(inc["starts_at"])
    lo, hi = ts.fmt(start - lookback), ts.fmt(start + lookahead)
    # Upstream (affected) and downstream (dependencies): a bad deploy of either can cause the alert.
    services = list(dict.fromkeys(s for s in impact.get("affected_services", []) + impact.get("dependencies", []) if s))
    deploys = []
    if services:
        q = f"""SELECT service, commit_sha, status, environment, repository, occurred_at, source
                FROM deployments
                WHERE service IN ({",".join("?" * len(services))}) AND occurred_at BETWEEN ? AND ?
                ORDER BY occurred_at DESC"""
        deploys = [dict(r) for r in conn.execute(q, (*services, lo, hi))]
    for d in deploys:
        d["minutes_before_incident"] = round((start - ts.parse(d["occurred_at"])).total_seconds() / 60, 1)

    return {
        "incident": inc,
        "window": {"deploy_lookback_start": lo, "deploy_lookback_end": hi},
        "impact": impact,
        "deployments": deploys,
        "deployment_note": ("No deployments of affected services in the window." if not deploys
                            else "Deployments in the window are leads, not proof of cause."),
        "expected_hosts": expected_hosts,
    }
