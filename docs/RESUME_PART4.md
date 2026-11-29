# Resume at Part 4 (after the "no demo" changes)

You stopped at **Part 4: Kubernetes with kind**. Since then the repo changed: the apps lost their
fault switch, faults moved to `chaos/`, the graph is discovered instead of seeded, and the
assistant's evidence plans are generic. This page tells you what to do now and what is different in
each remaining part of [`LEARNING_PATH.md`](LEARNING_PATH.md).

State when this was written: `linux-inventory-01` running with PostgreSQL reachable on
192.168.56.20:5432; kind cluster `aiops-lab` up with an empty `aiops-demo` namespace;
`win-integration-01` not created; images `aiops-checkout:dev` / `aiops-inventory:dev` built from the
**old** code.

---

## Step 0: Save a baseline (5 min)

Nothing is committed yet. `.gitignore` now keeps `vagrant/lab.env` (your passwords), `.vagrant/` and
`.venv/` out of Git.

```bash
git status --short --ignored | grep lab.env     # must show "!! vagrant/lab.env"
git add -A && git commit -m "baseline: real faults, discovered graph, generic plans"
git tag part-3
```

## Part 4, done with the new code (2–3 h)

### 4.1 Rebuild the two app images

Your images still contain `/admin/fault`. Rebuild them from the current code:

```bash
docker build -t aiops-checkout:dev  app/checkout
docker build -t aiops-inventory:dev app/inventory
kind load docker-image aiops-checkout:dev aiops-inventory:dev --name aiops-lab
```

(`make build` does the same for all four images and pins the tag to the git SHA. Use it from Part 12 on.)

### 4.2 Create the database secret

The namespace already exists, so skip `kubectl create ns`. Read the password from `lab.env` without
printing it:

```bash
set -a; source vagrant/lab.env; set +a
kubectl -n aiops-demo create secret generic inventory-db \
  --from-literal=DB_DSN="postgresql://inventory:${LAB_DB_PASSWORD}@192.168.56.20:5432/inventory"
unset LAB_DB_PASSWORD
```

### 4.3 Deploy and watch

```bash
kubectl apply -k deploy/kubernetes/
kubectl -n aiops-demo get pods -w                    # Ctrl-C when all are Running and 1/1 Ready
kubectl -n aiops-demo logs deploy/inventory --tail=5 # "reserved" lines
kubectl -n aiops-demo logs deploy/checkout  --tail=5 # "order placed" lines
```

### 4.4 Prove the data reaches the VM (the "Done when")

```bash
cd vagrant
vagrant ssh linux-inventory-01 -c "sudo -u postgres psql -d inventory -Atc 'select qty from stock'"
sleep 10
vagrant ssh linux-inventory-01 -c "sudo -u postgres psql -d inventory -Atc 'select qty from stock'"   # lower
cd ..
```

### 4.5 Look at the new metric

```bash
kubectl -n aiops-demo port-forward deploy/inventory 8001:8000 &
curl -s localhost:8001/metrics | grep dependency_requests_total
kill %1
```

`dependency_requests_total{dependency="inventory-db",outcome="ok"}` is new. In Part 11 it is what
creates the `inventory -CALLS-> inventory-db` edge in the graph.

### 4.6 Break it (replaces the old fault-switch exercises)

1. `kubectl -n aiops-demo delete pod -l app=checkout`: the Deployment recreates the Pods.
2. Change the readiness path to `/nope` and apply: Pods run but are never Ready. Why does the Service send them no traffic? Revert.
3. **Stop the database from outside:**
   `cd vagrant && vagrant ssh linux-inventory-01 -c 'sudo systemctl stop postgresql'`.
   Inventory logs `database unavailable` (outcome `error`), yet **no Pod restarts**. Start it again.
4. **Lock a table (new):** in one terminal
   `vagrant ssh linux-inventory-01 -c "sudo -u postgres psql -d inventory -c 'BEGIN; LOCK TABLE stock; SELECT pg_sleep(60);'"`.
   Inventory now logs `database query timed out` (outcome `timeout`), not "unavailable". The DB is up but
   blocked, and `statement_timeout` (2 s) turns that into a fast, distinct error. Checkout returns 504
   because its own 1 s timeout fires first.
5. `kubectl -n aiops-demo scale deploy/inventory --replicas=0`: checkout returns 502
   (`outcome="error"`). Scale back to 2.

