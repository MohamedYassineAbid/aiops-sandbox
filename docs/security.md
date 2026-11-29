# Security boundaries

| Area | Lab state | Production expectation |
|---|---|---|
| Exporter ports 9100 / 9182 / 12345 | Bound to private IP; firewall allows only 192.168.56.1 | Same, plus TLS/basic auth via exporter web config, or push-only agents |
| Loki push | HTTP on private interface, no auth | HTTPS + per-tenant auth, `auth_enabled: true` |
| Grafana | Port-forward only; chart-generated admin secret | SSO, RBAC, no shared admin |
| Secrets | Created by `scripts/create-secrets.sh` (never on disk/Git); Ansible Vault | External secret manager, encryption at rest |
| GitHub webhook | HMAC-SHA256 check (`compare_digest`), deployment-status events only, temporary tunnel | Fixed TLS ingress, secret rotation |
| Simulated deploy endpoint | Enabled (`ALLOW_SIMULATED=true`) | Disabled |
| Assistant | Read-only HTTP APIs, no ServiceAccount token, read-only denylist on suggestions, logs wrapped as untrusted data | + review of data sent to the LLM provider, redaction in Alloy, audit log |
| App logs | No secrets/PII by design; Windows Security log not collected | Redaction (`stage.replace`) and retention policy |
| WinRM | HTTPS + NTLM, cert validation **off** (lab only) | Kerberos/cert auth, validated certificates, JEA |
| Fault injection | No endpoint in the apps; `chaos/run.py` injects from outside with Ansible/kubectl and arms a host-side auto-revert | Same, plus a change window |
