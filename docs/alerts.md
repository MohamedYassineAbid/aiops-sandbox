# Alert catalogue

The evidence plan is chosen from the alert's labels (`assistant/diag/plans.py`): `namespace` + `service`
→ **service**, `service` only → **hostservice**, `host` → **host** / **host_windows**, `signal: telemetry`
→ **telemetry**. An `evidence_metric` / `evidence_log` annotation adds the alert's own signal first.
Variables are filled from the dependency graph (upstream services, dependencies, their hosts).

| Alert | Fires when | For | Severity | Plan (+ annotated evidence) | Fault that tests it |
|---|---|---|---|---|---|
| CheckoutHighErrorRate | checkout 5xx ratio > 5 % | 2m | page | service | pg-table-lock, checkout-bad-timeout-deploy, inventory-scaled-to-zero, db-host-network-latency |
| CheckoutHighLatency | checkout p95 > 1 s | 5m | ticket | service | db-host-network-latency |
| CheckoutNoTraffic | no checkout metrics/traffic | 5m | ticket | service (the error-rate alert cannot be trusted while this fires) | scale loadgen to 0 |
| InventoryDbUnavailable | `inventory_db_up` = 0 | 1m | page | service + `inventory_db_up` by pod | pg-down, pg-connections-exhausted |
| PostgresServiceDown | PostgreSQL unit not active | 1m | page | hostservice + `{service="inventory-db"}` logs | pg-down, log-injection-pg-down |
| HostTelemetryMissing | host exporter `up == 0` | 3m | ticket | telemetry (are logs still arriving?) | linux-exporter-down, win-exporter-down |
| HostTargetAbsent | inventoried host has no scrape target | 5m | ticket | host | remove a target from the Helm values |
| LogAgentDown | Alloy on a host unreachable | 5m | ticket | telemetry | linux-log-agent-down, win-log-agent-down |
| HostFilesystemLow | < 10 % free | 10m | ticket | host | host-disk-fill |
| HostMemoryLow | < 10 % memory available | 5m | ticket | host + major page faults | host-memory-pressure |
| HostCpuSaturated | CPU busy > 90 % | 5m | ticket | host + load average | host-cpu-saturation |
| OrderSyncStale | no successful sync for 15 min | 0m | ticket | hostservice + last outcome + OrderSync events | win-ordersync-disabled |
| OrderSyncNeverReported | no OrderSync metrics at all | 15m | ticket | hostservice | — |
| WindowsServiceNotRunning | Alloy / Task Scheduler not running | 2m | ticket | host_windows | win-log-agent-down |

Every alert carries `service` or `host` (the shared identity key) so the incident service can
query the graph and deployments.
