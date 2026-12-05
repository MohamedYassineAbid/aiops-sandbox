# AIOps Sandbox

A small but complete AIOps platform for a mixed estate: **Kubernetes workloads, a Linux server and a
Windows server**. It detects real faults, links related signals through a dependency graph, writes an
evidence-cited diagnosis with an LLM, and **measures itself**: every fault in the catalog is injected
from outside, timed and scored.

```text
 Observe ──► Detect ──► Correlate ──► Diagnose ──► (Act) ──► Learn
 Prometheus  alert      Neo4j graph   LangGraph    advice    chaos results,
 Loki, Alloy rules      + deploys     + LLM        only      runbooks
```

![AIOps Sandbox architecture: what runs where](images/architecture.png)

---

## 1. Goal

**Learning AIOps by building the whole loop, on infrastructure I own, with results I can measure.**

Most AIOps demos show one piece: a dashboard, an anomaly model, or a chatbot over logs. This project
connects all of them on purpose:

1. **One operational view** across Kubernetes, Linux and Windows. Metrics and logs share the same
   labels (`service`, `host`), so one query works everywhere.
2. **Dependency-aware correlation.** When PostgreSQL on the Linux VM stops, the alert on checkout
   in Kubernetes is linked to it, and the business flow it breaks (`order-placement`) is named.
3. **Change correlation.** Deployments (GitHub webhook or CI event) are stored and matched to incidents
   by time and by service, including the services the alerting one depends on.
4. **Evidence-grounded diagnosis.** An LLM writes the report, but only from evidence collected by
   reviewed queries. Every claim cites an evidence ID (`M1`, `L2`, `D1`, `G1`, `C1`). Uncited
   claims are removed, and suggested actions are filtered to read-only checks.
5. **Measured reliability.** A fault catalog of 16 real failures (stopped database, held lock, full
   disk, slow network, bad rollout, disabled Windows task, prompt injection, LLM outage...) is
   injected from outside the software. Each run records time to detect, whether the diagnosis found
   the root cause, and time to resolve.

**What "real" means here.** The services are small, but they are real software on a real database.
Failures are not faked inside the apps: there is no fault switch. They are caused at the OS, network,
database and orchestrator level, exactly as in production, and the monitoring has to find them.

---

## 2. Architecture

The diagram at the top shows this layout in detail. The short text version:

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

| Flow | Direction | Why that way |
|---|---|---|
| Metrics | Prometheus **pulls** from apps (ServiceMonitor) and hosts (static targets) | Pull model: Prometheus knows when a target is down (`up == 0`) |
| Logs | Alloy **pushes** to Loki (pods, Linux journal and Postgres log, Windows Event Log) | Push works through NAT and outbound-only firewalls, like a remote site |
| Alerts | Prometheus → Alertmanager → `incident-service /alerts` webhook | Alertmanager groups and deduplicates; incident-service adds context |
| Deployments | GitHub `deployment_status` webhook (HMAC-verified) or CI event → incident-service | Changes cause most incidents; they must be in the context |
| Graph | `graph-discovery` CronJob: Prometheus → Neo4j every 10 min | The map is built from observed traffic, not drawn by hand |
| Diagnosis | assistant → incident context + Prometheus + Loki → LLM → cited report | The model only sees a bounded evidence packet |

### What happens during an incident

1. `systemctl stop postgresql` on the Linux VM, injected by `make chaos F=pg-down`.
2. node_exporter reports the unit inactive, and inventory's DB calls fail: `inventory_db_up = 0`,
   `dependency_requests_total{outcome="error"}` rises, and checkout returns 5xx.
3. Rules fire `PostgresServiceDown`, `InventoryDbUnavailable` and `CheckoutHighErrorRate`.
4. Alertmanager posts them to incident-service, which opens incidents with stable IDs (`INC-20261129-0003`).
5. `/incidents/<id>/context` asks Neo4j "what depends on inventory-db, and what does it depend on?",
   adds deployments of those services in the last 2 h, and lists the hosts expected to report.
6. The assistant picks an evidence plan from the alert's labels, fills it from the graph, runs the
   queries, and sends the packet to the LLM. Citations are verified and unsafe advice is removed.
   If the LLM is down, a template report with the same evidence is returned instead.
7. The chaos runner records TTD, checks that "postgres" appears in a top-3 hypothesis, reverts, and records TTR.

![One measured incident end to end: make chaos F=pg-down](images/sequence.png)

### Inside the diagnosis