**Check yourself** (add to the old list): what is the difference between "DB unreachable" and "DB
slow" in the logs and the metrics, and why does that matter for diagnosis?

```bash
git add -A && git commit -m "part 4: apps in kind, DB on the VM" && git tag part-4
```

Write your notes in `docs/notes.md`.

---

## What is different in the remaining parts

| Part | Follow LEARNING_PATH, but note |
|---|---|
| **5 Prometheus** | Recording rules now aggregate `by (namespace, service)`, so `namespace` reaches the alert; the assistant uses it to pick its plan. New rules: `HostMemoryLow`, `HostCpuSaturated`. "Break it" uses `scale --replicas=0` instead of the fault switch. Validate rules before applying (see below). |
| **6 Grafana** | Unchanged. |
| **7 Loki/Alloy** | Unchanged. Remember the Postgres log stream carries `service="inventory-db"`; the plans query it. |
| **8 Linux host** | Two new host alerts. Once the exporters run, try your first real fault: `python3 chaos/run.py inject host-cpu-saturation`, watch `HostCpuSaturated` go pending → firing, then `python3 chaos/run.py revert host-cpu-saturation`. The runner uses the Ansible inventory, so SSH to `labadmin` must work. |
| **9 Windows** | Create the VM first: `cd vagrant && vagrant up win-integration-01`. No `fault.flag` any more: break it with `Disable-ScheduledTask -TaskName OrderSync` (or `make chaos F=win-ordersync-disabled` later). |
| **10 Ansible** | Unchanged. The same inventory is reused by `chaos/run.py`. |
| **11 Neo4j** | **Changed most.** TYPE `graph/discover.py` instead of `seed.cypher`; COPY `graph/catalog.json`. Run it locally with `make pf` up: `NEO4J_AUTH=neo4j/<pw> python3 graph/discover.py` (or `./scripts/discover-graph.sh --local`). Exercise below. |
| **12 Incident service** | `/context` now also returns `dependencies` and `dependency_hosts`, and deployments of dependencies are correlated too (a bad inventory deploy shows up on a checkout incident). |
| **13 Assistant** | `plans.py` is label-driven. Read `assistant/tests/test_plans.py` first. Exercise below. |
| **14 End to end** | `make up` includes the discovery CronJob. Replace the old scenario loop with `make chaos-all TAG=linux`, then `TAG=kubernetes`, `TAG=windows`. |
| **15 Docs** | Build `docs/demo-results.md` and `docs/assistant-eval.md` from `chaos/results/runs.csv`. |

### Part 5 extra: validate rules with promtool

```bash
mkdir -p /tmp/rules && python3 -c "
import yaml
for f in ['rules-app','rules-hosts']:
    d = yaml.safe_load(open(f'deploy/monitoring/{f}.yaml'))
    yaml.safe_dump({'groups': d['spec']['groups']}, open(f'/tmp/rules/{f}.yml', 'w'))"
docker run --rm -v /tmp/rules:/r:ro --entrypoint promtool prom/prometheus check rules /r/rules-app.yml /r/rules-hosts.yml
```

### Part 11 extra: watch drift happen

```bash
./scripts/discover-graph.sh --local         # first run: everything is "new"
kubectl -n aiops-demo scale deploy/inventory --replicas=0
sleep 180
CALL_WINDOW=2m NEO4J_AUTH=neo4j/<pw> python3 graph/discover.py   # inventory -CALLS-> inventory-db is now stale
kubectl -n aiops-demo scale deploy/inventory --replicas=2
```

**Check yourself:** why does discovery refuse to write when Prometheus returns nothing? (Think about
what "not observed" would do to every node.) What can be discovered, and what must stay in `catalog.json`?

### Part 13 extra: add evidence to an alert without touching Python

Add `evidence_metric: '<a PromQL query>'` to an alert's annotations in `deploy/monitoring/rules-*.yaml`,
apply the rule, trigger the alert, and check that the query appears first in the report's evidence
(`M1`). Then explain why the model is still not allowed to write queries itself.

---

## Order of work from here

1. Part 4 (above) → tag `part-4`
2. Parts 5–7: monitoring in the cluster
3. Part 8 + first chaos inject on Linux
4. Part 9 (create the Windows VM) → Part 10 (Ansible)
5. Part 11 (discovery) → 12 (incidents) → 13 (assistant)
6. Part 14: `make chaos-all`, a results CSV with a row per fault
7. Part 15: write up the numbers
