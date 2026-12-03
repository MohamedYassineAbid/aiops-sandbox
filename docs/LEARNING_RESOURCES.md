# Learning resources for every part of the lab

Grouped in the same order as `docs/LEARNING_PATH.md`. For each topic: **official docs** (the
reference), **hands-on** (courses, sandboxes), **YouTube** (channel + what to search for there), and
**books** where one is worth it. All links were checked on 2026-11-26.

> How to use YouTube here: open the channel and search inside it for the phrase in quotes.
> Video titles change; the channels and topics don't. Prefer one long structured course over many short clips.

---

## YouTube channels: the short list

| Channel | Best for in this project |
|---|---|
| [TechWorld with Nana](https://www.youtube.com/@TechWorldwithNana) | Docker, Kubernetes, Helm, Prometheus, Ansible. Clear beginner-friendly full courses |
| [KodeKloud](https://www.youtube.com/@KodeKloud) | Kubernetes, Ansible, Linux, DevOps labs (free videos + paid hands-on labs) |
| [Anton Putra](https://www.youtube.com/@AntonPutra) | Prometheus, Grafana, Loki, Kubernetes monitoring, real configs, performance comparisons |
| [Grafana](https://www.youtube.com/@Grafana) | Official: Grafana, Loki, **Alloy**, LogQL, dashboards, GrafanaCON talks |
| [PromLabs](https://www.youtube.com/@PromLabs) | Julius Volz (Prometheus co-founder): PromQL, Prometheus internals |
| [That DevOps Guy / Marcel Dempers](https://www.youtube.com/@MarcelDempers) | Kubernetes, Prometheus, Fluentd/Loki, practical walkthroughs |
| [Jeff Geerling](https://www.youtube.com/@JeffGeerling) | **"Ansible 101"** series (the classic Ansible course) |
| [Learn Linux TV](https://www.youtube.com/@LearnLinuxTV) | Linux administration, systemd, ufw, SSH, Ansible |
| [CNCF](https://www.youtube.com/@cncf) | KubeCon talks: Prometheus, OpenTelemetry, observability at scale |
| [Neo4j](https://www.youtube.com/@neo4j) | Graph modelling, Cypher, GraphRAG / knowledge graphs |
| [LangChain](https://www.youtube.com/@LangChain) | **LangGraph** tutorials, agents, structured output, evaluation |
| [Anthropic](https://www.youtube.com/@anthropic-ai) | Building with Claude, prompt engineering, agents |
| [freeCodeCamp](https://www.youtube.com/@freecodecamp) | Long free courses: Python, FastAPI, Kubernetes, Docker, SQL |
| [Corey Schafer](https://www.youtube.com/@coreyms) | Python fundamentals, logging, testing |
| [ArjanCodes](https://www.youtube.com/@ArjanCodes) | Clean Python design, Pydantic, testing |
| [DevOps Toolkit (Viktor Farcic)](https://www.youtube.com/@DevOpsToolkit) | Opinionated reviews of Kubernetes / observability tools |
| [John Savill's Technical Training](https://www.youtube.com/@NTFAQGuy) | Windows Server, PowerShell, networking fundamentals |
| [NetworkChuck](https://www.youtube.com/@NetworkChuck) | Beginner-friendly networking, Linux, virtualization |
| [ByteByteGo](https://www.youtube.com/@ByteByteGo) / [IBM Technology](https://www.youtube.com/@IBMTechnology) | 5–10 min concept explainers (webhooks, observability, graph DBs, LLM agents) |
| [Fireship](https://www.youtube.com/@Fireship) | "X in 100 seconds": fast overview before a deep dive |

---

## Part 1: Python microservices (FastAPI, structured logs, Prometheus metrics)

- Docs: [FastAPI tutorial](https://fastapi.tiangolo.com/tutorial/) (read: First Steps, Path/Body, Middleware) ·
  [Prometheus Python client](https://prometheus.github.io/client_python/) · [HTTPX](https://www.python-httpx.org/) ·
  [Psycopg 3](https://www.psycopg.org/psycopg3/docs/)
- Concepts: [Metric naming](https://prometheus.io/docs/practices/naming/) ·
  [Instrumentation best practices](https://prometheus.io/docs/practices/instrumentation/) ·
  [Histograms and summaries](https://prometheus.io/docs/practices/histograms/)
- YouTube: freeCodeCamp → "FastAPI course" · Corey Schafer → "Python logging" · ArjanCodes → "FastAPI" ·
  Anton Putra → "Prometheus custom metrics"
- Key ideas to be able to explain: counter vs gauge vs histogram, label cardinality, why `/health` does not check dependencies.

## Part 2: Docker

- Docs: [Docker get started](https://docs.docker.com/get-started/) ·
  [Dockerfile best practices](https://docs.docker.com/build/building/best-practices/) (non-root user, small base, layer caching)
- YouTube: TechWorld with Nana → "Docker tutorial for beginners" · Fireship → "Docker in 100 seconds"
- Hands-on: [Killercoda](https://killercoda.com/) (free browser labs for Docker/Kubernetes/Linux)

## Part 3: VMs (Vagrant, VirtualBox, Linux admin, PostgreSQL)

- Docs: [Vagrant getting started](https://developer.hashicorp.com/vagrant/tutorials/getting-started) ·
  [Vagrantfile](https://developer.hashicorp.com/vagrant/docs/vagrantfile) ·
  [Shell provisioner](https://developer.hashicorp.com/vagrant/docs/provisioning/shell) ·
  [VirtualBox manual](https://www.virtualbox.org/manual/) (chapter "Virtual networking": NAT vs host-only)
- Linux: [systemd.service](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html) ·
  [journalctl](https://www.freedesktop.org/software/systemd/man/latest/journalctl.html) ·
  [Ubuntu firewall (ufw)](https://ubuntu.com/server/docs/firewalls)
- PostgreSQL: [Tutorial](https://www.postgresql.org/docs/current/tutorial.html) ·
  [pg_hba.conf](https://www.postgresql.org/docs/current/auth-pg-hba-conf.html)
- YouTube: Learn Linux TV → "systemd", "UFW", "SSH keys" · NetworkChuck → "virtual machines", "subnetting" ·
  freeCodeCamp → "PostgreSQL course"

## Part 4: Kubernetes with kind (+ kustomize, secrets, probes)

- Docs: [Kubernetes basics](https://kubernetes.io/docs/tutorials/kubernetes-basics/) ·
  [Pods](https://kubernetes.io/docs/concepts/workloads/pods/) ·
  [Liveness/readiness/startup probes](https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/) ·
  [Secrets](https://kubernetes.io/docs/concepts/configuration/secret/) ·
  [Kustomize](https://kubernetes.io/docs/tasks/manage-kubernetes-objects/kustomization/) ·
  [NetworkPolicies](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- kind: [Quick start](https://kind.sigs.k8s.io/docs/user/quick-start/) · [Configuration (extraPortMappings)](https://kind.sigs.k8s.io/docs/user/configuration/)
- Helm: [Quickstart](https://helm.sh/docs/intro/quickstart/)
- YouTube: TechWorld with Nana → "Kubernetes tutorial for beginners" (full course) and "Helm explained" ·
  KodeKloud → "Kubernetes for beginners" · Marcel Dempers → "Kubernetes probes"
- Deeper (optional): [Kubernetes the Hard Way](https://github.com/kelseyhightower/kubernetes-the-hard-way)
- Book: *Kubernetes: Up & Running* (Burns, Beda, Hightower, Evenson)

## Part 5: Prometheus, PromQL, alerting, Alertmanager

- Docs: [Overview](https://prometheus.io/docs/introduction/overview/) ·
  [PromQL basics](https://prometheus.io/docs/prometheus/latest/querying/basics/) ·
  [Recording rules](https://prometheus.io/docs/prometheus/latest/configuration/recording_rules/) ·
  [Alerting rules](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/) ·
  [Alerting best practices](https://prometheus.io/docs/practices/alerting/) ·
  [Alertmanager](https://prometheus.io/docs/alerting/latest/alertmanager/) ·
  [Alertmanager config (routes, inhibition, webhook)](https://prometheus.io/docs/alerting/latest/configuration/)
- Operator & chart: [Prometheus Operator docs](https://prometheus-operator.dev/) (ServiceMonitor, PrometheusRule) ·
  [kube-prometheus-stack chart](https://github.com/prometheus-community/helm-charts/tree/main/charts/kube-prometheus-stack)
- Hands-on: [PromLabs free training](https://training.promlabs.com/) (start with the free PromQL intro) ·
  [PromQL cheat sheet](https://promlabs.com/promql-cheat-sheet/)
- Blog: [Robust Perception](https://www.robustperception.io/blog/) (Brian Brazil; search "rate", "absent", "for clause")
- SRE theory: [Monitoring distributed systems](https://sre.google/sre-book/monitoring-distributed-systems/) (golden signals) ·
  [Alerting on SLOs](https://sre.google/workbook/alerting-on-slos/)
- YouTube: PromLabs → "PromQL" · TechWorld with Nana → "Prometheus monitoring" · Anton Putra → "Prometheus Operator" ·
  CNCF → "PromQL deep dive" (KubeCon talks)
- Book: *Prometheus: Up & Running*, 2nd ed. (Pivotto & Brazil): the best single book for this project

## Part 6: Grafana dashboards

- Docs: [Grafana docs](https://grafana.com/docs/grafana/latest/) (Dashboards, Variables, Provisioning) ·
  [Grafana tutorials](https://grafana.com/tutorials/)
- Hands-on: [play.grafana.org](https://play.grafana.org/): a live Grafana to click around in
- YouTube: Grafana → "Getting started with Grafana", "dashboard variables" · Anton Putra → "Grafana dashboards"

## Part 7: Loki, LogQL, Grafana Alloy (Kubernetes logs)

- Docs: [Loki](https://grafana.com/docs/loki/latest/) · [LogQL](https://grafana.com/docs/loki/latest/query/) ·
  [Label best practices](https://grafana.com/docs/loki/latest/get-started/labels/bp-labels/) (important: low cardinality) ·
  [Monolithic Helm install](https://grafana.com/docs/loki/latest/setup/install/helm/install-monolithic/)
- Alloy: [Docs](https://grafana.com/docs/alloy/latest/) · [Get started (syntax, components)](https://grafana.com/docs/alloy/latest/get-started/) ·
  [Tutorials](https://grafana.com/docs/alloy/latest/tutorials/) ·
  [loki.source.kubernetes](https://grafana.com/docs/alloy/latest/reference/components/loki/loki.source.kubernetes/)
- YouTube: Grafana → "Grafana Alloy", "Loki LogQL" · Anton Putra → "Loki" · Marcel Dempers → "logging in Kubernetes"

## Part 8: Linux host monitoring (node_exporter, journald, PostgreSQL logs)

- Docs: [Node exporter guide](https://prometheus.io/docs/guides/node-exporter/) ·
  [node_exporter README (collectors, systemd)](https://github.com/prometheus/node_exporter) ·
  [loki.source.journal](https://grafana.com/docs/alloy/latest/reference/components/loki/loki.source.journal/)
- YouTube: TechWorld with Nana / Anton Putra → "node exporter" · Learn Linux TV → "journalctl"

## Part 9: Windows host monitoring (windows_exporter, Event Logs, PowerShell, scheduled tasks)

- Docs: [windows_exporter README (collectors, MSI options, textfile)](https://github.com/prometheus-community/windows_exporter) ·
  [Monitor Windows with Alloy](https://grafana.com/docs/alloy/latest/monitor/monitor-windows/) ·
  [loki.source.windowsevent](https://grafana.com/docs/alloy/latest/reference/components/loki/loki.source.windowsevent/)
- Windows: [PowerShell overview](https://learn.microsoft.com/en-us/powershell/scripting/overview) ·
  [Register-ScheduledTask](https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/register-scheduledtask) ·
  [Event Logging](https://learn.microsoft.com/en-us/windows/win32/eventlog/event-logging) ·
  [WinRM](https://learn.microsoft.com/en-us/windows/win32/winrm/portal)
- YouTube: John Savill → "PowerShell master class", "Windows Server" · Grafana → "monitor Windows"

## Part 10: Ansible (Linux + Windows, roles, Vault, idempotency)

- Docs: [Getting started](https://docs.ansible.com/ansible/latest/getting_started/index.html) ·
  [Roles](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_reuse_roles.html) ·
  [Importing playbooks](https://docs.ansible.com/ansible/latest/playbook_guide/playbooks_reuse.html) ·
  [Vault](https://docs.ansible.com/ansible/latest/vault_guide/index.html) ·
  [Windows: using Ansible](https://docs.ansible.com/ansible/latest/os_guide/windows_usage.html) ·
  [Windows: WinRM setup](https://docs.ansible.com/ansible/latest/os_guide/windows_winrm.html) ·
  [PostgreSQL collection](https://docs.ansible.com/ansible/latest/collections/community/postgresql/index.html) ·
  [Kubernetes Helm module](https://docs.ansible.com/ansible/latest/collections/kubernetes/core/helm_module.html)
- YouTube: **Jeff Geerling → "Ansible 101"** (watch episodes 1–6 at least) · TechWorld with Nana → "Ansible full course" ·
  Learn Linux TV → "Getting started with Ansible"
- Book: [*Ansible for DevOps*](https://www.ansiblefordevops.com/) (Jeff Geerling)

## Part 11: Neo4j and Cypher (dependency graph)

- Hands-on: [Neo4j GraphAcademy](https://graphacademy.neo4j.com/) (free, with certificates):
  [Neo4j Fundamentals](https://graphacademy.neo4j.com/courses/neo4j-fundamentals/) →
  [Cypher Fundamentals](https://graphacademy.neo4j.com/courses/cypher-fundamentals/)
- Docs: [Cypher manual](https://neo4j.com/docs/cypher-manual/current/) (MATCH, MERGE, variable-length paths, constraints) ·
  [Python driver](https://neo4j.com/docs/python-manual/current/)
- YouTube: Neo4j → "graph data modeling", "Cypher" · Fireship → "Graph databases" · IBM Technology → "What is a graph database"

## Part 12: Incident service (webhooks, HMAC, idempotency, SQLite, testing)

- GitHub: [Validating webhook deliveries (HMAC-SHA256)](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries) ·
  [Deployments REST API](https://docs.github.com/en/rest/deployments/deployments) ·
  [GitHub Actions](https://docs.github.com/en/actions) · [`gh api`](https://cli.github.com/manual/gh_api)
- Alertmanager webhook payload: [Alertmanager configuration → webhook_config](https://prometheus.io/docs/alerting/latest/configuration/)
- Testing: [pytest getting started](https://docs.pytest.org/en/stable/getting-started.html) ·
  [FastAPI testing](https://fastapi.tiangolo.com/tutorial/testing/) · [SQLite SQL](https://www.sqlite.org/lang.html)
- YouTube: ByteByteGo → "webhooks", "idempotency" · ArjanCodes → "pytest" · Corey Schafer → "unit testing"

## Part 13: LangGraph diagnosis assistant (LLM, structured output, guardrails)

- Course: **[LangChain Academy: Introduction to LangGraph](https://academy.langchain.com/courses/intro-to-langgraph)** (free; do modules 1–3)
- Docs: [LangGraph overview](https://docs.langchain.com/oss/python/langgraph/overview) ·
  [LangGraph quickstart](https://docs.langchain.com/oss/python/langgraph/quickstart) ·
  [Structured output](https://python.langchain.com/docs/how_to/structured_output/) · [Pydantic](https://docs.pydantic.dev/latest/)
- Claude / prompting: [Claude docs](https://docs.claude.com/en/docs/intro) ·
  [Anthropic prompt engineering interactive tutorial](https://github.com/anthropics/prompt-eng-interactive-tutorial) ·
  [Anthropic courses](https://github.com/anthropics/courses)
- Security: [OWASP Top 10 for LLM applications](https://genai.owasp.org/llm-top-10/) (read LLM01 Prompt Injection, LLM06 Excessive Agency)
- YouTube: LangChain → "LangGraph" (quickstart, state, conditional edges) · Anthropic → "building effective agents" ·
  IBM Technology → "What is RAG / AI agents"

## Part 14–15: Operating it end to end, SRE practice, presenting

- [Google SRE book (free)](https://sre.google/sre-book/table-of-contents/), chapters: Monitoring Distributed Systems, Being On-Call, Effective Troubleshooting, Postmortem Culture
- [Postmortem culture (SRE workbook)](https://sre.google/workbook/postmortem-culture/): use it for `docs/sample-incident.md`
- Book: *Observability Engineering* (Majors, Fong-Jones, Miranda)
- YouTube: CNCF → "observability", "incident response" talks · DevOps Toolkit → "observability"

---

## Suggested pace (about 8–10 weeks part-time)

| Week | Learn (resources above) | Build (LEARNING_PATH parts) |
|---|---|---|
| 1 | FastAPI tutorial basics, Prometheus instrumentation pages, Docker get started | Parts 1–2 |
| 2 | Vagrant tutorial, Linux systemd/ufw, PostgreSQL tutorial ch. 1–2 | Part 3 |
| 3 | Nana's Kubernetes course, kind quick start, Helm quickstart | Part 4 |
| 4 | PromLabs PromQL intro, alerting docs, Prometheus Operator | Parts 5–6 |
| 5 | Loki labels + LogQL, Alloy get started | Parts 7–8 |
| 6 | windows_exporter README, PowerShell basics | Part 9 |
| 7 | Ansible 101 (Geerling) ep. 1–6, roles, Vault | Part 10 |
| 8 | GraphAcademy fundamentals + Cypher | Parts 11–12 |
| 9 | LangChain Academy LangGraph, OWASP LLM Top 10 | Part 13 |
| 10 | SRE book chapters | Parts 14–15 |
