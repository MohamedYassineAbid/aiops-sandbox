# The dependency graph

This folder builds and queries a **map of the lab** in Neo4j: which services exist, who calls whom,
what runs on which host, and which business flow each service belongs to.

| File | What it is |
|---|---|
| `discover.py` | builds the graph: reads Prometheus, merges with the catalog, writes to Neo4j |
| `catalog.json` | the facts nobody can observe: owners, criticality, business flows |
| `impact.cypher` | the question asked during an incident: "if this breaks, who is affected?" |

---

## 1. Why a graph?

An alert names **one** thing, for example `service=inventory-db`. To act on it you need answers the
alert does not contain:

- **Who is affected?** Everything that calls inventory-db, directly or through other services.
- **Which business process breaks?** Customers placing orders, a back-office sync, or something else.
- **Where should I look?** The host that inventory-db runs on.

Those are relationship questions, and a graph database answers them with one query. incident-service
runs that query for every incident, and the assistant uses the answer to choose its evidence queries
and write the "Impact" section of its report.

---

## 2. What the graph contains

This is the real content of the lab graph (5 December 2026): 9 nodes and 9 relationships.

```mermaid
graph LR
  checkout[Service: checkout] -->|CALLS http| inventory[Service: inventory]
  inventory -->|CALLS postgres| db[Service: inventory-db]
  db -->|RUNS_ON| linux[Host: linux-inventory-01]
  sync[Service: order-sync] -.->|RUNS_ON stale| win[Host: win-integration-01]
  checkout -->|DEPLOYED_IN| ns[Namespace: kind-aiops-lab/aiops-demo]
  inventory -->|DEPLOYED_IN| ns
  ns -->|MEMBER_OF_CLUSTER| cl[Cluster: kind-aiops-lab]
  checkout -->|SUPPORTS_FLOW entrypoint| flow[BusinessFlow: order-placement]
  sync -->|SUPPORTS_FLOW back-office sync| flow
```

### Node types

| Label | Meaning | Example | Comes from |
|---|---|---|---|
| `Service` | something that serves requests or does work | checkout, inventory, inventory-db, order-sync | Prometheus, or the catalog |
| `Host` | a VM, identified by the `host` label | linux-inventory-01 | Prometheus `up` metric |
| `Namespace` | Kubernetes namespace (id = `cluster/namespace`) | kind-aiops-lab/aiops-demo | Prometheus `app_build_info` |
| `Cluster` | the Kubernetes cluster | kind-aiops-lab | catalog |
| `BusinessFlow` | a process customers or the business care about | order-placement | catalog only |

### Relationship types

| Type | Meaning | Comes from |
|---|---|---|
| `CALLS` | A sent requests to B in the last hour (property `protocol`) | `dependency_requests_total` |
| `RUNS_ON` | a service that is not in Kubernetes lives on this host | the catalog's `runs_on_metric` |
| `DEPLOYED_IN` | a Kubernetes service is in this namespace | `app_build_info` |
| `MEMBER_OF_CLUSTER` | a namespace belongs to the cluster | derived |
| `SUPPORTS_FLOW` | a service plays a role in a business flow (property `role`) | catalog only |

`DEPENDS_ON` is not created by discovery. `impact.cypher` also follows it, so you can add hand-made
dependencies for things that send no metrics.

### Bookkeeping on every node and edge

| Property | Meaning |
|---|---|
| `source` | `discovered` (seen in Prometheus), `catalog` (only declared), or `seed` (hand-made) |
| `first_seen` | the run in which it first appeared; set once, never changed |
| `last_seen`, `run` | timestamp of the last run that saw it |
| `stale` | `true` = seen before but not in the latest run (it may be gone) |
| `observed` | on nodes: was it seen in this run? |

Catalog fields are copied onto the nodes too: `team`, `criticality`, `tech`, `schedule`, `owner`, and so on.

---

## 3. Where every piece comes from

The rule is simple: **if Prometheus can see it, it is discovered. If it cannot be observed, it is
declared in `catalog.json`.** A hand-drawn diagram goes out of date; a graph rebuilt from real
traffic every 10 minutes does not.

### 3.1 Kubernetes services and namespaces

```promql
count by (namespace, service) (app_build_info)
```

Every app exports `app_build_info{version, commit} 1`. Prometheus adds `service` and `namespace` when
it scrapes the pod through the ServiceMonitor. Each result becomes:

- a `Service` node with `runtime=kubernetes` and its namespace;
- a `Namespace` node `kind-aiops-lab/<namespace>`;
- the edges `Service -DEPLOYED_IN-> Namespace -MEMBER_OF_CLUSTER-> Cluster`.

Real result: `checkout` and `inventory` in `aiops-demo`.

### 3.2 Hosts

```promql
count by (host, os, site, environment, role) (up{job=~"linux-hosts|windows-hosts"})
```

The `host`, `os`, `site` and `role` labels are set in Prometheus' static scrape jobs
(`deploy/monitoring/kube-prometheus-values.yaml`). Each host becomes a `Host` node with those properties.

> This counts the `up` series, not its value. A host that Prometheus scrapes but cannot reach
> (`up = 0`) is still a known host. That is why win-integration-01 is "discovered" today even
> though its exporter is down.

### 3.3 Who calls whom: CALLS edges

```promql
sum by (service, dependency) (increase(dependency_requests_total[1h])) > 0
```

`dependency_requests_total{dependency, outcome}` is counted **by the caller** each time it calls
something (`app/checkout/main.py` counts calls to inventory; `app/inventory/main.py` counts SQL
calls to inventory-db). Any (service, dependency) pair with at least one call in the last hour
becomes `service -CALLS-> dependency`. Failed calls count too, so a dependency that is down is still
a dependency.

- The `protocol` property comes from the catalog (`inventory-db` → `postgres`); otherwise it is `http`.
- If the target does not exist yet as a node, it is created. That is how `inventory-db` appears
  even though it is not a Kubernetes service.
- The window is the `CALL_WINDOW` environment variable (default `1h`). A call path that has carried
  no traffic for longer than that becomes stale.

Real result: `checkout → inventory (http)`, `inventory → inventory-db (postgres)`.

### 3.4 What runs on which VM: RUNS_ON edges

Services outside Kubernetes do not export `app_build_info`, so the catalog says how to recognise
them on a host with a `runs_on_metric`:

| Service | runs_on_metric | Exported by |
|---|---|---|
| inventory-db | `node_systemd_unit_state{name=~"postgresql@.*", state="active"}` | node_exporter on the Linux VM (systemd collector) |
| order-sync | `order_sync_last_run_timestamp_seconds` | the OrderSync script via windows_exporter's textfile collector |

For each one, discovery runs `count by (host) (<runs_on_metric>)`, and every host returned gets
`service -RUNS_ON-> host`. Like the host query, this checks that the series **exists**, not that
the service is healthy. A stopped PostgreSQL unit still exists, with value 0. That is right for a map:
the database still lives there.

Real result: `inventory-db → linux-inventory-01`. There is no order-sync edge this run, because
windows_exporter is unreachable and so the OrderSync metric is absent.

### 3.5 The catalog (`catalog.json`)

```json
"cluster":  { "id": "kind-aiops-lab", "provider": "kind", ... },
"services": {
  "checkout":     { "team": "commerce", "criticality": "high", "flows": {"order-placement": "entrypoint"} },
  "inventory":    { "team": "commerce", "criticality": "high" },
  "inventory-db": { "team": "data", "tech": "postgresql", "protocol": "postgres", "runs_on_metric": "..." },
  "order-sync":   { "team": "integrations", "schedule": "*/5 * * * *", "runs_on_metric": "...",
                    "flows": {"order-placement": "back-office sync"} }
},
"hosts":  { "linux-inventory-01": {"owner": "platform"}, "win-integration-01": {"owner": "platform"} },
"flows":  { "order-placement": { "name": "Order placement", "criticality": "high", "customer_facing": true } }
```

It provides the cluster id, every `BusinessFlow` node, every `SUPPORTS_FLOW` edge, the
`runs_on_metric` recipes, and the descriptive properties. Its most important job is to say what
**should** exist. When the catalog and reality disagree, the run reports it (section 5).

---

## 4. One run, step by step (`discover.py`)

The script uses only the Python standard library (`urllib`, `json`), so it runs anywhere with no
`pip install`.

```
main()
 ├─ 1. read catalog.json
 ├─ 2. observe(cat)  ── 4 kinds of PromQL query (3.1 to 3.4) ──► plain Python lists
 ├─ 3. plan(cat, seen) ─ merge with the catalog ─────────────────► parameter lists for Cypher
 ├─ 4. safety check: Prometheus returned nothing?  → exit 2, write nothing
 ├─ 5. run = current UTC time, e.g. "2026-12-05T10:20:00Z"
 ├─ 6. create 5 uniqueness constraints (one transaction each)
 ├─ 7. ONE transaction with 11 Cypher statements (write + drift)
 └─ 8. 6 report queries → print new / stale / drift
```

