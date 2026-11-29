"""Narrow read-only evidence tools. Summaries are computed here, not by the model."""
import os
from urllib.parse import quote

import httpx

from .state import Evidence

PROM = os.getenv("PROM_URL", "http://monitoring-kube-prometheus-prometheus.monitoring.svc:9090")
LOKI = os.getenv("LOKI_URL", "http://loki-gateway.monitoring.svc")
INC = os.getenv("INCIDENT_URL", "http://incident-service.aiops-platform.svc:8081")
GRAFANA = os.getenv("GRAFANA_URL", "http://localhost:3000")
_http = httpx.Client(timeout=10)


def _explore_link(ds_uid: str, expr: str, start: str, end: str) -> str:
    return (f"{GRAFANA}/explore?left=" +
            quote(f'{{"datasource":"{ds_uid}","queries":[{{"refId":"A","expr":{expr!r}}}],'
                  f'"range":{{"from":"{start}","to":"{end}"}}}}'.replace("'", '"')))


def get_context(incident_id: str) -> dict:
    r = _http.get(f"{INC}/incidents/{incident_id}/context")
    r.raise_for_status()
    return r.json()


def prom_range(eid: str, query: str, start: str, end: str, step: str = "30s") -> Evidence:
    r = _http.get(f"{PROM}/api/v1/query_range",
                  params={"query": query, "start": start, "end": end, "step": step})
    r.raise_for_status()
    series = r.json()["data"]["result"]
    out, lines = [], []
    for s in series[:5]:
        vals = [float(v) for _, v in s["values"] if v not in ("NaN", "+Inf", "-Inf")]
        pts = s["values"][:: max(1, len(s["values"]) // 20)]
        out.append({"labels": s["metric"], "points": pts})
        if vals:
            lines.append(f'{s["metric"]}: min={min(vals):.3g} max={max(vals):.3g} last={vals[-1]:.3g}')
    summary = "; ".join(lines) if lines else "NO DATA returned for this query in the window"
    return Evidence(id=eid, kind="metric", source="prometheus", query=query, window=(start, end),
                    summary=summary, data=out, link=_explore_link("prometheus", query, start, end))


def loki_lines(eid: str, logql: str, start: str, end: str, limit: int = 30) -> Evidence:
    r = _http.get(f"{LOKI}/loki/api/v1/query_range",
                  params={"query": logql, "start": start, "end": end, "limit": limit, "direction": "backward"})
    r.raise_for_status()
    lines = []
    for stream in r.json()["data"]["result"]:
        for t, line in stream["values"]:
            lines.append({"ts": t,
                          "labels": {k: stream["stream"].get(k) for k in ("service", "host", "level")},
                          "line": line[:300]})          # truncate untrusted text
    lines = sorted(lines, key=lambda x: x["ts"])[-limit:]
    summary = (f"{len(lines)} lines; first={lines[0]['ts']} last={lines[-1]['ts']}"
               if lines else "NO log lines matched in the window")
    return Evidence(id=eid, kind="log", source="loki", query=logql, window=(start, end),
                    summary=summary, data=lines, link=_explore_link("loki", logql, start, end))


def coverage(eid: str, expected_hosts: list[str], at: str) -> Evidence:
    q = 'up{job=~"linux-hosts|windows-hosts|alloy-hosts"}'
    r = _http.get(f"{PROM}/api/v1/query", params={"query": q, "time": at})
    r.raise_for_status()
    up: dict[str, dict] = {}
    for s in r.json()["data"]["result"]:
        up.setdefault(s["metric"].get("host"), {})[s["metric"]["job"]] = s["value"][1]
    missing = [h for h in expected_hosts if h not in up or "0" in up[h].values()]
    return Evidence(id=eid, kind="coverage", source="prometheus", query=q, window=(at, at),
                    summary=("all expected hosts reporting" if not missing
                             else f"NOT REPORTING (state unknown): {', '.join(missing)}"),
                    data={"targets": up, "missing": missing})
