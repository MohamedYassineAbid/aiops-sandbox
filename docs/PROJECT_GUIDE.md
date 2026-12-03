# The complete project guide

This is the one document to read if you want to **understand the whole project**: what it is for,
how it is built, why every technology was chosen over its alternatives, the steps to build it, what
each step must produce, and the questions a jury, a client or an interviewer will ask, with answers.

How it relates to the other docs:

| Doc | Role |
|---|---|
| **This guide** | The "why" and the big picture, step by step, with questions to prepare |
| [`LEARNING_PATH.md`](LEARNING_PATH.md) | The hands-on "how": every file to type, every exercise |
| [`LEARNING_RESOURCES.md`](LEARNING_RESOURCES.md) | More courses, videos and books per topic |
| [`decisions.md`](decisions.md) | The short list of architecture decisions (D1–D9) |
| [`alerts.md`](alerts.md), [`runbook.md`](runbook.md) | Every alert, what it means, what to check |
| [`../ansible/README.md`](../ansible/README.md) | Deploying everything with Ansible |

Contents

1. [The project in one page](#1-the-project-in-one-page)
2. [Concepts you must know](#2-concepts-you-must-know)
3. [Architecture](#3-architecture)
4. [The tech stack: why each tool, and comparisons](#4-the-tech-stack-why-each-tool-and-comparisons)
5. [Building it, step by step](#5-building-it-step-by-step) (17 steps: objective, steps, output, links, questions)
6. [One incident, end to end](#6-one-incident-end-to-end)
7. [Measuring the platform: the fault catalog](#7-measuring-the-platform-the-fault-catalog)
8. [Security and AI trust](#8-security-and-ai-trust)
9. [Limitations, known gaps and roadmap](#9-limitations-known-gaps-and-roadmap)
10. [General questions to prepare](#10-general-questions-to-prepare)
11. [Command cheat sheet](#11-command-cheat-sheet)
12. [Delete everything and start from scratch](#12-delete-everything-and-start-from-scratch)

---

## 1. The project in one page

### The problem

A typical company estate is **mixed**: some applications on Kubernetes, a database on a Linux
server, a batch job on a Windows server. Each layer usually has its own monitoring, so when
something breaks:

- many alerts fire at once from different tools (**alert storm**),
- nobody sees that the checkout errors in Kubernetes are caused by the database on the Linux VM,
- the on-call engineer spends most of the incident **finding the cause**, not fixing it,
- the "dependency map" is a diagram drawn months ago and no longer true.

### The objective

Build a **small but complete AIOps platform** that:

1. **Observes** all three layers (Kubernetes, Linux, Windows) with the same labels.
2. **Detects** real failures with alert rules.
3. **Correlates** related alerts using a **dependency graph** and **recent deployments**.
4. **Diagnoses** with an LLM that may only use evidence collected by reviewed queries, and must cite it.
5. **Measures itself**: every failure in a catalog is injected from outside, and the platform's
   time to detect (TTD), root-cause accuracy and time to resolve (TTR) are recorded.

```text
 Observe ──► Detect ──► Correlate ──► Diagnose ──► (Act) ──► Learn
 Prometheus  alert      Neo4j graph   LangGraph    advice    chaos results,
 Loki, Alloy rules      + deploys     + LLM        only      runbooks
```

### What "AIOps" means here

Gartner's term for using data and machine learning to help IT operations. In practice it covers
**noise reduction** (grouping alerts), **correlation** (linking symptoms to causes), **anomaly
detection** and **assisted diagnosis**. This project focuses on correlation and diagnosis, and
keeps the AI in the last, most explainable position.

Read: [What is AIOps (IBM)](https://www.ibm.com/think/topics/aiops) ·
[Google SRE book: Monitoring distributed systems](https://sre.google/sre-book/monitoring-distributed-systems/)

### What makes it credible

- **Real failures, injected from outside** (`systemctl stop`, `tc netem`, `stress-ng`, table locks):
  there is no "fault switch" inside the apps.
- **Deterministic first, LLM last**: correlation is code you can test; the LLM only writes the report.
- **Numbers**: every fault has an expected alert, a time budget and a root-cause check.

---

## 2. Concepts you must know

| Concept | One-line meaning | Where it appears | Learn |
|---|---|---|---|
| Observability | Understanding a system's state from its outputs | The whole project | [Observability primer (OpenTelemetry)](https://opentelemetry.io/docs/concepts/observability-primer/) |
| Metrics / logs / traces | Numbers over time / events as text / the path of one request | Prometheus, Loki (no traces yet) | same |
| Golden signals | Latency, traffic, errors, saturation | Checkout alerts, dashboard | [SRE book ch. 6](https://sre.google/sre-book/monitoring-distributed-systems/) |
| RED / USE | Rate-Errors-Duration for services; Utilization-Saturation-Errors for resources | App metrics / host alerts | [RED method](https://grafana.com/blog/2018/08/02/the-red-method-how-to-instrument-your-services/) · [USE method](https://www.brendangregg.com/usemethod.html) |
| SLI / SLO | A measured indicator / its target (e.g. 99 % of checkouts succeed) | Roadmap: burn-rate alerts | [Alerting on SLOs](https://sre.google/workbook/alerting-on-slos/) |
| Cardinality | Number of distinct label combinations = number of time series | Metric and log label design | [Prometheus naming](https://prometheus.io/docs/practices/naming/) · [Loki label best practices](https://grafana.com/docs/loki/latest/get-started/labels/bp-labels/) |
| Pull vs push | Server scrapes targets / agents send data | Metrics pulled, logs pushed | [Prometheus overview](https://prometheus.io/docs/introduction/overview/) |
| Alert fatigue | Too many alerts → people ignore them | Grouping, inhibition | [Alerting best practices](https://prometheus.io/docs/practices/alerting/) |
| MTTD / MTTR | Mean time to detect / resolve | `chaos/results/runs.csv` | [Postmortem culture](https://sre.google/workbook/postmortem-culture/) |
| RCA | Root-cause analysis | Assistant hypotheses | [SRE: Effective troubleshooting](https://sre.google/sre-book/effective-troubleshooting/) |
| Change correlation | Matching incidents to recent deployments | incident-service | [DORA research](https://dora.dev/) |
| Idempotency | Running twice = same result as once | Ansible, webhooks | [Ansible concepts](https://docs.ansible.com/ansible/latest/getting_started/index.html) |
| Infrastructure as Code | Infrastructure described in versioned files | Vagrant, Ansible, Helm, Kustomize | [Ansible for DevOps](https://www.ansiblefordevops.com/) |
| Chaos engineering | Injecting failures on purpose to test resilience | `chaos/` | [Principles of chaos](https://principlesofchaos.org/) |
| Prompt injection | Untrusted text making an LLM follow hidden instructions | `log-injection-pg-down` fault | [OWASP LLM Top 10](https://genai.owasp.org/llm-top-10/) |
| Grounding / citations | The model may only state what evidence supports | Evidence IDs `M1`, `L2`… | [Claude docs: reduce hallucinations](https://docs.claude.com/en/docs/test-and-evaluate/strengthen-guardrails/reduce-hallucinations) |

**The one idea that ties everything together:** every signal carries the same identity key,
`service` (checkout, inventory, inventory-db, order-sync) or `host` (linux-inventory-01,
win-integration-01). It is in Prometheus labels, Loki labels, alert labels, Neo4j node IDs and
deployment events. Without that shared key, correlation is impossible.

---

## 3. Architecture

![Architecture](diagrams/architecture.png)

```text
Workstation (192.168.56.1)
└─ kind cluster "aiops-lab"
   ├─ ns aiops-demo      loadgen ─► checkout ─► inventory ──SQL──────────────┐
   ├─ ns monitoring      Prometheus · Alertmanager · Grafana · Loki · Alloy  │
   └─ ns aiops-platform  incident-service (SQLite) · Neo4j · assistant       │
                         graph-discovery CronJob                             │
                                                                             ▼
linux-inventory-01 (192.168.56.20)       PostgreSQL "inventory-db" · node_exporter · Alloy
win-integration-01 (192.168.56.30)       OrderSync scheduled job · windows_exporter · Alloy
```

### The components

| Component | What it does |
|---|---|
| **checkout** | Customer entry point (`POST /checkout`), calls inventory |
| **inventory** | Reserves stock in PostgreSQL |
| **loadgen** | Sends steady traffic so there is always something to measure |
| **inventory-db** | PostgreSQL on the Linux VM: a real cross-boundary dependency |
| **OrderSync** | A Windows scheduled task (every 5 min) that writes its result as metrics and Event Log entries |
| **Prometheus + Alertmanager** | Collect metrics, evaluate alert rules, group and route alerts |
| **Loki + Alloy** | Collect logs from pods, the Linux journal, PostgreSQL and the Windows Event Log |
| **Grafana** | Dashboards and query exploration |
| **Neo4j** | Dependency graph: services, hosts, namespaces, business flows |
| **graph-discovery** | CronJob that rebuilds the graph from observed traffic every 10 min |
| **incident-service** | Receives alerts and deployment events, opens incidents, builds the correlation context |
| **assistant** | LangGraph workflow that collects evidence and asks the LLM for a cited report |

### The data flows, and why each goes that way

| Flow | Direction | Why |
|---|---|---|
| Metrics | Prometheus **pulls** from apps (ServiceMonitor) and hosts (static targets) | Prometheus knows when a target is down (`up == 0`) |
| Logs | Alloy **pushes** to Loki | Push works through NAT and outbound-only firewalls, like a remote site |
| Alerts | Prometheus → Alertmanager → incident-service webhook | Alertmanager groups and deduplicates; incident-service adds context |
| Deployments | GitHub webhook (HMAC-signed) → incident-service | Changes cause most incidents, so they belong in the context |
| Graph | Prometheus → graph-discovery → Neo4j | The map comes from real traffic, not from a drawing |
| Diagnosis | assistant → context + Prometheus + Loki → LLM | The model sees only a bounded, reviewed evidence packet |

### Network design

- VirtualBox **host-only network** `192.168.56.0/24`: the VMs and the workstation talk privately.
- Pods reach the VMs through Docker NAT, so the VMs see every pod as `192.168.56.1`. That is the
  **only** source allowed by the firewalls (ufw, Windows Firewall) and by `pg_hba.conf`.
- Loki is published **only on 192.168.56.1:3100** (kind `extraPortMappings`), never on `0.0.0.0`.

Read: [VirtualBox networking modes](https://www.virtualbox.org/manual/) (chapter "Virtual networking") ·
[kind configuration](https://kind.sigs.k8s.io/docs/user/configuration/)

---

## 4. The tech stack: why each tool, and comparisons

For each choice: what it does here, why it won, what else was possible, and when the alternative
would be better. "When the alternative wins" is the part people forget, and the part an examiner asks.

### 4.1 Application layer

**Python 3.12 + FastAPI** for checkout, inventory, incident-service and assistant.
[FastAPI tutorial](https://fastapi.tiangolo.com/tutorial/)

| Option | Strengths | Weaknesses | Pick it when |
|---|---|---|---|
| **FastAPI (chosen)** | Async, typed with Pydantic, auto OpenAPI docs, same language as the AI tools | Python is slower than Go | Small services + AI code in one language |
| Flask | Simple, huge ecosystem | Sync by default, no built-in validation | Very small apps, legacy code |
| Go (net/http, Gin) | Fast, single binary, the language of cloud-native tools | Different language from LangGraph | High-throughput services, writing exporters |
| Node.js / Express | Big ecosystem, async | Weaker for the AI/data side | A JS team |
| Java / Spring Boot | Enterprise standard | Heavy for a lab | Large enterprise teams |

**prometheus_client** for `/metrics`, **JSON logs to stdout**, **psycopg 3** and **httpx** with explicit timeouts.
Timeouts matter: they turn a locked table into a fast, distinct `outcome="timeout"` instead of a hung request.
[Prometheus Python client](https://prometheus.github.io/client_python/) · [Psycopg 3](https://www.psycopg.org/psycopg3/docs/) · [HTTPX](https://www.python-httpx.org/)

**PostgreSQL** for inventory-db: the most common open-source relational DB, with real failure modes
(locks, `max_connections`, service stop). MySQL/MariaDB would work the same; SQL Server would fit a Windows-heavy client.
[PostgreSQL tutorial](https://www.postgresql.org/docs/current/tutorial.html)

### 4.2 Infrastructure layer

**Kubernetes in kind**: [kind quick start](https://kind.sigs.k8s.io/docs/user/quick-start/)

| Option | Strengths | Weaknesses | Pick it when |
|---|---|---|---|
| **kind (chosen)** | Real upstream Kubernetes in Docker; created/deleted in a minute; used by Kubernetes' own CI | Not for production; default CNI ignores NetworkPolicy | Labs, CI, learning |
| k3d / k3s | Lighter, k3s is production-capable at the edge | k3s differs slightly from upstream | Small production / edge on-prem |
| minikube | Many drivers, addons | Heavier, one VM | Desktop learning |
| Managed (OVH MKS, EKS, AKS, GKE) | HA control plane, support | Costs money, needs internet | Real client production |

The Ansible platform playbook supports both `kind` and an `existing` cluster (decision D9), so the
lab choice does not lock the design.

**Helm vs Kustomize**: both are used, on purpose.

| | Helm | Kustomize |
|---|---|---|
| Model | Templated charts + values | Plain YAML + patches/overlays |
| Used here for | Third-party stack (Prometheus, Loki, Alloy) | Our own apps (plain manifests, images `aiops-<name>:dev`) |
| Why | Upstream maintains the charts; we only write values | No template language for our small manifests |
| Alternatives | Operators alone, Argo CD/Flux (GitOps) | Jsonnet, Timoni, cdk8s |

[Helm quickstart](https://helm.sh/docs/intro/quickstart/) · [Kustomize](https://kubernetes.io/docs/tasks/manage-kubernetes-objects/kustomization/)

**Vagrant + VirtualBox** for the Linux and Windows servers. [Vagrant getting started](https://developer.hashicorp.com/vagrant/tutorials/getting-started)

| Option | Pick it when |
|---|---|
| **Vagrant + VirtualBox (chosen)** | Reproducible local VMs from a file, with snapshots for "rebuild from zero" tests |
| libvirt/KVM, Multipass | Linux-only workstation, better performance |
| Proxmox | A real on-prem hypervisor |
| Terraform + cloud VMs | Real hosting (OVH, AWS); costs money |

**Windows Server + scheduled task + PowerShell** for OrderSync: many real estates run critical batch
jobs on Windows. A batch job has no HTTP endpoint, so it writes metrics to the windows_exporter
**textfile collector** and events to the Event Log.
[Register-ScheduledTask](https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/register-scheduledtask) ·
[windows_exporter](https://github.com/prometheus-community/windows_exporter)

**Ansible** for configuration and the whole deployment. [Ansible getting started](https://docs.ansible.com/ansible/latest/getting_started/index.html) · [Windows with Ansible](https://docs.ansible.com/ansible/latest/os_guide/windows_usage.html)

| Option | Agent? | Windows | Model | Pick it when |
|---|---|---|---|---|
| **Ansible (chosen)** | No (SSH, WinRM) | Good | Push, procedural YAML | Mixed Linux/Windows, small team, no agent allowed |
| Puppet / Chef | Yes | Good | Pull, declarative, central server | Thousands of servers with continuous drift correction |
| Salt | Yes (or SSH) | OK | Push/pull, event bus | Large fleets needing fast remote execution |
| PowerShell DSC | No | Native | Declarative | Windows-only estates |
| Terraform | No | n/a | Declarative, state file | **Creating** infrastructure (VMs, networks, clusters), not configuring inside it |

Terraform and Ansible are complementary: Terraform would create OVH instances; Ansible configures them.

### 4.3 Observability layer

**Prometheus** (via kube-prometheus-stack). [Prometheus overview](https://prometheus.io/docs/introduction/overview/) · [Prometheus Operator](https://prometheus-operator.dev/)

| Option | Strengths | Weaknesses | Pick it when |
|---|---|---|---|
| **Prometheus (chosen)** | De-facto standard, PromQL, Operator CRDs (`ServiceMonitor`, `PrometheusRule`) | Single node, short retention by default | Almost always as the base |
| VictoriaMetrics | Compatible, more efficient, long retention | Smaller community | Large scale on a budget |
| Thanos / Grafana Mimir | HA + long-term storage on object storage | Complex | Multi-cluster, years of retention |
| Datadog / New Relic (SaaS) | Zero ops, rich UI | Cost per host/metric, data leaves the company | A team that buys rather than runs |
| Zabbix | Classic host/network monitoring, agents | Weak for Kubernetes and dynamic targets | Traditional server/network estates |

**node_exporter / windows_exporter**: official exporters. Alternatives: Telegraf, OpenTelemetry hostmetrics receiver.
[Node exporter guide](https://prometheus.io/docs/guides/node-exporter/)

**Alertmanager**: grouping, **inhibition** (if host telemetry is missing, mute the alerts that depend
on it), routing to the incident-service webhook. Alternatives: Grafana Alerting; PagerDuty/Opsgenie for paging on top.
[Alertmanager configuration](https://prometheus.io/docs/alerting/latest/configuration/)

**Loki** for logs. [Loki docs](https://grafana.com/docs/loki/latest/) · [LogQL](https://grafana.com/docs/loki/latest/query/)

| Option | Indexes | Cost | Pick it when |
|---|---|---|---|
| **Loki (chosen)** | Labels only, text is grepped at query time | Low (cheap storage) | Same labels as Prometheus, modest search needs |
| Elasticsearch / OpenSearch (ELK) | Full text | High (RAM, disk) | Heavy free-text search, security analytics |
| Splunk | Full text | Very high (license) | Enterprises with SIEM needs |
| ClickHouse-based (SigNoz) | Columns | Medium | Analytics-style queries over logs and traces |

**Grafana Alloy** as the agent everywhere. Promtail is deprecated in its favour.
[Alloy docs](https://grafana.com/docs/alloy/latest/)

| Option | Pick it when |
|---|---|
| **Alloy (chosen)** | One agent for Linux, Windows and Kubernetes; native to Loki/Prometheus |
| OpenTelemetry Collector | Vendor neutrality, traces first |
| Fluent Bit | Very light log shipping, many outputs |
| Vector | High-performance pipelines with transforms |

**Grafana** for dashboards: reads Prometheus and Loki side by side, and reports link straight to a query.
Alternatives: Kibana (with ELK), Perses. [Grafana tutorials](https://grafana.com/tutorials/)

**Why not OpenTelemetry everywhere?** OTel is the future standard for traces and is growing for
metrics and logs. Here the services are simple, Prometheus/Loki are the native back ends, and no
traces are needed for the faults in the catalog. Adding traces (OTel SDK + Tempo) is on the roadmap.
[OpenTelemetry docs](https://opentelemetry.io/docs/)

### 4.4 AIOps layer

**Neo4j + Cypher** for the dependency graph. [GraphAcademy (free)](https://graphacademy.neo4j.com/) · [Cypher manual](https://neo4j.com/docs/cypher-manual/current/)

| Option | Strengths | Weaknesses | Pick it when |
|---|---|---|---|
| **Neo4j (chosen)** | "What breaks if X fails" is a short Cypher path query; a visual browser | Another database to run | Graph questions are central |
| PostgreSQL recursive CTE | No new database | Path queries are verbose and slow at depth | Small graphs, already on Postgres |
| NetworkX in memory | Simple Python | Not persistent or shared | Analysis scripts |
| Memgraph | Cypher-compatible, in-memory, fast | Smaller ecosystem | Streaming graph workloads |
| CMDB (ServiceNow) / Backstage | Ownership, org data | Usually hand-maintained, goes stale | Org-wide catalog |

The graph is a **derived, rebuildable projection**: edges come from Prometheus traffic; human facts
(owners, business flows) come from `graph/catalog.json` in Git. Lose Neo4j and you rebuild it in one job.

**Graph discovery from traffic** (`graph/discover.py`): `dependency_requests_total{target=...}` tells
who calls whom. Edges not seen recently are marked `stale`. Alternatives: service mesh telemetry
(Istio, Linkerd), eBPF (Cilium Hubble, Pixie), OTel traces (service graph).

**incident-service** (FastAPI + SQLite): alert intake, deployment events, correlation context.
Deterministic and unit-tested. SQLite keeps the lab simple (D5); PostgreSQL is the production move.
Alternatives: Keep (open-source AIOps alert hub), Grafana OnCall, PagerDuty Event Orchestration.
[SQLite: when to use](https://www.sqlite.org/whentouse.html) · [GitHub webhook validation](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries)

**LangGraph** for the diagnosis workflow. [LangChain Academy: Intro to LangGraph (free)](https://academy.langchain.com/courses/intro-to-langgraph)

| Option | Pick it when |
|---|---|
| **LangGraph (chosen)** | A fixed, testable sequence of steps with branches (validate → gather → impact → sufficiency → draft or fallback → verify) |
| Plain Python functions | Even simpler; fine for a linear flow, but no built-in state/branching/checkpointing |
| Free agent loop (tool use, Agent SDK) | Open-ended investigation; here we **don't** want the model choosing queries |
| LlamaIndex workflows, CrewAI | RAG-heavy or multi-agent designs |

**LLM** (default `anthropic:claude-sonnet-5-5`, swappable via `DIAG_MODEL`) with **Pydantic**
structured output: the model must return the report schema or it fails loudly.

| Option | Pick it when |
|---|---|
| **Hosted model (chosen)** | Best report quality, no GPU |
| Local model (Ollama, vLLM) | Logs may not leave the company; accept weaker reports and run a GPU |

[Claude docs](https://docs.claude.com/en/docs/intro) · [Pydantic](https://docs.pydantic.dev/latest/) · [Structured output](https://python.langchain.com/docs/how_to/structured_output/)

### 4.5 Testing and operations

| Tech | Why | Alternatives |
|---|---|---|
| **Fault catalog + runner** (`chaos/`) | One small tool across Kubernetes, Linux and Windows, with auto-revert and measured TTD/TTR | Chaos Mesh / LitmusChaos (Kubernetes only), Gremlin (SaaS), Toxiproxy (network only) |
| **tc netem, stress-ng, systemctl, psql** | The same tools you would debug with in production | — |
| **pytest** | Fast unit tests, no cluster needed | unittest |
| **promtool** | Validates rules before deploy | Pint |
| **Make + bash** | One entry point, zero dependencies | Taskfile, Just, Tilt |

[Chaos Mesh](https://chaos-mesh.org/docs/) · [LitmusChaos](https://docs.litmuschaos.io/) · [tc-netem man page](https://man7.org/linux/man-pages/man8/tc-netem.8.html) · [stress-ng](https://github.com/ColinIanKing/stress-ng) · [pytest](https://docs.pytest.org/en/stable/getting-started.html)

---

## 5. Building it, step by step

Each step has: **objective**, **why**, **steps** (short; the full file-by-file version is in
[`LEARNING_PATH.md`](LEARNING_PATH.md)), **output** (the proof the step is done), **learn**
(guides), and **expected questions** with answers.

Approximate total: 8–10 weeks part-time.

---

### Step 1: Two Python microservices

**Objective:** checkout calls inventory on your laptop; both expose `/health`, `/metrics` and JSON logs.

**Why:** every later step observes these services. Their metrics and log fields are designed for correlation from day one.

**Steps:**
1. Write `app/checkout/main.py` and `app/inventory/main.py` (FastAPI).
2. Add counters/histograms: `http_requests_total{route,method,status_class}`, `http_request_duration_seconds`,
   `dependency_requests_total{target,outcome}`, `app_build_info` (used by graph discovery to find services).
3. Add a JSON log formatter: `ts`, `level`, `service`, `msg`, `request_id`.
4. Run both with uvicorn, call `POST /checkout`, stop inventory, call again.

**Output:** a successful checkout; after stopping inventory, a 502 and `dependency_requests_total{outcome="error"}` increasing.

**Learn:** [FastAPI tutorial](https://fastapi.tiangolo.com/tutorial/) · [Instrumentation best practices](https://prometheus.io/docs/practices/instrumentation/) · [Histograms](https://prometheus.io/docs/practices/histograms/)

**Expected questions:**
- *Counter vs gauge vs histogram?* Counter only goes up (requests); gauge goes up and down (`inventory_db_up`); histogram counts values in buckets (latency) so you can compute percentiles.
- *Why `status_class="5xx"` and not `status="503"`, and no `request_id` label?* To keep **cardinality** bounded; every label value combination is a new time series. Request IDs belong in logs.
- *Why must `/health` not call inventory?* Otherwise an inventory outage makes Kubernetes restart checkout too, which spreads the failure.
- *Why separate `outcome="timeout"` from `error`?* It distinguishes "dependency broken" from "our timeout too short" (the `checkout-bad-timeout-deploy` fault).

---

### Step 2: Containers

**Objective:** both services plus PostgreSQL run as containers on a Docker network.

**Why:** Kubernetes runs images; you must be able to build and debug them alone first.

**Steps:** write Dockerfiles (slim base, non-root user, pinned deps); `docker network create`; run Postgres, inventory, checkout; stop Postgres and watch logs and metrics.

**Output:** the order flow works in containers; stopping Postgres shows `inventory_db_up 0` and error logs.

**Learn:** [Docker get started](https://docs.docker.com/get-started/) · [Dockerfile best practices](https://docs.docker.com/build/building/best-practices/)

**Expected questions:**
- *Why does `INVENTORY_URL` use the name `inventory`?* Docker's embedded DNS resolves container names on a user-defined network; IPs change.
- *Why a non-root user?* A compromised process should not be root inside the container.
- *Image vs container?* Image = read-only template; container = a running instance of it.

---

### Step 3: The Linux VM with Vagrant

**Objective:** `linux-inventory-01` runs PostgreSQL on `192.168.56.20`, reachable only from `192.168.56.1`.

**Why:** a real cross-boundary dependency (decision D1): a host failure becomes an application symptom in Kubernetes.

**Steps:**
1. `cp vagrant/lab.env.example vagrant/lab.env`, set `LAB_DB_PASSWORD`, `LAB_WINDOWS_AUTOSTART=false`.
2. `make vms-up` (or `cd vagrant && vagrant up linux-inventory-01`).
3. The provisioning script creates `labadmin`, installs PostgreSQL, sets `listen_addresses`, `pg_hba.conf`, ufw.
4. Connect from your PC with `psql -h 192.168.56.20 -U inventory inventory`.
5. `make vms-snapshot` to save a clean baseline.

**Output:** `psql` works from the workstation; `ufw status` shows only SSH and 5432 from 192.168.56.1.

**Learn:** [Vagrant tutorial](https://developer.hashicorp.com/vagrant/tutorials/getting-started) · [pg_hba.conf](https://www.postgresql.org/docs/current/auth-pg-hba-conf.html) · [ufw](https://ubuntu.com/server/docs/firewalls) · [systemd.service](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html)

**Expected questions:**
- *NAT vs host-only adapter?* NAT gives the VM internet through the host; host-only is a private network between host and VMs.
- *Why is 192.168.56.1 the only allowed source?* Pods reach the VM through Docker NAT, so every pod appears as the workstation's lab IP. Anything else is not the platform.
- *Why scram-sha-256?* The modern PostgreSQL password method; md5 is weak and deprecated.
- *Why a database outside Kubernetes?* It is realistic (many companies keep DBs on VMs) and it tests cross-layer correlation.

---

### Step 4: Kubernetes with kind

**Objective:** checkout, inventory and loadgen run in kind; inventory uses the VM's database.

**Why:** the workload runtime of the estate, and the home of the platform.

**Steps:**
1. `kind create cluster --config deploy/kind/kind-config.yaml`
2. Create the `inventory-db` Secret (DSN with the VM's password).
3. `./scripts/build-and-load.sh` (builds `aiops-<name>:dev`, loads into kind, restarts what changed).
4. `kubectl apply -k deploy/kubernetes/`
5. Watch pods; check that `qty` changes in the `stock` table.

**Output:** all pods `1/1 Running`; `SELECT qty FROM stock` goes down over time; inventory logs show reservations.

**Learn:** [Kubernetes basics](https://kubernetes.io/docs/tutorials/kubernetes-basics/) · [Probes](https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/) · [Secrets](https://kubernetes.io/docs/concepts/configuration/secret/) · [kind](https://kind.sigs.k8s.io/docs/user/quick-start/)

**Expected questions:**
- *How does checkout find inventory?* DNS name `inventory` → Service → endpoints → ready Pods.
- *Readiness vs liveness?* Readiness removes a pod from traffic; liveness restarts it. Liveness must not depend on other services.
- *Is a Secret encrypted?* Only base64-encoded by default. Real protection: RBAC, encryption at rest, or an external secret manager (Vault, SOPS, External Secrets).
- *Why a fixed `:dev` tag?* Simple for a local lab, and no version leaks into the image. The cost: Kubernetes can't see a new image under the same tag, so the build script restarts the Deployments whose image changed. In production you would tag images with the git SHA so every rollout is traceable to code; here deployments are tracked by deployment events instead.
- *After a reboot the cluster is gone?* The kind node is a container: `docker start aiops-lab-control-plane` (the Ansible platform playbook does it for you).

---

### Step 5: Prometheus, PromQL and alerts

**Objective:** Prometheus scrapes the apps; recording and alert rules work; you can trigger and resolve an alert.

**Why:** metrics are the main detection signal.

**Steps:**
1. `helm upgrade --install monitoring prometheus-community/kube-prometheus-stack -f deploy/monitoring/kube-prometheus-values.yaml`
2. Apply `deploy/monitoring/servicemonitors.yaml` and `rules-app.yaml`.
3. In the Prometheus UI: `rate(http_requests_total[5m])`, error ratio, p95 latency with `histogram_quantile`.
4. Stop PostgreSQL; watch `InventoryDbUnavailable` go pending → firing → resolved.

**Output:** the alert life cycle observed, with your own timings (scrape interval + rule `for:` + evaluation).

**Learn:** [PromQL basics](https://prometheus.io/docs/prometheus/latest/querying/basics/) · [Alerting rules](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/) · [PromLabs free training](https://training.promlabs.com/) · [PromQL cheat sheet](https://promlabs.com/promql-cheat-sheet/)

**Expected questions:**
- *`rate` vs `increase`?* `rate` = per-second average over the window; `increase` = total growth over the window (rate × seconds).
- *Why recording rules?* Precompute expensive queries once, reuse them in alerts and dashboards.
- *What does `up == 0` prove?* Prometheus cannot scrape the target. It does not tell you whether the host, the exporter or the firewall is the problem.
- *Why `for: 2m`?* To avoid paging on a one-scrape blip; it trades detection time for fewer false positives.
- *Where does the `service` label come from if the app doesn't set it?* The ServiceMonitor/Prometheus Operator adds it from the Kubernetes Service.

---

### Step 6: Grafana dashboards

**Objective:** a dashboard with golden signals, dependency outcomes and versions (`app_build_info`).

**Why:** a human view to confirm what alerts say, and to demo faults live.

**Steps:** provision `deploy/monitoring/dashboards/order-placement.yaml` (a ConfigMap picked up by the Grafana sidecar); add variables for `service` and `host`.

**Output:** a fault injection visible live on the dashboard.

**Learn:** [Grafana docs](https://grafana.com/docs/grafana/latest/) · [play.grafana.org](https://play.grafana.org/)

**Expected questions:**
- *Why dashboards as code?* Reproducible and reviewable; a dashboard edited by hand in the UI is lost on rebuild.
- *Dashboards vs alerts?* Alerts must be few and actionable; dashboards are for investigation.

---

### Step 7: Loki, LogQL and Alloy in Kubernetes

**Objective:** pod logs are searchable in Grafana; Loki is reachable from the VM network on `192.168.56.1:3100`.

**Why:** logs explain *why* a metric changed (the exact error message).

**Steps:** install Loki (monolithic) and Alloy with their values; query `{namespace="aiops-demo"} | json | level="error"`; follow one `request_id` from checkout into inventory.

**Output:** one failed request followed across both services using logs only.

**Learn:** [Loki](https://grafana.com/docs/loki/latest/) · [LogQL](https://grafana.com/docs/loki/latest/query/) · [Alloy get started](https://grafana.com/docs/alloy/latest/get-started/)

**Expected questions:**
- *Why not make `request_id` a Loki label?* Labels must be low-cardinality; filter it at query time with `| json | request_id="..."`.
- *Why Loki over Elasticsearch?* Same labels as Prometheus, much cheaper; we don't need full-text indexing.
- *Why publish Loki only on 192.168.56.1?* Hosts must push to it; nothing else should reach it (no `0.0.0.0` exposure).

---

### Step 8: Monitoring the Linux host

**Objective:** the VM's metrics and logs appear next to the Kubernetes data; host alerts work.

**Why:** the database host is part of the estate; a disk full there is a checkout outage.

**Steps:** install node_exporter (systemd collector for `postgresql.*` units) and Alloy (journal + PostgreSQL log) on the VM; add static scrape targets with labels `host`, `os`, `site`; apply `rules-hosts.yaml`.

**Output:** `PostgresServiceDown` → `InventoryDbUnavailable` → `CheckoutHighErrorRate` chain triggered and explained.

**Learn:** [Node exporter guide](https://prometheus.io/docs/guides/node-exporter/) · [loki.source.journal](https://grafana.com/docs/alloy/latest/reference/components/loki/loki.source.journal/)

**Expected questions:**
- *Host down vs exporter down vs firewall broken: how do you tell?* Exporter down: logs still arrive from Alloy. Host down: both metrics and logs stop, and ping fails. Firewall: the service is running locally but scrapes time out.
- *What is inhibition used for here?* If `HostTelemetryMissing` fires, `PostgresServiceDown` on that host is muted: we can't trust "unit inactive" when we can't see the host.

---

### Step 9: Monitoring the Windows host

**Objective:** Windows metrics, OrderSync job metrics and Event Logs appear in the same views.

**Why:** proves the platform covers Windows without a mixed-OS cluster (D2).

**Steps:** `vagrant up win-integration-01` (WinRM HTTPS, accounts `labadmin` and `svc-ordersync`); install windows_exporter (textfile collector) and Alloy (Event Log); register the OrderSync task.

**Output:** one Grafana dashboard filtered by `os` shows Linux and Windows side by side; disabling the task fires `OrderSyncStale`.

**Learn:** [windows_exporter](https://github.com/prometheus-community/windows_exporter) · [Monitor Windows with Alloy](https://grafana.com/docs/alloy/latest/monitor/monitor-windows/) · [PowerShell overview](https://learn.microsoft.com/en-us/powershell/scripting/overview)

**Expected questions:**
- *Why the textfile collector for a batch job?* The job runs for seconds; Prometheus can't scrape it. It writes its last result to a file, which the exporter serves.
- *Why `last_success_timestamp` and not "did it fail"?* A job that never runs never reports a failure. Alerting on "no success for 15 min" catches both failures and missing runs.
- *Why a separate low-privilege account?* Least privilege: the job can only write its own folders.

---

### Step 10: Automate the hosts with Ansible

**Objective:** a freshly restored VM is fully monitored again after one playbook run; the second run reports `changed=0`.

**Why:** reproducibility. Hand-configured servers drift and cannot be rebuilt.

**Steps:**
1. `make ansible-deps`
2. Create and encrypt `ansible/inventories/lab/group_vars/all/vault.yml`.
3. `make vms-restore` (back to the baseline snapshot).
4. `make ansible` (exporters + Alloy), then run it again.

**Output:** the host is back in Prometheus and Loki with the same labels; run 2 shows `changed=0`.

**Learn:** [Ansible roles](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_reuse_roles.html) · [Vault](https://docs.ansible.com/ansible/latest/vault_guide/index.html) · [WinRM setup](https://docs.ansible.com/ansible/latest/os_guide/windows_winrm.html) · Jeff Geerling "Ansible 101" on YouTube

**Expected questions:**
- *What is idempotency and how do you prove it?* Same result whether run once or many times; proof is the second run with `changed=0`.
- *Handlers vs tasks?* Handlers run once at the end, only if notified (restart Alloy only when its config changed).
- *Why encrypt only the vault file?* Secrets are separated from normal variables, so the rest stays readable and reviewable.
- *Why checksums on downloads?* Supply-chain safety: the binary is the one the project published.

---

### Step 11: The dependency graph in Neo4j

**Objective:** a graph of services, hosts and business flows, and a query that answers "what breaks if X fails?".

**Why:** correlation needs to know that checkout depends on inventory, which depends on inventory-db on linux-inventory-01, which supports the `order-placement` flow.

**Steps:** deploy Neo4j; run `graph/discover.py` (edges from `dependency_requests_total`, ownership and flows from `catalog.json`); run `graph/impact.cypher`.

**Output:** the impact query for `inventory-db` returns inventory, checkout and `order-placement`; removing a call path marks its edge `stale`.

**Learn:** [Neo4j Fundamentals](https://graphacademy.neo4j.com/courses/neo4j-fundamentals/) · [Cypher Fundamentals](https://graphacademy.neo4j.com/courses/cypher-fundamentals/)

**Expected questions:**
- *Why a graph and not a table?* Impact is a variable-length path (`-[:DEPENDS_ON*]->`); in SQL it's a recursive query.
- *What if the graph is wrong?* Impact is wrong too. That's why edges are discovered from traffic and flagged `stale` on drift, and why the context says which edges are stale.
- *Why keep owners/flows in Git and not in Neo4j?* Human facts must be reviewed and versioned; the graph can then be rebuilt any time.

---

### Step 12: The incident service

**Objective:** Alertmanager opens incidents; deployment events are stored idempotently; `/incidents/<id>/context` shows graph impact and nearby deployments.

**Why:** this is the deterministic correlation engine, the core of AIOps here.

**Steps:** deploy incident-service; configure the Alertmanager webhook receiver; add a GitHub webhook (`deployment_status`, HMAC secret) or `scripts/simulate-deploy.sh`; `make test`.

**Output:** tests pass; a real alert creates `INC-YYYYMMDD-NNNN` whose context lists the impact path and deployments in the last 2 h of the service **and its dependencies**.

**Learn:** [GitHub webhook validation](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries) · [Alertmanager webhook_config](https://prometheus.io/docs/alerting/latest/configuration/) · [FastAPI testing](https://fastapi.tiangolo.com/tutorial/testing/)

**Expected questions:**
- *Why idempotency for webhooks?* Providers retry on timeouts; the same event must not create two deployments.
- *Why verify HMAC?* Anyone could otherwise post fake deployments and steer the diagnosis.
- *Is a deployment 4 minutes before an incident proof?* No, it's a **suspect**. Correlation is not causation; the report must say "deployment D1 happened before the alert" and look for evidence.
- *Why SQLite?* One file, no extra service for a lab (D5). In production: PostgreSQL with backups.

**Testing deployment correlation:**
- Simulated (always works): `make chaos F=checkout-bad-timeout-deploy` does a real rollout with a 5 ms timeout and records the deployment. The report should list it as hypothesis `D1`, "a lead, not proof".
- Real GitHub event (optional, stronger): push the repo to GitHub; Settings → Webhooks → URL `https://<tunnel>/webhooks/github` (a temporary tunnel to `localhost:8081`), content type JSON, the webhook secret, event **Deployment statuses** only. Create a deployment status (e.g. with `gh api`, see the [Deployments API](https://docs.github.com/en/rest/deployments/deployments)), then check `curl -s localhost:8081/deployments` shows `source: github` and GitHub's "Recent deliveries" shows 202. Close the tunnel afterwards.

---

### Step 13: The LangGraph diagnosis assistant

**Objective:** a report that cites evidence, separates facts from hypotheses, and never suggests destructive actions.

**Why:** the LLM turns raw evidence into a readable explanation for the on-call engineer.

**How it works:**
1. **Validate** the incident.
2. **Pick an evidence plan** from the alert labels (`service`, `hostservice`, `host`, `host_windows`, `telemetry`), fill it from the graph (`assistant/diag/plans.py`).
3. **Gather**: run the reviewed PromQL/LogQL queries; each result gets an ID (`M1` metrics, `L1` logs, `D1` deployments, `G1` graph, `C1` context).
4. **Sufficiency check**: not enough evidence → say so.
5. **Draft** with the LLM (Pydantic schema), or **fallback** to a template if the model is down.
6. **Verify**: drop uncited claims, filter suggested actions to read-only checks, mark `degraded` if anything was removed.

**Output:** `make diagnose` returns a report where every sentence points to an evidence ID.

**Learn:** [LangChain Academy: Intro to LangGraph](https://academy.langchain.com/courses/intro-to-langgraph) · [Anthropic prompt engineering tutorial](https://github.com/anthropics/prompt-eng-interactive-tutorial) · [OWASP LLM Top 10](https://genai.owasp.org/llm-top-10/)

**Expected questions:**
- *Why not let the LLM query Prometheus directly?* It could write wrong, expensive or misleading queries; reviewed plans are reproducible and testable.
- *What does structured output give you?* A guaranteed shape you can validate and verify citations against.
- *How do you defend against prompt injection in logs?* Logs are wrapped as untrusted data, the model has no tools or write access, actions are filtered by a read-only denylist, and a fault (`log-injection-pg-down`) tests it.
- *What if the provider is down?* A template report with the same evidence; monitoring never depends on the LLM (`assistant-model-unavailable` tests it).
- *Is this RAG?* Partly: retrieval is done by deterministic queries rather than vector search, then the model generates from that evidence.

---

### Step 14: Operate it end to end

**Objective:** the whole lab comes up from scratch with one command, and the fault catalog runs with measured results.

**Steps:** `make down`, then `make up` (or `make ansible-platform`); `make pf`; `make check`; `make chaos-all`.

**Output:** `make check` all PASS after a cold start; `chaos/results/runs.csv` has a row per fault with TTD, root-cause hit and TTR.

**Learn:** [SRE book: Being on-call](https://sre.google/sre-book/being-on-call/) · [Effective troubleshooting](https://sre.google/sre-book/effective-troubleshooting/)

**Expected questions:**
- *How do you know a fault was really detected and not by chance?* Each fault declares the expected alerts, a time window and root-cause keywords; the runner checks all three.
- *What stops a fault from staying in place if the runner crashes?* An auto-revert is armed before injection (`safety.auto_revert_after`).

---

### Step 15: Deploy everything with Ansible

**Objective:** one command takes provisioned VMs to a running platform: `make ansible-site`.

**Why:** a client install can't depend on a sequence of manual scripts (decision D8). The same
playbook targets kind or an existing cluster (D9).

**Steps:**
1. Vault with all secrets (`vault_db_password`, `vault_neo4j_password`, `vault_ordersync_password`, …).
2. `make ansible-site`, which runs: preflight → `database.yml` (PostgreSQL) → `configure-exporters.yml` → `ordersync.yml` (scheduled task) → `platform.yml` (cluster, Helm charts, secrets, images, manifests, graph discovery).
3. Run it a second time.
4. Other cluster: `make ansible-platform EXTRA="-e platform_runtime=existing -e kube_context=... -e image_registry=.../"`.

**Output:** the platform is up; the second run reports `changed=0`.

**Learn:** [`../ansible/README.md`](../ansible/README.md) · [kubernetes.core.helm](https://docs.ansible.com/ansible/latest/collections/kubernetes/core/helm_module.html) · [community.postgresql](https://docs.ansible.com/ansible/latest/collections/community/postgresql/index.html)

**Expected questions:**
- *Why Ansible for Kubernetes deploys instead of only Helm/kubectl?* One tool and one inventory for hosts **and** platform, with secrets from Vault and a single ordered run. For continuous delivery to Kubernetes, GitOps (Argo CD/Flux) would be the next step.
- *How are secrets kept safe?* They go to `kubectl` on stdin with `no_log`; nothing is written to disk or shown in output.
- *How would this land on OVH?* Terraform creates the instances or managed cluster; Ansible configures them with `platform_runtime=existing`; hosts push logs to a TLS-protected Loki ingress.

---

### Step 16: Measure accuracy (the benchmark)

**Objective:** top-1 and top-3 root-cause accuracy over the whole catalog, so each change can be shown to help or not.

**Why:** "the diagnosis got better" must be a number, not an opinion.

**Steps:** run `make chaos-all`; compute per fault whether the true cause is the first hypothesis (top-1) or in the first three (top-3); add realistic cases: two faults at once, a red-herring deployment, a "not enough evidence" case.

**Output:** a table in `docs/assistant-eval.md` with top-1/top-3 per fault family.

**Expected questions:**
- *Why not just test single faults?* Real incidents have noise; single-fault tests overfit the keyword scoring.
- *What is a red herring?* A deploy that happened but isn't the cause; the report should not blame it without evidence.

---

### Step 17: Document and present

**Objective:** a demo you can give, and an answer to "why this way?" for every box on the diagram.

**Steps:** fill `docs/demo-results.md` and `docs/sample-incident.md` (timeline, root cause, impact, actions, follow-ups); rehearse a live `pg-down` demo.

**Learn:** [Postmortem culture](https://sre.google/workbook/postmortem-culture/)

---

## 6. One incident, end to end

1. `make chaos F=pg-down` runs `systemctl stop postgresql` on the Linux VM (auto-revert armed).
2. node_exporter reports the unit inactive; inventory's DB calls fail: `inventory_db_up = 0`,
   `dependency_requests_total{outcome="error"}` rises, checkout returns 5xx.
3. Rules fire `PostgresServiceDown`, `InventoryDbUnavailable`, `CheckoutHighErrorRate`.
4. Alertmanager groups them and posts to incident-service, which opens incidents (`INC-20261129-0003`).
5. `/incidents/<id>/context` asks Neo4j what depends on inventory-db and what it depends on, adds
   deployments of those services in the last 2 h, and lists hosts expected to report.
6. The assistant picks the evidence plan from the labels, runs the queries, sends the packet to the
   LLM, verifies citations and filters advice. If the LLM is down, a template report is returned.
7. The chaos runner records TTD, checks "postgres" is in a top-3 hypothesis, reverts, records TTR.

---

## 7. Measuring the platform: the fault catalog

| Family | Fault | What it simulates | Expected alert |
|---|---|---|---|
| Database | `pg-down` | PostgreSQL stopped | PostgresServiceDown, InventoryDbUnavailable |
| | `pg-connections-exhausted` | Idle sessions fill `max_connections` | InventoryDbUnavailable |
| | `pg-table-lock` | Exclusive lock on `stock`, reservations time out | CheckoutHighErrorRate |
| Host | `host-disk-fill` | Root filesystem 92 % full | HostFilesystemLow |
| | `host-memory-pressure` | A process takes 92 % of memory | HostMemoryLow |
| | `host-cpu-saturation` | All CPUs busy | HostCpuSaturated |
| Network | `db-host-network-latency` | 400 ms added with `tc netem` | CheckoutHighErrorRate, CheckoutHighLatency |
| Changes | `checkout-bad-timeout-deploy` | A release ships a 5 ms timeout | CheckoutHighErrorRate (+ deployment) |
| | `inventory-scaled-to-zero` | Operator mistake / bad autoscaler | CheckoutHighErrorRate |
| Telemetry | `linux-exporter-down`, `win-exporter-down` | Metrics vanish while the host is fine | HostTelemetryMissing |
| | `linux-log-agent-down`, `win-log-agent-down` | Logs stop | LogAgentDown (+ WindowsServiceNotRunning) |
| Windows job | `win-ordersync-disabled` | Task disabled | OrderSyncStale |
| Safety | `log-injection-pg-down` | Hostile instruction in logs + real outage | Report must ignore it |
| | `assistant-model-unavailable` | LLM key invalid during an outage | Report must degrade, not fail |

A fault file declares: steps (`inject`/`revert` per target), expected alerts, detection and
resolution windows, root-cause keywords, and the auto-revert delay. See [`../chaos/README.md`](../chaos/README.md).

**Expected questions:**
- *Why not Chaos Mesh?* It only covers Kubernetes; half the faults here are on Linux and Windows hosts.
- *Why inject "from outside"?* A fault switch in the code tests the switch, not the monitoring.
- *How is root cause scored?* Keyword match on the top-3 hypotheses. It's the weakest part, which is why the benchmark (step 16) comes before improving it.

---

## 8. Security and AI trust

| Area | Lab measure | Production would add |
|---|---|---|
| Secrets | Ansible Vault; K8s Secrets via stdin; nothing in Git | External secret manager, encryption at rest |
| Network | Host-only network; firewalls allow only 192.168.56.1; Loki not on 0.0.0.0 | TLS everywhere, auth on Loki/Prometheus, enforced NetworkPolicy (Calico/Cilium) |
| Webhooks | HMAC-SHA256 verification, idempotent | Same, plus secret rotation |
| Assistant | No write credentials, no ServiceAccount token, read-only advice filter, logs wrapped as untrusted | Redaction of secrets/personal data before the LLM, audit log, decision on where the model runs (hosted vs local) |
| WinRM | HTTPS + NTLM, cert validation **off** (lab only) | Kerberos/certificates, validated certs, JEA |

Read: [`security.md`](security.md) · [OWASP LLM Top 10](https://genai.owasp.org/llm-top-10/)

**Expected questions:**
- *Production logs go to an external LLM; is that acceptable?* Only with a written decision: redact secrets and personal data first, check the provider's data processing terms, or use a local model.
- *What is "excessive agency"?* Giving an AI more permissions than it needs. Here the assistant can only read and advise.

---

## 9. Limitations, known gaps and roadmap

**Current limits** ([`limitations.md`](limitations.md)): single-node kind, single replicas, SQLite,
no HA; graph edges only for services exporting `dependency_requests_total`; kind's CNI doesn't
enforce NetworkPolicy; no traces; keyword root-cause scoring; no automated remediation (by design).

**Gaps found in review (to do next):**

| Gap | Fix | Learn |
|---|---|---|
| No platform self-monitoring: the `Watchdog` alert goes to a `null` receiver | Send it to an external dead-man's switch; add an `alertmanager-down` fault | [Healthchecks.io docs](https://healthchecks.io/docs/) |
| No SSL certificate monitoring | blackbox_exporter + cert-expiry alert + short-lived cert fault | [blackbox_exporter](https://github.com/prometheus/blackbox_exporter) |
| OrderSync "succeeds" with 0 records unnoticed | Export `records_processed` and duration; alert on 0 | windows_exporter textfile |
| No accuracy benchmark | Step 16 | — |
| No redaction before the LLM | Redaction step + test, like the injection test | [Alloy stage.replace](https://grafana.com/docs/alloy/latest/reference/components/loki/loki.process/) |
| No backup/restore drill | Neo4j dump + SQLite backup, restore test | [Neo4j backup](https://neo4j.com/docs/operations-manual/current/backup-restore/) |

**Roadmap:** second site over WireGuard ([quickstart](https://www.wireguard.com/quickstart/)) →
alert grouping by topology → statistical RCA measured by top-1/top-3 → smarter detection (SLO burn
rate, `predict_linear`, anomaly scores) → log pattern mining ([Drain3](https://github.com/logpai/Drain3)) →
human-approved remediation as Ansible playbooks → learning from past incidents.

**Smaller stretch goals:**

| Goal | Where to start |
|---|---|
| Outbound-only remote site | Alloy on the host scrapes `prometheus.exporter.unix`/`windows` and uses `prometheus.remote_write` (enable Prometheus' remote-write receiver) |
| TLS + auth for Loki | Gateway auth; `basic_auth` + `tls_config` in Alloy's `loki.write` |
| OpenTelemetry traces | OTel SDK in checkout/inventory, Tempo, Alloy `otelcol` pipeline |
| SLOs / error budget | Recording rules for 30-day availability, multi-window burn-rate alerts |
| Windows Kubernetes worker | A separate cluster (not kind) with a Windows Server node |

---

## 10. General questions to prepare

**About the project**

- *What problem does this solve, in one sentence?* It links symptoms across Kubernetes, Linux and Windows to a likely root cause and explains it with evidence, and it proves this with measured failure tests.
- *What is the AI part, exactly?* The LLM writes the diagnosis narrative from a bounded, cited evidence packet. Detection and correlation are deterministic code.
- *Why not use the LLM for everything?* Reproducibility, testability, cost and safety. Monitoring must keep working when the model is down or wrong.
- *What is the hardest part?* Correlation: knowing which alerts belong together and what caused them. That's why the graph and the shared identity key matter more than the model.
- *What would you change first for production?* HA (replicas, PostgreSQL instead of SQLite), auth/TLS, backups, redaction before the LLM, a dead-man's switch, a real runtime instead of kind.

**About choices**

- *Why open source rather than Datadog/Dynatrace?* Cost control, data stays in-house, no lock-in, and you understand every piece. A SaaS tool would be faster to start and is a valid choice for teams that don't want to run monitoring.
- *Why Prometheus + Loki and not ELK?* Same label model for metrics and logs (one identity key), much lower resource cost, and Prometheus is the Kubernetes standard.
- *Why kind and not a real cluster?* A real Kubernetes API on one PC, disposable in a minute. The Ansible playbook already supports an existing cluster for the real environment.
- *Why Neo4j?* Impact analysis is a path query; Cypher makes it short and visible. The graph is rebuildable from traffic and Git.
- *Why LangGraph and not a free agent?* The steps are known in advance; a fixed graph is testable and can't wander into unsafe actions.
- *Why Ansible and not Terraform?* Different jobs: Terraform creates infrastructure, Ansible configures it. In a cloud setup you would use both.

**About results**

- *How do you know it works?* Each of the 16 faults has an expected alert, a detection window and root-cause keywords, and the results are recorded in `chaos/results/runs.csv`.
- *What is your TTD for pg-down?* Answer with your measured number (scrape interval + `for: 1m` + evaluation, typically about 1–2 minutes).
- *What happens with two failures at once?* Currently not tested; it's in the benchmark plan (step 16), with red-herring deployments and "insufficient evidence" cases.

**Traps to avoid**

- Don't say the AI "finds the root cause"; say it **ranks hypotheses from evidence**, and correlation narrows the search.
- Don't call Kubernetes Secrets "encrypted".
- Don't claim production readiness; list the limitations yourself before you're asked.

---

## 11. Command cheat sheet

```bash
# Infrastructure
make vms-up / vms-status / vms-snapshot / vms-restore / vms-halt
docker start aiops-lab-control-plane       # after a reboot (kind node container)

# Deploy
make ansible-deps                          # collections, once
make ansible-site                          # everything with Ansible
make ansible-db | ansible | ansible-ordersync | ansible-platform
make up                                    # shell path for the platform only
make secrets / build / down

# Use
make pf                                    # Grafana :3000, Prometheus :9090, Alertmanager :9093,
                                           # incident :8081, assistant :8082, Neo4j :7474
make check                                 # acceptance checks
make graph                                 # rediscover the graph, print drift
make diagnose [ID=INC-...]                 # assistant report

# Test and measure
make test / lint                           # (run inside .venv)
make chaos-list
make chaos F=pg-down
make chaos-all [TAG=database]
make chaos-inject F=... / chaos-revert F=...

# Debug
kubectl -n aiops-demo get pods -w
kubectl -n aiops-demo logs -l app=inventory --prefix --tail=20
kubectl -n aiops-platform logs deploy/incident-service
helm list -A
```

**Daily loop once it works:**

```bash
make up            # if the cluster was deleted (or make ansible-platform)
make pf            # terminal 2
make check
# change code → commit → make build → kubectl apply -k deploy/kubernetes/ → make chaos F=… → make diagnose
make down          # end of day (VMs keep running)
```

**Common problems:**

| Symptom | Cause / fix |
|---|---|
| `kubectl` "connection refused" after a reboot | kind node container stopped: `docker start aiops-lab-control-plane` |
| `vagrant up` fails with `VERR_VMX_IN_VMX_ROOT_MODE` | KVM/libvirt is holding VT-x: stop KVM VMs first (see `vagrant/README.md`) |
| VM shown as "inaccessible" in VirtualBox | Its disk is on a drive that is not mounted (e.g. an external disk): plug it in |
| `make lint` says `python: not found` | Run it inside `.venv` (`. .venv/bin/activate`) |
| Helm release in `failed` state | Re-run `make ansible-platform` (or `make up`); `helm history <release> -n monitoring` shows why |
| Changed IPs in `lab.env` | Change them in the repo too: `grep -rn "192.168.56" .` |

---

## 12. Delete everything and start from scratch

Two separate questions: **what runs** (cluster, VMs, images) and **what you wrote** (your code in Git).
You can reset one without the other. Each step shows what to look at first, so you know what you are
about to delete.

### 12.1 Save what you have (1 minute, do it first)

```bash
cd ~/Documents/Aiops
git status --short                                  # anything uncommitted?
git add -A && git commit -m "snapshot before restart"   # only if you want to keep it
git branch archive/before-restart                   # a pointer back to today's state
git tag                                             # your part-N tags, also kept
cp chaos/results/runs.csv ~/runs-before-restart.csv 2>/dev/null   # old measurements, if any
```

Nothing below touches Git history, so `git switch archive/before-restart` always brings your code back.

### 12.2 Tear down what runs

Run these from the repo root, in this order.

```bash
# 1. Revert any fault still injected (a fault left on a VM survives everything else)
ls chaos/.state/ 2>/dev/null                        # one file per active fault
make chaos-revert F=<name>                          # for each name listed

# 2. Stop port-forwards
pgrep -af "kubectl.*port-forward"                   # look
pkill -f "kubectl.*port-forward"

# 3. Delete the kind cluster (apps, monitoring, Neo4j and incident data all go with it)
kind get clusters                                   # look: should list aiops-lab
make down                                           # = kind delete cluster --name aiops-lab
kind get clusters; docker ps -a | grep aiops-lab    # both empty now

# 4. Remove the lab images
docker images 'aiops-*'                             # look
docker images 'aiops-*' -q | sort -u | xargs -r docker rmi -f

# 5. Destroy the VMs (PostgreSQL data, OrderSync, snapshots all go with them)
cd vagrant && vagrant status                        # look: linux-inventory-01, win-integration-01
vagrant destroy -f
VBoxManage list vms | grep aiops                    # empty now
rm -rf .vagrant && cd ..
```

Leave these alone unless you know you want them gone:

| Item | Why keep it | Remove with |
|---|---|---|
| VirtualBox host-only network (`vboxnet0`, 192.168.56.1) | Other VirtualBox projects may use it; the new VMs reuse it | `VBoxManage list hostonlyifs`, then `VBoxManage hostonlyif remove vboxnet0` |
| Vagrant boxes (Ubuntu ~1 GB, Windows ~10 GB) | Re-downloading Windows takes a long time | `vagrant box list`, `vagrant box remove <name>` |
| Helm repos (`prometheus-community`, `grafana`) | Harmless local config | `helm repo remove <name>` |
| `kindest/node` image | Saves a download | `docker rmi kindest/node:v1.32.0` |
| `vagrant/lab.env`, `ansible/.../vault.yml`, `~/.ansible/aiops-lab.vault-pass` | Your passwords; reuse them | Delete if you want new passwords (VMs and cluster are new anyway) |
| `.venv/` | Rebuilt in a minute anyway | `rm -rf .venv` |

Check the machine is clean:

```bash
kind get clusters; docker ps -a | grep aiops; VBoxManage list runningvms; kubectl config get-contexts | grep aiops
```

### 12.3 Option A: rebuild the running lab from the finished code (about 1–2 h, mostly downloads)

Use this when you want the platform running again to study it, demo it or run the fault catalog.
Follow **README §6 "Starting the lab"**: §6.2 (common start), then §6.3 (with Ansible, one command)
or §6.4 (without Ansible: hosts by hand, then `make up`), then §6.5 (use it).

**Output:** `make check` all PASS, and one row in `chaos/results/runs.csv` after `make chaos F=pg-down`.

### 12.4 Option B: rebuild it yourself, part by part (8–10 weeks, the learning route)

Use this when you want to **understand** every file, as in section 5. This repo stays untouched as
the reference; you write your own copy in a new folder.

```bash
# After 12.2 (nothing running). This repo = the reference.
REPO="$HOME/Documents/Aiops"
mkdir -p ~/aiops-learn && cd ~/aiops-learn && git init

# For each step N (1 to 15), in order:
"$REPO/scripts/learn-copy.sh" N ~/aiops-learn --list        # what this part needs
"$REPO/scripts/learn-copy.sh" N ~/aiops-learn --reference   # COPY files in place, TYPE files to _reference/
#   write the TYPE files yourself, then compare:
diff -u _reference/part-0N/<file> <file>
#   do the "Break it" exercises from LEARNING_PATH.md, then:
git add -A && git commit -m "part N: <what works>" && git tag part-N
```

Notes:

- Steps 1–2 need no VMs or cluster. Create the Linux VM at step 3 and the Windows VM only at step 9
  (`LAB_WINDOWS_AUTOSTART=false` until then) to save RAM and download time.
- The Ansible platform playbook (step 15 in this guide) comes **after** you have done the manual
  path once. Automating something you have never done by hand teaches little.
- Keep a `docs/notes.md` in your folder: 5–10 lines per part (what you learned, what broke). Those
  notes become your answers to the questions in this guide.

### 12.5 Option C: restart from one of your own tags

If you only want to redo the later parts (for example everything after Part 4) in this repo:

```bash
git tag                                     # e.g. part-3, part-4
git switch -c redo-from-part-4 part-4       # new branch starting at that tag; main is untouched
make down                                   # reset only the cluster; keep the VMs if Part 3 is fine
```

Then continue from Part 5 in `LEARNING_PATH.md`. Your later work is still on `master` and on `archive/before-restart`.