### Step 2: observe()
Only reads Prometheus (`GET /api/v1/query`) and returns `services`, `deployed`, `hosts`, `runs_on`
and `calls`. Nothing is written yet, which is what makes `--dry-run` possible.

### Step 3: plan()
For every service in **catalog ∪ observed**:

- observed → `source=discovered, observed=true`, catalog properties + observed properties;
- only in the catalog → `source=catalog, observed=false` (declared, not seen).

Hosts are handled the same way. It also builds the namespace, flow, SUPPORTS_FLOW, DEPLOYED_IN,
RUNS_ON and CALLS lists.

### Step 4: the safety check
If Prometheus returns no Kubernetes services and no hosts (it is restarting, or the URL is wrong),
the script prints `refusing to write` and exits with code 2. Writing in that state would mark the
whole graph stale.

### Step 6: constraints
```cypher
CREATE CONSTRAINT service_id IF NOT EXISTS FOR (n:Service) REQUIRE n.id IS UNIQUE
```
This is done for Service, Host, BusinessFlow, Namespace and Cluster. It guarantees one node per id
and makes `MERGE` fast. Schema changes must be in their own transactions, hence one call each.

### Step 7: the write transaction
All 11 statements go in **one** HTTP request to `POST /db/neo4j/tx/commit`. Either everything is
written, or nothing is.

| # | Statement | Effect |
|---|---|---|
| 1 | `MERGE (x:Cluster {id})` | the cluster from the catalog |
| 2 | `UNWIND $namespaces … MERGE Namespace … MERGE -[:MEMBER_OF_CLUSTER]->` | namespaces and their cluster edge |
| 3 | `UNWIND $services … MERGE Service` | every service; `last_seen` only if observed |
| 4 | `UNWIND $hosts … MERGE Host` | every host; same rule |
| 5 | `UNWIND $deployed … MERGE -[:DEPLOYED_IN]->` | service → namespace |
| 6 | `UNWIND $runs_on … MERGE -[:RUNS_ON]->` | service → host |
| 7 | `UNWIND $calls … MERGE a, MERGE b, MERGE -[:CALLS]->` | call edges (creates unknown targets) |
| 8 | `UNWIND $flows … MERGE BusinessFlow` | flows from the catalog |
| 9 | `UNWIND $supports … MERGE -[:SUPPORTS_FLOW]->` | service → flow, with `role` |
| 10 | mark **nodes** stale | discovered/seed nodes whose `run` ≠ this run |
| 11 | mark **edges** stale | discovered/seed edges whose `run` ≠ this run |

**Why `MERGE`?** `MERGE` means "find it, or create it if it does not exist". Running discovery
twice gives the same graph, with no duplicates. That is what lets a CronJob run it every 10 minutes.

**How timestamps work.** Every edge statement ends with:
```cypher
ON CREATE SET r.first_seen = $run
SET r.source = 'discovered', r.last_seen = $run, r.run = $run, r.stale = false
```
`ON CREATE` runs only the first time, so `first_seen` keeps its original date. `SET` runs every
time, so `last_seen` moves forward and `stale` goes back to false.

**How drift is detected (statements 10 and 11).** Everything seen in this run got `run = $run`.
So anything discovered earlier whose `run` is not the current one was **not seen this time**:

```cypher
MATCH ()-[r]->() WHERE r.source IN ['discovered', 'seed'] AND coalesce(r.run, '') <> $run
SET r.stale = true
```

Nothing is ever deleted, for two reasons:
- the history stays (when was it last seen?);
- a short gap does not destroy the map. If the service comes back, the next run sets
  `stale = false` again.

### Step 8: the report
Six read queries print what changed:

| Section | Meaning |
|---|---|
| `new` / `new_edges` | appeared for the first time in this run |
| `stale` / `stale_edges` | known before, not seen now |
| `declared_not_observed` | in the catalog, but Prometheus does not see it |
| `unowned` | seen, but has no `team` in the catalog |

