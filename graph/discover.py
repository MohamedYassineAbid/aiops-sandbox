#!/usr/bin/env python3
"""Builds the dependency graph from what Prometheus observes, plus graph/catalog.json.

Standard library only, so it runs on your PC (with port-forwards) or as the graph-discovery
CronJob (deploy/platform/50-graph-discovery.yaml).

Observed (source='discovered'):
  Kubernetes services   count by (namespace, service) (app_build_info)
  hosts                 up{job=~"$HOST_JOBS"}
  CALLS edges           dependency_requests_total over $CALL_WINDOW (real traffic between services)
  RUNS_ON edges         each catalog service's `runs_on_metric`, grouped by host
Declared (source='catalog'): team, criticality, tech, business flows, SUPPORTS_FLOW edges.

Drift: anything observed before but not in this run gets stale=true (kept for history, ignored by
graph/impact.cypher). New, stale, declared-but-unseen and unowned items are printed every run.

Usage:  python3 graph/discover.py [--dry-run]
Env:    PROM_URL (http://localhost:9090)  NEO4J_URL (http://localhost:7474)  NEO4J_DB (neo4j)
        NEO4J_AUTH ("neo4j/<password>", the format of the neo4j-auth secret)
        CATALOG (graph/catalog.json)  HOST_JOBS (linux-hosts|windows-hosts)  CALL_WINDOW (1h)
"""
import base64
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

PROM = os.getenv("PROM_URL", "http://localhost:9090").rstrip("/")
NEO4J = os.getenv("NEO4J_URL", "http://localhost:7474").rstrip("/")
NEO4J_DB = os.getenv("NEO4J_DB", "neo4j")
CATALOG = Path(os.getenv("CATALOG", Path(__file__).with_name("catalog.json")))
HOST_JOBS = os.getenv("HOST_JOBS", "linux-hosts|windows-hosts")
CALL_WINDOW = os.getenv("CALL_WINDOW", "1h")
SCALAR = (str, int, float, bool)


def prom(query: str) -> list[dict]:
    url = f"{PROM}/api/v1/query?" + urllib.parse.urlencode({"query": query})
    with urllib.request.urlopen(url, timeout=15) as r:
        body = json.load(r)
    if body.get("status") != "success":
        raise RuntimeError(f"prometheus: {body}")
    return [s["metric"] for s in body["data"]["result"]]


def observe(cat: dict) -> dict:
    """Everything Prometheus can tell us, as plain lists. No graph writes here."""
    svc = {}
    deployed = []
    for m in prom("count by (namespace, service) (app_build_info)"):
        if m.get("service") and m.get("namespace"):
            svc[m["service"]] = {"runtime": "kubernetes", "namespace": m["namespace"]}
            deployed.append({"service": m["service"], "ns": m["namespace"]})
    hosts = {}
    for m in prom(f'count by (host, os, site, environment, role) (up{{job=~"{HOST_JOBS}"}})'):
        if m.get("host"):
            hosts[m["host"]] = {k: m[k] for k in ("os", "site", "environment", "role") if m.get(k)}
    runs_on = []
    for name, c in cat["services"].items():
        if c.get("runs_on_metric"):
            for m in prom(f"count by (host) ({c['runs_on_metric']})"):
                if m.get("host"):
                    svc.setdefault(name, {"runtime": "host"})
                    runs_on.append({"service": name, "host": m["host"]})
    calls = []
    q = f"sum by (service, dependency) (increase(dependency_requests_total[{CALL_WINDOW}])) > 0"
    for m in prom(q):
        if m.get("service") and m.get("dependency"):
            proto = cat["services"].get(m["dependency"], {}).get("protocol", "http")
            calls.append({"from": m["service"], "to": m["dependency"], "protocol": proto})
    return {"services": svc, "deployed": deployed, "hosts": hosts, "runs_on": runs_on, "calls": calls}


