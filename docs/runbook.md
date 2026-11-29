# Runbook

## CheckoutHighErrorRate
Meaning: > 5 % of checkout requests fail for 2 minutes; customers cannot reliably place orders.
1. Dashboard "Order placement": is inventory's error ratio also up? Is `inventory_db_up` 0?
2. Dependency outcome panel: `error` → inventory failing; `timeout` → latency or a too-short timeout (check recent checkout config).
3. Loki: `{namespace="aiops-demo", level="error"}` for the window; pick one `request_id` and follow it with `| json | request_id="…"`.
4. Incident context / assistant report: deployments of affected services in the last 2 h.
5. If inventory-db is involved: check PostgresServiceDown and coverage of linux-inventory-01.
Escalate: commerce on-call. Do not roll back without the service owner's decision.

## CheckoutHighLatency
1. Compare p95 with error ratio and traffic. 2. Dependency outcomes (`timeout`?). 3. Inventory latency and DB host CPU.

## InventoryDbUnavailable
1. `node_systemd_unit_state{name=~"postgresql@.*"}` on linux-inventory-01. 2. Is the host reporting (`up{host="linux-inventory-01"}`)?
3. Postgres logs: `{service="inventory-db"}`. "too many clients" → connection exhaustion:
   `select usename, state, count(*) from pg_stat_activity group by 1, 2`. 4. From a pod: can it reach 192.168.56.20:5432?
5. Inventory logs "database query timed out" (not "unavailable") → the DB is up but slow or locked:
   `select pid, mode, granted, query from pg_locks join pg_stat_activity using (pid) where not granted or mode like '%Exclusive%'`.

## PostgresServiceDown
1. On the host (read-only): `systemctl status postgresql@16-main`, `journalctl -u postgresql@16-main --since -15m`.
2. Who stopped it? (auth log / change records). Starting it is an owner decision.

## HostTelemetryMissing
State is **unknown**, not down.
1. Do logs from the host still arrive in Loki? Yes → exporter/network/firewall problem. No → host or network down.
2. `systemctl status node_exporter` / `Get-Service windows_exporter`. 3. Firewall rule for 192.168.56.1.

## OrderSyncStale
1. Loki: `{host="win-integration-01", event_source="OrderSync"}`: Event ID 1001 lines carry the error.
2. `Get-ScheduledTask OrderSync | Get-ScheduledTaskInfo` (last run result). 3. Is the task enabled? `(Get-ScheduledTask OrderSync).State`


## HostFilesystemLow
1. `df -h` and `du -xh / --max-depth=2 | sort -h | tail` (read-only). 2. Recent large files: `find / -xdev -size +1G -mmin -120`.
3. If PostgreSQL's volume: check WAL growth before deleting anything. Cleaning up is an owner decision.

## HostMemoryLow
1. `ps aux --sort=-rss | head` (who holds the memory?). 2. `journalctl -k --since -30m | grep -i oom` (kills already?).
3. PostgreSQL is the main tenant: check whether its shared buffers or a client process grew.

## HostCpuSaturated
1. `top -b -n1 | head -20`. 2. Does checkout latency rise at the same time (DB host saturation)? 3. New cron/job/process?
