# INC-20261126-0003: CheckoutHighErrorRate (status: ok)

> Illustrative example of the expected output for Scenario C. Replace it with a real report from
> `docs/incidents/` once you have run the scenario.

**Summary:** Checkout has returned 5xx for ~7 % of requests since 14:21:40 UTC. Inventory cannot reach its
database, and PostgreSQL on linux-inventory-01 is not active. The order-placement flow is impacted.

## Timeline
- 14:20:55 PostgreSQL unit `postgresql@16-main` becomes inactive on linux-inventory-01 [M3]
- 14:20:58 First "database unavailable" error from inventory [L1]
- 14:21:40 Checkout 5xx ratio exceeds 5 % [M1]; alert firing at 14:23:40

## Observations
- Checkout dependency outcome to inventory changed from `ok` to `error` [M2]
- `inventory_db_up` = 0 since 14:20:58 [M4]
- PostgreSQL log shows a fast shutdown request [L2]
- Host linux-inventory-01 is reporting metrics and logs [C1]; no pod restarts [M5]

## Hypotheses
1. **PostgreSQL was stopped on the host (high).** [M3, L2, M4]
   Verify: `systemctl status postgresql@16-main` and `journalctl -u postgresql@16-main --since "14:15"` (read-only).
2. **Network path from cluster to DB host broken (low).** [C1]
   Verify: contradicted by the host being reachable for scraping; confirm with a TCP check to 5432.

## Impact
checkout → inventory → inventory-db (runs on linux-inventory-01); business flow **order-placement** [G1]

## Deployment assessment
No deployment evidence exists for checkout, inventory or inventory-db in the 2 h before the incident.

## Missing information
- Who or what stopped PostgreSQL (no audit log collected).

## Safe checks
- Review `systemctl status` and the PostgreSQL journal for the stop reason.
- Confirm in Grafana that errors started after the unit state change, not before.