The real output of the latest run:
```
observed: 2 kubernetes services, 2 hosts, 2 call edges, 1 runs-on edges
graph updated (run 2026-12-05T10:20:00Z)
  stale_edges:
    - order-sync -RUNS_ON-> win-integration-01
  declared_not_observed:
    - Service order-sync
```
Read it as: "order-sync used to run on win-integration-01, but its metric has disappeared". This is
a real finding: the Windows exporter is down, so OrderSync is invisible.

---

## 5. Drift: what each case means

| Situation | What the graph shows | What it usually means |
|---|---|---|
| New service starts calling another | `new_edges: a -CALLS-> b` | a new dependency, perhaps from a deployment |
| No traffic on a call for more than 1 h | `stale_edges: a -CALLS-> b` | dependency removed, or traffic stopped |
| Host-run service metric disappears | `stale_edges: svc -RUNS_ON-> host` | the service moved, or the exporter is down |
| In the catalog, never seen | `declared_not_observed` | not deployed yet, or not instrumented |
| Seen, not in the catalog | `unowned` | nobody declared an owner: add it to `catalog.json` |

---

## 6. When it runs

| How | Command | Where it runs |
|---|---|---|
| automatically | CronJob `graph-discovery`, every 10 minutes (`deploy/platform/50-graph-discovery.yaml`) | in the cluster |
| now | `make graph` (= `scripts/discover-graph.sh`) | starts a Job from the CronJob and prints its log |
| from your PC | `scripts/discover-graph.sh --local` (needs `make pf`) | your PC, through port-forwards |
| test, no writes | `scripts/discover-graph.sh --dry-run` (needs `make pf`) | prints what Prometheus shows |
| at install | the `aiops_workloads` Ansible role and `scripts/up.sh` run it once | in the cluster |

**How the CronJob gets the code.** There is no custom image. The pod is plain `python:3.12-slim`,
and `discover.py` and `catalog.json` are mounted from the ConfigMap `graph-discovery`. `make graph`,
`up.sh` and the Ansible role recreate that ConfigMap from this folder. **After editing
`catalog.json` or `discover.py`, run `make graph`, or the CronJob keeps using the old copy.**

CronJob settings worth knowing:
- `concurrencyPolicy: Forbid`: never two runs at once.
- `backoffLimit: 1`: one retry.
- Finished Jobs are deleted after 1 h.
- It runs as a non-root user with a read-only filesystem and no Kubernetes token.

Environment variables (with defaults):

| Variable | Default | CronJob value |
|---|---|---|
| `PROM_URL` | `http://localhost:9090` | `http://monitoring-kube-prometheus-prometheus.monitoring.svc:9090` |
| `NEO4J_URL` | `http://localhost:7474` | `http://neo4j.aiops-platform.svc.cluster.local:7474` |
| `NEO4J_AUTH` | `neo4j/` | from Secret `neo4j-auth` (format `neo4j/<password>`) |
| `NEO4J_DB` | `neo4j` | |
| `CATALOG` | `graph/catalog.json` | `/app/catalog.json` |
| `HOST_JOBS` | `linux-hosts\|windows-hosts` | |
| `CALL_WINDOW` | `1h` | |

---

## 7. How the graph is used: `impact.cypher`

incident-service (`incident-service/app/correlate.py`) runs this query for
`GET /incidents/{id}/context`, with `$origin` = the alert's `service` label, or its `host` label if
there is no service. The session is read-only.

What the query does:

1. **dependencies**: follows `CALLS|DEPENDS_ON` **forwards** 1–4 hops: what the origin needs.
2. **dependency_hosts**: hosts that the origin or its dependencies `RUNS_ON`: where to look.
3. **seeds**: if the origin is a Host, starts from the services running on it (a host alert affects
   what runs there). If it is a Service, starts from the service itself.
4. **affected_services**: follows `CALLS|DEPENDS_ON` **backwards** 0–4 hops from the seeds:
   everything that depends on the origin. Zero hops means the origin is included.
5. **business_flows**: the flows those services support.
6. Skips any edge with `stale = true` at every hop, so a dependency that has gone away is not
   reported.
7. **oldest_fact**: the oldest `last_seen` used, so you can tell how fresh the answer is.

Real result for `$origin = "inventory-db"`:

| Field | Value |
|---|---|
| affected_services | inventory-db, inventory, checkout |
| business_flows | order-placement |
| dependencies | (none: inventory-db calls nothing) |
| dependency_hosts | linux-inventory-01 |
| oldest_fact | 2026-12-05T10:20:00Z |

