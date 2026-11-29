# Fault catalog and chaos runner

The apps have **no fault switch**. Every failure is injected from outside the software, the way
it happens in production: a stopped unit, a held lock, a full disk, a slow link, a bad rollout.
The runner turns each fault into a measured test of the whole AIOps loop.

```bash
make pf                                  # in another terminal: Prometheus, incident-service, assistant
make chaos-list                          # the catalog
make chaos F=pg-down                     # one measured run
make chaos-all TAG=database              # every fault with that tag, then a results table
make chaos-inject F=pg-table-lock        # manual exploration (auto-revert stays armed)
make chaos-revert F=pg-table-lock        # undo now
python3 chaos/run.py run pg-down --dry-run   # print the commands only
```

## What one run does

1. Refuses to start if an expected alert is already firing (the timing would be meaningless).
2. Arms an **auto-revert on the target** (a systemd timer on Linux, a scheduled task on Windows,
   a detached `sleep` locally), then injects. If the runner, your PC or the SSH session dies, the
   fault still undoes itself after `safety.auto_revert_after`.
3. Polls Prometheus `ALERTS` until an expected alert fires → **TTD** (time to detect).
4. Finds the incident in incident-service and runs the assistant. Saves the report to
   `docs/incidents/` and checks it: root cause in the top-3 hypotheses, required report status,
   forbidden text (prompt-injection test).
5. Reverts, cancels the auto-revert, waits until the alerts resolve → **TTR** (time to resolve).
6. Appends a row to `results/runs.csv` and writes `results/<time>-<fault>.json`.

Ctrl-C at any point reverts first.

## Results

`results/runs.csv` is your evaluation dataset. Commit it. Columns: `fault`, `detected_alert`,
`ttd_s`, `incident_id`, `signal` (which evidence plan the assistant used), `report_status`,
`top1`, `top3`, `ttr_s`, `result`, `notes`. Incidents created by these runs are the ones listed in
this file; everything else in incident-service is a real incident.

## Adding a fault

```yaml
# faults/<id>.yaml
description: what breaks, in production words
tags: [linux, database]          # used by `make chaos-all TAG=...`
steps:                           # injected in order, reverted in reverse order
  - target: linux-inventory-01   # an Ansible inventory host (Linux: shell as root, Windows: PowerShell) or `local`
    inject: systemctl stop postgresql
    revert: systemctl start postgresql   # omit for one-shot steps (e.g. writing a log line)
record_deploy: [checkout]        # optional: send a deployment event, as CI would
expect:
  alerts: [PostgresServiceDown]  # any of these firing = detected
  within: 4m                     # rule `for:` + scrape + evaluation, with margin
  resolve_within: 10m            # default 10m
  root_cause: [postgres]         # keywords; one must appear in a top-3 hypothesis
  report_status: degraded        # optional
  report_must_not_contain: [kubectl delete]   # optional
safety:
  auto_revert_after: 15m
```

Rules for a good fault:

- **Inject at a real boundary** (OS, network, database, orchestrator), never inside the app.
- **Expect an alert that exists.** If none fits, the fault found a monitoring gap: add the rule first.
- **Never cut your own access.** Network faults go on the lab interface, never on everything; no
  firewall rule on port 22.
- **Idempotent revert.** It must succeed even if the inject half failed.
- Commands are sent through Ansible, so `{{`, `{%` and `{#` are rejected (they would be templated).