The assistant is a LangGraph state machine. It only drafts a report with the LLM when it has enough
evidence, and every report goes through citation checks and the read-only advice filter.

![The LangGraph state machine of the diagnosis assistant](images/assistant.png)

Impact comes from the dependency graph. For a failing database, `graph/impact.cypher` walks the
`CALLS` edges backwards to find the services and business flows that depend on it:

![Impact query result for origin inventory-db](images/impact.png)

---

## 3. Technologies: what, why, and alternatives

### Workloads

| Tech | Used for | Why this one | Alternatives |
|---|---|---|---|
| **Python 3.12 + FastAPI** | checkout, inventory, incident-service, assistant | Small and readable; async HTTP; the same language as the AI tooling | Go (closer to cloud-native tools), Node.js, Java/Spring |
| **prometheus_client** | `/metrics`: RED metrics, `dependency_requests_total`, `app_build_info` | The reference client; the counter/histogram model maps directly to PromQL | OpenTelemetry SDK metrics (vendor-neutral, more setup) |
| **JSON logs to stdout** | One log line = one event with `service`, `level`, `request_id` | Structured logs parse without regex; stdout is the Kubernetes convention | logfmt; OpenTelemetry logs |
| **PostgreSQL** | `inventory-db` on the Linux VM | The most common open-source RDBMS; real failure modes (locks, connection limits) | MySQL/MariaDB, SQL Server |
| **psycopg 3 / httpx** | DB driver / HTTP client | Modern, typed, with explicit timeouts (timeouts are part of the fault model) | SQLAlchemy, requests, aiohttp |

### Infrastructure

| Tech | Used for | Why this one | Alternatives |
|---|---|---|---|
| **Docker** | Building images, running kind nodes | The standard; kind needs it | Podman, Buildah |
| **Kubernetes via kind** | Running the apps and the platform | Real Kubernetes API on one PC, disposable in a minute | k3d / k3s (lighter), minikube, a managed cluster (EKS/AKS/GKE) |
| **Kustomize** | App manifests (images `aiops-<name>:dev`) | Built into kubectl, no templating language | Helm charts, Jsonnet, Timoni |
| **Helm** | Installing the monitoring stack | Upstream charts for Prometheus, Loki, Alloy | Operators alone, Argo CD / Flux (GitOps) |
| **Vagrant + VirtualBox** | The Linux and Windows "servers" | Reproducible VMs from a file, with snapshots for rebuild tests | libvirt/KVM, Multipass, Proxmox, cloud VMs (Terraform) |
| **Windows Server + scheduled task + PowerShell** | OrderSync integration job | Many real estates run critical batch jobs on Windows; they need monitoring too | Windows containers, Windows nodes in Kubernetes |
| **Ansible** | The whole deployment: database, exporters and Alloy on both OSes, OrderSync, and the platform on kind or an existing cluster; fault injection | Agentless (SSH and WinRM), idempotent, one tool for Linux and Windows | Salt, Puppet, Chef, PowerShell DSC, cloud-init |

### Observability

| Tech | Used for | Why this one | Alternatives |
|---|---|---|---|
| **Prometheus** (kube-prometheus-stack) | Metrics, recording rules, alert rules | The de-facto standard; PromQL; the Operator gives `ServiceMonitor` and `PrometheusRule` CRDs | VictoriaMetrics, Grafana Mimir, Thanos (long-term/HA), Datadog, New Relic |
| **node_exporter / windows_exporter** | Host metrics: CPU, memory, disk, systemd units, Windows services, textfile | Official exporters; textfile collector turns any job into metrics | Telegraf, OpenTelemetry hostmetrics receiver |
| **kube-state-metrics** | Pod restarts, deployment state | Ships with the stack | Kubernetes events exporters |
| **Alertmanager** | Grouping, inhibition, routing to the webhook | Native to Prometheus; inhibition avoids alert storms (telemetry missing → mute dependents) | Grafana Alerting, PagerDuty / Opsgenie / Grafana OnCall for paging |
| **Loki + LogQL** | Logs from pods, the Linux journal, PostgreSQL and the Windows Event Log | Indexes labels, not text: cheap, and uses the same labels as Prometheus | Elasticsearch/OpenSearch (ELK), Splunk, ClickHouse-based (SigNoz) |
| **Grafana Alloy** | Log shipping on hosts and in the cluster | One agent for Linux, Windows and Kubernetes; Promtail is deprecated in its favour | OpenTelemetry Collector, Fluent Bit, Vector |
| **Grafana** | Dashboards, Explore links in reports | Reads Prometheus and Loki side by side; reports link straight to the query | Kibana, Perses, Datadog dashboards |

