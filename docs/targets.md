# Target inventory: "what should be reporting?"

| id | type | os | site | env | owner | role | metrics path | logs path | expected alerts |
|---|---|---|---|---|---|---|---|---|---|
| `kind-aiops-lab` | k8s cluster | linux | onprem | lab | platform | demo + monitoring | kube-state-metrics, kubelet | — | chart defaults |
| `checkout` | service (k8s) | linux | onprem | lab | commerce | customer entry point | ServiceMonitor `/metrics` | Alloy (pod logs) | CheckoutHighErrorRate, CheckoutHighLatency, CheckoutNoTraffic |
| `inventory` | service (k8s) | linux | onprem | lab | commerce | stock reservation | ServiceMonitor `/metrics` | Alloy (pod logs) | InventoryDbUnavailable |
| `inventory-db` | service (host) | linux | onprem | lab | data | PostgreSQL | node_exporter systemd collector | Alloy journal + pg log | PostgresServiceDown |
| `linux-inventory-01` | host | linux | onprem | lab | platform | DB host | node_exporter :9100, Alloy :12345 | Alloy journal | HostTelemetryMissing, LogAgentDown, HostFilesystemLow |
| `order-sync` | job (host) | windows | onprem | lab | integrations | scheduled sync | textfile collector | Event Log (source OrderSync) | OrderSyncStale, OrderSyncNeverReported |
| `win-integration-01` | host | windows | onprem | lab | platform | integration host | windows_exporter :9182, Alloy :12345 | Alloy Event Logs | HostTelemetryMissing, LogAgentDown, WindowsServiceNotRunning |

Real IP addresses live in `ansible/inventories/lab/hosts.ini` and the Prometheus values file.
Do not publish them if your repository is public and the addresses are not lab-only.