def plan(cat: dict, seen: dict) -> dict:
    """Merge observations with the catalog into the parameter lists the Cypher below expects."""
    def props(d: dict) -> dict:
        return {k: v for k, v in d.items() if isinstance(v, SCALAR) and k not in ("runs_on_metric",)}

    services = []
    for sid in sorted(set(cat["services"]) | set(seen["services"])):
        observed = sid in seen["services"]
        services.append({"id": sid, "observed": observed,
                         "source": "discovered" if observed else "catalog",
                         "props": {**props(cat["services"].get(sid, {})), **seen["services"].get(sid, {})}})
    hosts = []
    for hid in sorted(set(cat.get("hosts", {})) | set(seen["hosts"])):
        observed = hid in seen["hosts"]
        hosts.append({"id": hid, "observed": observed,
                      "source": "discovered" if observed else "catalog",
                      "props": {**props(cat.get("hosts", {}).get(hid, {})), **seen["hosts"].get(hid, {})}})
    cluster = cat["cluster"]["id"]
    namespaces = sorted({d["ns"] for d in seen["deployed"]})
    flows = [{"id": fid, "props": props(f)} for fid, f in cat.get("flows", {}).items()]
    supports = [{"service": sid, "flow": fid, "role": role}
                for sid, c in cat["services"].items() for fid, role in c.get("flows", {}).items()]
    return {
        "cluster": cluster, "cluster_props": props(cat["cluster"]),
        "namespaces": [{"id": f"{cluster}/{n}", "name": n} for n in namespaces],
        "services": services, "hosts": hosts, "flows": flows, "supports": supports,
        "deployed": [{"service": d["service"], "ns": f"{cluster}/{d['ns']}"} for d in seen["deployed"]],
        "runs_on": seen["runs_on"], "calls": seen["calls"],
    }


CONSTRAINTS = [
    "CREATE CONSTRAINT service_id IF NOT EXISTS FOR (n:Service) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT host_id IF NOT EXISTS FOR (n:Host) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT flow_id IF NOT EXISTS FOR (n:BusinessFlow) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT ns_id IF NOT EXISTS FOR (n:Namespace) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT cluster_id IF NOT EXISTS FOR (n:Cluster) REQUIRE n.id IS UNIQUE",
]

# Every observed node/edge gets run=$run and last_seen=$run; first_seen is set once.
SEEN = "x.last_seen = $run, x.run = $run, x.stale = false, x.observed = true"
EDGE = ("ON CREATE SET r.first_seen = $run "
        "SET r.source = 'discovered', r.last_seen = $run, r.run = $run, r.stale = false")

WRITES = [
    """MERGE (x:Cluster {id: $cluster}) SET x += $cluster_props, x.source = 'catalog'""",
    f"""UNWIND $namespaces AS n
        MERGE (x:Namespace {{id: n.id}}) ON CREATE SET x.first_seen = $run
        SET x.name = n.name, x.source = 'discovered', {SEEN}
        WITH x MATCH (c:Cluster {{id: $cluster}})
        MERGE (x)-[r:MEMBER_OF_CLUSTER]->(c) {EDGE}""",
    """UNWIND $services AS s
        MERGE (x:Service {id: s.id}) ON CREATE SET x.first_seen = $run
        SET x += s.props, x.source = s.source, x.stale = false, x.observed = s.observed
        FOREACH (_ IN CASE WHEN s.observed THEN [1] ELSE [] END | SET x.last_seen = $run, x.run = $run)""",
    """UNWIND $hosts AS h
        MERGE (x:Host {id: h.id}) ON CREATE SET x.first_seen = $run
        SET x += h.props, x.source = h.source, x.stale = false, x.observed = h.observed
        FOREACH (_ IN CASE WHEN h.observed THEN [1] ELSE [] END | SET x.last_seen = $run, x.run = $run)""",
    f"""UNWIND $deployed AS d
        MATCH (s:Service {{id: d.service}}), (n:Namespace {{id: d.ns}})
        MERGE (s)-[r:DEPLOYED_IN]->(n) {EDGE}""",
    f"""UNWIND $runs_on AS o
        MATCH (s:Service {{id: o.service}}), (h:Host {{id: o.host}})
        MERGE (s)-[r:RUNS_ON]->(h) {EDGE}""",
    f"""UNWIND $calls AS c
        MERGE (a:Service {{id: c.from}})
          ON CREATE SET a.first_seen = $run, a.source = 'discovered', a.last_seen = $run, a.run = $run,
                        a.stale = false, a.observed = true
        MERGE (b:Service {{id: c.to}})
          ON CREATE SET b.first_seen = $run, b.source = 'discovered', b.last_seen = $run, b.run = $run,
                        b.stale = false, b.observed = true
        MERGE (a)-[r:CALLS]->(b) {EDGE}, r.protocol = c.protocol""",
    """UNWIND $flows AS f
        MERGE (x:BusinessFlow {id: f.id}) SET x += f.props, x.source = 'catalog'""",
    """UNWIND $supports AS s
        MATCH (a:Service {id: s.service}), (f:BusinessFlow {id: s.flow})
        MERGE (a)-[r:SUPPORTS_FLOW]->(f) SET r.role = s.role, r.source = 'catalog'""",
    # Drift: seen before (or hand-seeded), not seen now -> stale. Never deleted.
    """MATCH (x) WHERE (x:Service OR x:Host OR x:Namespace)
          AND x.source IN ['discovered', 'seed'] AND coalesce(x.run, '') <> $run
        SET x.stale = true, x.observed = false""",
    """MATCH ()-[r]->() WHERE r.source IN ['discovered', 'seed'] AND coalesce(r.run, '') <> $run
        SET r.stale = true""",
]