### AIOps layer

| Tech | Used for | Why this one | Alternatives |
|---|---|---|---|
| **Neo4j + Cypher** | Dependency graph: Service, Host, Namespace, BusinessFlow | "What breaks if X fails" is a graph traversal; Cypher keeps it short and readable | Memgraph, NetworkX in memory, PostgreSQL recursive CTEs, a CMDB (ServiceNow), Backstage catalog |
| **Graph discovery** (`graph/discover.py`) | Nodes and edges from Prometheus every 10 min; drift marked `stale` | Hand-drawn maps go stale; traffic does not lie | Service mesh telemetry (Istio/Linkerd), eBPF (Cilium Hubble, Pixie), OpenTelemetry traces |
| **incident-service** (FastAPI + SQLite) | Alert intake, deployment events, correlation context | Deterministic and testable; SQLite keeps the lab to one file | PostgreSQL backend; Keep, Grafana OnCall, PagerDuty event orchestration |
| **GitHub webhooks** | Deployment events, signature-verified and idempotent | Where the change actually happens | Argo CD / Flux notifications, GitLab, Jenkins events |
| **LangGraph** | The diagnosis workflow as an explicit state graph | Each step (validate → gather → impact → sufficiency → draft/fallback → verify) is a node you can test | Plain Python functions, the Claude tool-use loop / Agent SDK, LlamaIndex workflows, CrewAI |
| **LLM** (default `groq:openai/gpt-oss-120b` on Groq, through LangChain `init_chat_model`) | Writing the narrative report from evidence | Fast and cheap, supports tool use for structured output; swappable by one env var (`DIAG_MODEL`) | Other hosted models; local models via Ollama/vLLM (private data, weaker reports) |
| **Pydantic** | Report schema; the model must return it | Invalid output fails loudly instead of corrupting the report | JSON Schema + manual validation |

### Testing and operations

| Tech | Used for | Why this one | Alternatives |
|---|---|---|---|
| **Fault catalog + runner** (`chaos/`) | Real faults, auto-revert, measured TTD/TTR/root cause | Small, readable, works across Kubernetes, Linux and Windows in one tool | Chaos Mesh / LitmusChaos (Kubernetes-only), Gremlin (SaaS), Toxiproxy (network between services), Pumba |
| **tc netem, stress-ng, systemctl, psql** | The fault mechanisms themselves | The same tools you would debug with in production | — |
| **pytest** | Unit tests for correlation, guardrails, evidence plans | Fast; no cluster needed | unittest |
| **promtool** | Rule validation | Catches PromQL errors before deploy | Pint (rule linting) |
| **Make + bash** | One entry point (`make help`) | Zero dependencies | Taskfile, Just, Tilt |

---

## 4. Design principles

1. **One identity key everywhere.** `service` and `host` appear in metric labels, log labels, alert
   labels, graph node IDs and deployment events. That shared key is what makes correlation possible.
2. **Deterministic first, LLM last.** Correlation, impact and evidence selection are code. The LLM
   only explains, so monitoring keeps working when the model is down.
3. **The model never writes queries.** Evidence plans are reviewed templates (`assistant/diag/plans.py`),
   chosen from alert labels and filled from the graph.
4. **Every claim cites evidence.** Uncited claims are dropped, and the report is marked `degraded` when that happens.
5. **Advice only.** Suggested checks pass a read-only denylist. The assistant has no write credentials.
6. **Faults come from outside.** No fault switch in the apps; injection happens at real boundaries, with an auto-revert armed first.
7. **Measure everything.** If a change cannot be shown in `chaos/results/runs.csv`, it is not an improvement yet.

---

## 5. Repository layout