That becomes evidence **G1** in the assistant's report ("affected services: inventory, checkout;
business flows: order-placement"). The lists also fill the assistant's query templates:
`{upstream}` = affected services, `{downstream}` = origin + dependencies, `{hosts}` = dependency hosts.
That is how a database alert leads the assistant to check checkout's error rate and the Linux host's
systemd units. If Neo4j is down, the context still returns with `found=false`: the graph improves a
diagnosis but never blocks one.

---

## 8. Looking at the graph yourself

Run `make pf`, open **http://localhost:7474** and log in as `neo4j`. Get the password with:
```bash
kubectl -n aiops-platform get secret neo4j-auth -o jsonpath='{.data.NEO4J_AUTH}' | base64 -d; echo
```

Useful queries:
```cypher
// the whole graph as a picture
MATCH (n)-[r]->(m) RETURN n, r, m

// only what is current (hide stale edges)
MATCH (n)-[r]->(m) WHERE NOT coalesce(r.stale, false) RETURN n, r, m

// what is stale, and since when
MATCH (a)-[r]->(b) WHERE r.stale RETURN a.id, type(r), b.id, r.last_seen

// every node with its bookkeeping
MATCH (n) RETURN labels(n)[0] AS kind, n.id, n.source, n.observed, n.stale, n.first_seen, n.last_seen

// who depends on inventory-db (the core of impact.cypher)
MATCH p = (s:Service)-[:CALLS*0..4]->(:Service {id: 'inventory-db'}) RETURN p

// run the real impact query
:param origin => 'inventory-db'
// then paste the content of graph/impact.cypher
```

---

## 9. Extending it

**A new Kubernetes service.** Make it export `app_build_info` and `dependency_requests_total`
(copy the pattern in `app/checkout/main.py`), and add its Service to a ServiceMonitor. It appears
automatically. Add an entry in `catalog.json` for `team` and `criticality`, otherwise it is
listed as `unowned`.

**A new service on a VM** (e.g. Redis on linux-inventory-01). Add it to the catalog with a metric
that only exists where it runs:
```json
"cache": { "team": "data", "criticality": "medium", "tech": "redis", "protocol": "redis",
           "runs_on_metric": "node_systemd_unit_state{name=\"redis-server.service\", state=\"active\"}" }
```
Then extend the node_exporter unit regex, `node_exporter_units` in
`ansible/inventories/lab/group_vars/linux_hosts/main.yml`, to
`'(postgresql.*|redis-server|alloy|node_exporter)\.service'`, and run `make ansible`.

**A new business flow.** Add it under `"flows"` and give the services a `"flows": {"<flow>": "<role>"}`.

**A dependency with no metrics** (e.g. an external API). Add a hand-made edge marked as seed:
```cypher
MATCH (a:Service {id:'checkout'})
MERGE (b:Service {id:'payment-api'}) ON CREATE SET b.source='seed'
MERGE (a)-[r:DEPENDS_ON]->(b) SET r.source='seed'
```
Edges with `source='seed'` are also marked stale by the next run, because no metric confirms them.
Leave `source` unset (or set it to anything other than `seed` or `discovered`) for a permanent manual edge.

After any change: run `scripts/discover-graph.sh --dry-run` to check, then `make graph`.

---

## 10. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `refusing to write: Prometheus returned no services and no hosts` | Prometheus down or wrong `PROM_URL` | check `kubectl -n monitoring get pods`, or `make pf` for `--local` |
| `note: no dependency_requests_total traffic yet` | no requests in the last hour | check that loadgen is running: `kubectl -n aiops-demo get pods` |
| `neo4j: ... Unauthorized` | wrong `NEO4J_AUTH` | it must be `neo4j/<password>`, from Secret `neo4j-auth` |
| A host-run service never appears | its `runs_on_metric` returns nothing | run the metric in http://localhost:9090/graph: does it have a `host` label? |
| Catalog edit has no effect | the CronJob still uses the old ConfigMap | `make graph` |
| An edge is stale but the service is fine | no traffic for more than `CALL_WINDOW`, or the exporter is down | check the metric in Prometheus; increase `CALL_WINDOW` for rare calls |
| Last run logs | | `kubectl -n aiops-platform logs job/$(kubectl -n aiops-platform get jobs -l app=graph-discovery -o name \| tail -1 \| cut -d/ -f2)` |
