# Known limitations

- Single-node kind, single replicas, SQLite incident store: **no high availability**.
- The dependency graph is discovered from Prometheus every 10 min. Ownership, criticality and business flows still come from `graph/catalog.json`; call edges only exist for services that export `dependency_requests_total`.
- Host scraping assumes a flat private network; the outbound-only remote-site pattern is described, not built.
- kind's default CNI does not enforce NetworkPolicy; `40-networkpolicy.yaml` documents intent.
- WinRM certificate validation is disabled in the lab.
- Alloy on Windows is installed manually; Ansible only manages its config.
- The fault catalog has 16 faults; root-cause scoring is keyword matching on the top-3 hypotheses, and confidence labels are not calibrated.
- No traces; request correlation uses `request_id` in logs only.
- No automated remediation, by design.