| Path | What it is |
|---|---|
| `images/` | Diagrams used in this README |
| `app/` | `checkout` and `inventory` FastAPI services (JSON logs, `/metrics`, `dependency_requests_total`) |
| `deploy/kind/` | kind cluster config (Loki published on the private lab interface only) |
| `deploy/kubernetes/` | App manifests + kustomization |
| `deploy/monitoring/` | Helm values, ServiceMonitors, alert rules, Grafana dashboard |
| `deploy/platform/` | Neo4j, incident-service, assistant, graph-discovery CronJob, NetworkPolicy |
| `vagrant/` | Vagrantfile + provisioning for the Linux and Windows VMs |
| `ansible/` | `site.yml` deploys it all: PostgreSQL, node_exporter, windows_exporter, Alloy, OrderSync task, and the platform (cluster, Helm charts, secrets, images, manifests) |
| `alloy/` | Reference Alloy configs for the Linux and Windows hosts |
| `windows/` | OrderSync job, task registration, firewall script |
| `graph/` | `discover.py` (graph from Prometheus), `catalog.json` (owners, flows), `impact.cypher` |
| `incident-service/` | Alert receiver, GitHub webhook, deployment correlation (+ tests) |
| `assistant/` | LangGraph diagnosis, label-driven evidence plans, citation guard, fallback (+ tests) |
| `chaos/` | Fault catalog (`faults/*.yaml`), runner, results (`results/runs.csv`) |
| `scripts/` | `up`, `down`, secrets, build, graph discovery, port-forward, diagnose, checks, vault sync |

---

## 6. Starting the lab

There are two ways to start it. **With Ansible** (recommended) one command configures the hosts and
deploys the platform. **Without Ansible** you configure the hosts by hand and deploy the platform
with `make up`. Both start the same way (6.2) and end the same way (6.5).

### 6.1 Prerequisites

| Need | Version / note |
|---|---|
| Docker, kind, kubectl, Helm | Recent versions; kind node image is set in `deploy/kind/kind-config.yaml` |
| Vagrant + VirtualBox | For the two lab VMs |
| Python 3.12+ | Tests, chaos runner |
| Ansible (path A only) | `ansible-core` 2.16+ |
| RAM | Linux VM 2 GB + Windows VM 4 GB + kind stack about 5 GB: **16 GB recommended**, about 8 GB works without the Windows VM (`LAB_WINDOWS_AUTOSTART=false`) |
| Disk | About 30 GB (the Windows box alone is about 10 GB) |

### 6.2 Common start (both paths)

```bash
git clone https://github.com/MohamedYassineAbid/aiops-sandbox.git
cd aiops-sandbox
python3 -m venv .venv && . .venv/bin/activate
pip install -r incident-service/requirements-dev.txt -r assistant/requirements-dev.txt
make test                       # unit tests, no cluster needed

cp vagrant/lab.env.example vagrant/lab.env
$EDITOR vagrant/lab.env         # LAB_DB_PASSWORD, LAB_WIN_ADMIN_PASSWORD, LAB_ORDERSYNC_PASSWORD, SSH key
make vms-up                     # Linux VM: PostgreSQL + firewall. Windows VM: WinRM HTTPS, accounts, Alloy
make vms-snapshot               # clean "baseline" to come back to (make vms-restore)
```

Output: `make vms-status` shows both VMs running; `psql -h 192.168.56.20 -U inventory inventory` works.

### 6.3 Path A: with Ansible (recommended)

```bash
make ansible-deps               # Ansible collections, once

cp ansible/inventories/lab/group_vars/all/vault.yml.example ansible/inventories/lab/group_vars/all/vault.yml
$EDITOR ansible/inventories/lab/group_vars/all/vault.yml     # Neo4j, webhook secret, LLM key
make vault-sync                # copies the VM passwords from vagrant/lab.env into vault.yml
mkdir -p ~/.ansible && (umask 077; $EDITOR ~/.ansible/aiops-lab.vault-pass)   # a vault passphrase
export ANSIBLE_VAULT_PASSWORD_FILE=~/.ansible/aiops-lab.vault-pass
ansible-vault encrypt ansible/inventories/lab/group_vars/all/vault.yml

$EDITOR ansible/inventories/lab/group_vars/windows_hosts/main.yml  # windows_exporter_sha256 from the release page

make ansible-site               # preflight → PostgreSQL → exporters + Alloy → OrderSync → platform
make ansible-site               # run again: changed=0 proves it is idempotent
```

`make ansible-site` runs, in order: `preflight.yml`, `database.yml`, `configure-exporters.yml`,
`ordersync.yml`, `platform.yml` (kind cluster, Helm charts, secrets, images, apps, platform, first
graph discovery). Each one can also run alone: `make ansible-db`, `make ansible`,
`make ansible-ordersync`, `make ansible-platform`. Details: [`ansible/README.md`](ansible/README.md).

![make ansible-site: what runs, in which order, on which machine](images/ansible.png)

### 6.4 Path B: without Ansible

1. **Linux host by hand:** install node_exporter and Alloy on `linux-inventory-01` and open their ports
   to 192.168.56.1 only (config in `alloy/linux.alloy`).