REPORT = {
    "new": "MATCH (x) WHERE x.first_seen = $run RETURN labels(x)[0] + ' ' + x.id",
    "new_edges": "MATCH (a)-[r]->(b) WHERE r.first_seen = $run RETURN a.id + ' -' + type(r) + '-> ' + b.id",
    "stale": "MATCH (x) WHERE x.stale RETURN labels(x)[0] + ' ' + x.id + ' (last seen ' + coalesce(x.last_seen, 'never') + ')'",
    "stale_edges": "MATCH (a)-[r]->(b) WHERE r.stale RETURN a.id + ' -' + type(r) + '-> ' + b.id",
    "declared_not_observed": ("MATCH (x) WHERE (x:Service OR x:Host) AND x.source = 'catalog' "
                              "AND NOT coalesce(x.observed, false) RETURN labels(x)[0] + ' ' + x.id"),
    "unowned": "MATCH (x:Service) WHERE x.observed AND x.team IS NULL RETURN x.id",
}


def neo4j(statements: list[tuple[str, dict]]) -> list[list]:
    """One HTTP transaction; returns the first column of every row, per statement."""
    user, _, pw = os.getenv("NEO4J_AUTH", "neo4j/").partition("/")
    req = urllib.request.Request(
        f"{NEO4J}/db/{NEO4J_DB}/tx/commit",
        data=json.dumps({"statements": [{"statement": s, "parameters": p} for s, p in statements]}).encode(),
        headers={"Content-Type": "application/json", "Accept": "application/json",
                 "Authorization": "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if body.get("errors"):
        raise RuntimeError(f"neo4j: {body['errors']}")
    return [[row["row"][0] for row in res["data"]] for res in body["results"]]


def main() -> int:
    cat = json.loads(CATALOG.read_text())
    seen = observe(cat)
    k8s = [s for s, v in seen["services"].items() if v.get("runtime") == "kubernetes"]
    print(f"observed: {len(k8s)} kubernetes services, {len(seen['hosts'])} hosts, "
          f"{len(seen['calls'])} call edges, {len(seen['runs_on'])} runs-on edges")
    params = plan(cat, seen)
    if "--dry-run" in sys.argv:
        print(json.dumps(params, indent=2))
        return 0
    if not k8s and not seen["hosts"]:
        # Prometheus empty or unreachable data: writing now would mark the whole graph stale.
        print("refusing to write: Prometheus returned no services and no hosts", file=sys.stderr)
        return 2
    run = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for c in CONSTRAINTS:                  # schema changes need their own transactions
        neo4j([(c, {})])
    neo4j([(w, {**params, "run": run}) for w in WRITES])
    results = neo4j([(q, {"run": run}) for q in REPORT.values()])
    print(f"graph updated (run {run})")
    for name, rows in zip(REPORT, results):
        if rows:
            print(f"  {name}:")
            for row in rows:
                print(f"    - {row}")
    if not seen["calls"]:
        print("  note: no dependency_requests_total traffic yet; CALLS edges appear once services talk.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
