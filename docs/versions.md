# Pinned versions (fill in what you actually tested)

| Component | Version | Where it is set |
|---|---|---|
| kind | | installed tool |
| kindest/node | v1.32.0 (example) | deploy/kind/kind-config.yaml |
| kube-prometheus-stack chart | | scripts/versions.env `KPS_VERSION` |
| Loki chart | | scripts/versions.env `LOKI_VERSION` |
| Alloy chart | | scripts/versions.env `ALLOY_VERSION` |
| Alloy (hosts) | | apt / Windows installer |
| node_exporter | 1.8.2 (example) | ansible group_vars/linux_hosts |
| windows_exporter | 0.30.0 (example) | ansible group_vars/windows_hosts |
| PostgreSQL | | Ubuntu package |
| Neo4j image | 5-community → pin exact | deploy/platform/10-neo4j.yaml |
| Python images | 3.12-slim | Dockerfiles |
| LLM model | anthropic:claude-sonnet-5-5 (default) | deploy/platform/30-assistant.yaml `DIAG_MODEL` |