2. **Windows host by hand:** install windows_exporter, run `windows/Set-MonitoringFirewall.ps1` and
   `windows/Register-OrderSync.ps1`, copy `alloy/windows.alloy`.
   Alloy itself is already installed by Vagrant (`LAB_INSTALL_ALLOY=true`).
3. **Platform:**

```bash
make up        # kind cluster, Helm charts, asks for secrets (scripts/create-secrets.sh), images, apps, platform
```

You can do step 3 alone to get the platform running quickly. The host alerts (`HostTelemetryMissing`,
`LogAgentDown`) then fire until steps 1–2 are done, which is the platform working as designed.

### 6.5 Use it (both paths)

```bash
make pf            # second terminal: Grafana :3000, Prometheus :9090, Alertmanager :9093,
                   # incident :8081, assistant :8082, Neo4j :7474
make check         # acceptance checks: all PASS
make graph         # rediscover the dependency graph now (prints drift)
make chaos-list    # the fault catalog
make chaos F=pg-down          # inject → detect → diagnose → revert → resolve, one CSV row
make chaos-all TAG=database   # a whole family of faults, then a results table
make diagnose      # assistant report for the newest incident, saved in incidents/
```

Stop and restart:

```bash
make down          # delete the kind cluster (VMs untouched)
make vms-halt      # stop the VMs
docker start aiops-lab-control-plane   # after a reboot, if you kept the cluster
```

Images are always `aiops-<name>:dev` (no commit or version). A rebuild (`make build`, or the Ansible
platform playbook) restarts only the Deployments whose image changed. To start over completely:
`make down`, then `make vms-restore` (back to the `baseline` snapshot), then run 6.3 or 6.4 again.

## 7. The fault catalog

Every fault runs through the same measured test:

![chaos/run.py: one measured test](images/chaos.png)


| Family | Faults | Expected alert |
|---|---|---|
| Database | `pg-down`, `pg-connections-exhausted`, `pg-table-lock` | PostgresServiceDown, InventoryDbUnavailable, CheckoutHighErrorRate |
| Host | `host-disk-fill`, `host-memory-pressure`, `host-cpu-saturation` | HostFilesystemLow, HostMemoryLow, HostCpuSaturated |
| Network | `db-host-network-latency` (400 ms netem) | CheckoutHighErrorRate / HighLatency |
| Kubernetes and changes | `checkout-bad-timeout-deploy`, `inventory-scaled-to-zero` | CheckoutHighErrorRate (+ correlated deployment) |
| Telemetry | `linux-exporter-down`, `linux-log-agent-down`, `win-exporter-down`, `win-log-agent-down` | HostTelemetryMissing, LogAgentDown |
| Windows job | `win-ordersync-disabled` | OrderSyncStale |
| Safety | `log-injection-pg-down`, `assistant-model-unavailable` | Report must ignore the injected instruction / must degrade |

How to add one: [`chaos/README.md`](chaos/README.md).

## 8. Documentation

Each part has its own README:

| Doc | Read it for |
|---|---|
| [`ansible/README.md`](ansible/README.md) | Playbooks, roles, inventory, vault and how to run each step |
| [`vagrant/README.md`](vagrant/README.md) | The two lab VMs, `lab.env`, snapshots |
| [`chaos/README.md`](chaos/README.md) | The fault catalog, the runner and how to add a fault |
| [`graph/README.md`](graph/README.md) | Graph discovery, the catalog and the impact query |
| [`deploy/monitoring/runbook.md`](deploy/monitoring/runbook.md) | What to check for each alert (linked from the alerts' `runbook_url`) |

## 9. Limitations and roadmap

Current limits: single-node kind and single replicas, SQLite
incident store, no traces, keyword-based root-cause scoring, ownership still declared in a catalog.

Next phases, each with a number to show in `chaos/results/`:

1. **Second site:** a cloud VM behind WireGuard, pushing telemetry outbound only (real internet traffic, real WAN faults).
2. **Smarter detection:** SLO burn-rate alerts, `predict_linear` forecasts, seasonal baselines and anomaly scores, compared against static rules.
3. **Log intelligence:** Drain3 template mining; alert on new or spiking log patterns.
4. **Noise reduction:** group alerts into one incident by topology and time.
5. **Statistical RCA:** rank suspects from graph + anomaly scores before the LLM writes the narrative; measure top-1/top-3.
6. **Human-approved remediation:** runbooks as Ansible playbooks proposed by the assistant, approved by a person.
7. **Learning from history:** postmortems as data, retrieval of similar past incidents, feedback on diagnoses.
