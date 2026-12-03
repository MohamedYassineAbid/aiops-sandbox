# Design decisions

| # | Decision | Reason |
|---|---|---|
| D1 | checkout + inventory run in kind; the inventory **database** runs on the standalone Linux VM. | A real cross-boundary dependency: host failures become application symptoms. |
| D2 | Windows is a **standalone host** running the OrderSync job, not a Kubernetes node. | Proves Windows monitoring without a mixed-OS cluster. Windows workers = stretch goal. |
| D3 | Prometheus **pulls** host metrics over the private network; Alloy on hosts **pushes** logs. | Simplest lab pattern; push is the same pattern as an outbound-only remote site. |
| D4 | Loki is published via a kind port mapping bound only to 192.168.56.1. | No 0.0.0.0 exposure. |
| D5 | incident-service uses SQLite (one replica). | Minimal dependencies; plain SQL makes a move to PostgreSQL easy. |
| D6 | Correlation is deterministic; the LLM only writes the report from a bounded packet. | Reproducible, testable; monitoring works without the LLM. |
| D7 | Remediation is advice only; suggested checks pass a read-only denylist. | Safety. No write credentials in the assistant path. |
| D8 | **Ansible deploys everything** (`playbooks/site.yml`): database, agents, OrderSync, and the platform itself. `make up` stays as a shell shortcut for the lab. | One reproducible path from empty machines to a running platform, which is what a client install needs. |
| D9 | **Platform runtime is a variable** (`platform_runtime`): `kind` for the lab, `existing` for any conformant cluster (managed Kubernetes on OVH, k3s on-prem) reached through `kube_context`, with images pushed to `image_registry`. Same Helm values and manifests in both. | The lab must not lock the design to kind. Not chosen: Docker Compose on VMs (would duplicate every manifest and lose CronJobs, NetworkPolicy, ServiceMonitors). Open for `existing`: how hosts reach Loki (here a kind NodePort; elsewhere an Ingress or LoadBalancer with TLS), storage classes for Neo4j and the incident DB. |
| D10 | Images are always `aiops-<name>:dev`, with no commit or version baked in. Build tools restart a Deployment when its image content changes. | Simple local lab; change correlation uses deployment events (webhook / `simulate-deploy.sh`), not image tags. Production would tag with the git SHA. |

## Assumptions (update if your lab differs)

- Workstation lab IP `192.168.56.1`; Linux VM `192.168.56.20`; Windows host `192.168.56.30`.
- Pods reach the VMs through Docker NAT on the workstation, so hosts see `192.168.56.1` as source.
- Plain HTTP inside the isolated lab network; TLS + auth required anywhere else (see `security.md`).

Add a row here every time you make a non-obvious choice.
