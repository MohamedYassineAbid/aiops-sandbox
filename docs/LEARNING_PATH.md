# Learning path: rebuild the lab part by part, and understand every file

This guide is for **learning**, not just running. You rebuild the project in **your own folder**, one
part at a time, adding only the files that part needs. Every part has:

- **Goal**: what works at the end.
- **Learn first**: the matching section in `docs/LEARNING_RESOURCES.md`.
- **Files**: what to **COPY** (boilerplate, low learning value) and what to **TYPE** yourself (the parts that teach you something).
- **Read the code**: the lines that matter and why.
- **Do**: the commands.
- **Break it**: experiments. You learn the most here.
- **Check yourself**: questions you should be able to answer without notes.
- **Done when**: the exit criteria.

The parts are ordered so each one only depends on the ones before it.

---

## How to work

### Your folder

```bash
REPO="$HOME/Documents/Aiops"                                     # this repo = the reference
mkdir -p ~/aiops-learn && cd ~/aiops-learn && git init           # your own build
```

Keep the **same relative paths** as the repo (`app/checkout/main.py`, `deploy/...`). Later parts
then work without edits.

### Getting a part's files

```bash
"$REPO/scripts/learn-copy.sh" 1 ~/aiops-learn --list         # see what part 1 needs
"$REPO/scripts/learn-copy.sh" 1 ~/aiops-learn --reference    # copy COPY files; TYPE files → _reference/part-01/
"$REPO/scripts/learn-copy.sh" 1 ~/aiops-learn                # or copy everything (faster, less learning)
```

With `--reference`, write the TYPE files yourself at their normal path, then compare:
`diff -u _reference/part-01/app/checkout/main.py app/checkout/main.py`.
Existing files are never overwritten, so it is safe to re-run.

**"TYPE yourself" does not mean copy letter by letter.** Write it from your understanding with the
reference open next to you. Rename things, add comments in your own words, leave things out and see what breaks.

### After each part

```bash
git add -A && git commit -m "part N: <what works>" && git tag part-N
```

Write 5–10 lines in `docs/notes.md` (your file): what you learned, what surprised you, what broke.
Those notes become your interview answers.

### The one idea that ties everything together

Every signal carries the **same identity key**: `service` (checkout, inventory, inventory-db, order-sync)
or `host` (linux-inventory-01, win-integration-01). It appears in Prometheus labels, Loki labels, alert
labels, Neo4j node ids and deployment events. Watch for it in every part. That shared key is what makes
the correlation and the AI diagnosis possible.

---

## Part 1: Two Python microservices (2–3 h)

**Goal:** checkout calls inventory on your laptop; both expose `/health`, `/metrics` and JSON logs.
**Learn first:** Resources → Part 1.

| File | How | What it is |
|---|---|---|
| `app/checkout/main.py` | TYPE | customer entry point; calls inventory; counts dependency outcomes |
| `app/inventory/main.py` | TYPE | reserves stock in PostgreSQL; `dependency_requests_total` for the DB call; no fault switch |
| `app/*/requirements.txt` | COPY | pinned dependencies |

**Read the code:**
- `JsonFormatter`: one JSON object per log line with `ts`, `level`, `service`, `msg` plus extra fields.
  Why JSON: Loki/Alloy can parse fields later (Part 7) without regex.
- `Counter("http_requests_total", ..., ["route","method","status_class"])`: labels are **bounded**.
  `status_class="5xx"` instead of `status="503"` keeps the series count small, and there is no `request_id` label (that would be unbounded).
- There is **no `service` label** on the metrics. Kubernetes adds it later (Part 5). Remember this; it surprises everyone.
- `metrics_mw` middleware: uses the route **template** (`request.scope["route"].path`), never the raw URL.
- checkout `health()` deliberately ignores inventory: a dependency outage must not get checkout restarted.
- checkout catches `TimeoutException` separately → `outcome="timeout"`. That label is later the clue that separates "inventory broken" from "checkout timeout too short".
- inventory has **no** fault switch: failures come from outside (stop PostgreSQL, lock a table, add latency), as in production. `statement_timeout` turns a locked table into a fast, distinct error (`outcome="timeout"`).

**Do:**
```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r app/checkout/requirements.txt -r app/inventory/requirements.txt
uvicorn --app-dir app/inventory main:app --port 8001 &               # no DB yet
INVENTORY_URL=http://localhost:8001 uvicorn --app-dir app/checkout main:app --port 8000 &
curl -s -X POST localhost:8000/checkout; echo
curl -s localhost:8000/metrics | grep -E '^(http_requests_total|dependency_requests_total)'
kill %1; sleep 1; curl -s -X POST localhost:8000/checkout; echo     # inventory gone: 502, outcome="error"
kill %2
```

**Break it:**
1. Stop inventory and call checkout: which `outcome` label increases? Which HTTP code comes back?
2. Start inventory with `sleep` in front of a slow DB (or set `INVENTORY_TIMEOUT_SECONDS=0.001` on checkout): confirm `outcome="timeout"` and a 504.
3. Add a `user_id` label to a counter, send 1000 requests with random ids, and look at `/metrics`. That is cardinality explosion. Then remove it.

**Check yourself:** Counter vs gauge vs histogram, with one example of each from this code? Why does
`http_request_duration_seconds` have buckets? Why must `/health` not call inventory?

**Done when:** you can draw the request path and name every metric each service exposes.

---

## Part 2: Containers (1–2 h)

**Goal:** both services plus a PostgreSQL container talk over a Docker network.
**Learn first:** Resources → Part 2.

| File | How | What it is |
|---|---|---|
| `app/checkout/Dockerfile` | TYPE | small image, non-root user |
| `app/inventory/Dockerfile` | COPY | same pattern |

**Read the code:** `USER 10001` (never run as root) · no version or commit is baked into the image: every
image is `aiops-<name>:dev`, and `app_build_info` reports `version="dev"`. The metric still matters: graph
discovery uses it to find the Kubernetes services. Deployments are tracked by deployment events (Part 12), not image tags.
`--no-access-log` keeps only your structured logs.

**Do:**
```bash
for s in checkout inventory; do docker build -t aiops-$s:dev app/$s; done
docker network create aiops
docker run -d --name pg --network aiops -e POSTGRES_PASSWORD=lab postgres:16
until docker exec pg pg_isready -U postgres; do sleep 1; done
docker exec -i pg psql -U postgres -c "CREATE TABLE stock (sku text PRIMARY KEY, qty int NOT NULL); INSERT INTO stock VALUES ('SKU-1',1000);"
docker run -d --name inventory --network aiops -e DB_DSN=postgresql://postgres:lab@pg:5432/postgres aiops-inventory:dev
docker run -d --name checkout --network aiops -p 127.0.0.1:8080:8000 -e INVENTORY_URL=http://inventory:8000 aiops-checkout:dev
curl -s -X POST localhost:8080/checkout; echo
docker logs inventory | tail -3
```

**Break it:** `docker stop pg` → inventory logs `database unavailable`, checkout returns 502, and
`inventory_db_up` drops to 0. Start pg again and watch everything recover. Clean up afterwards:
`docker rm -f pg inventory checkout && docker network rm aiops`.

**Check yourself:** Why does `INVENTORY_URL` use the name `inventory` and not an IP? What does `-p 127.0.0.1:8080:8000` expose, and to whom?

**Done when:** the order flow works in containers and you have seen the DB failure in logs and metrics.

---

## Part 3: The Linux VM with Vagrant (2 h)

**Goal:** `linux-inventory-01` runs PostgreSQL on the private network 192.168.56.0/24.
**Learn first:** Resources → Part 3 (VirtualBox networking: NAT vs host-only).

| File | How | What it is |
|---|---|---|
| `vagrant/provision/linux.sh` | TYPE | admin user, PostgreSQL, pg_hba, ufw |
| `vagrant/Vagrantfile`, `lab.env.example`, `README.md` | COPY | VM definitions and settings |

**Read the code:**
- Vagrantfile: `private_network ip: 192.168.56.20` → VirtualBox host-only network; your PC is `192.168.56.1`.
  Every VM also has a NAT adapter, which is what `vagrant ssh` uses.
- `linux.sh`: `listen_addresses` + the `pg_hba.conf` line `host inventory inventory 192.168.56.1/32` + `ufw allow from 192.168.56.1`.
  That is three layers of "only the monitoring/cluster side may connect". Later the Kubernetes pods reach the VM **through
  Docker NAT on your PC**, so the VM sees them as 192.168.56.1.
- The SQL block is idempotent (`\gexec` with `WHERE NOT EXISTS`, `ON CONFLICT DO NOTHING`). Re-running provision is safe.

**Do:**
```bash
cd vagrant && cp lab.env.example lab.env
# edit lab.env: set LAB_DB_PASSWORD, and LAB_WINDOWS_AUTOSTART=false for now
vagrant up linux-inventory-01
vagrant snapshot save linux-inventory-01 base-db      # used again in Part 10
cd ..
ssh labadmin@192.168.56.20 'systemctl status postgresql --no-pager | head -3; sudo ufw status'
psql "postgresql://inventory:<password>@192.168.56.20:5432/inventory" -c 'select * from stock'   # needs the psql client
```

**Break it:** Remove the `ufw allow ... 5432` rule on the VM and try `psql` again (timeout). Change the
pg_hba IP to something else and restart PostgreSQL (fast "no pg_hba.conf entry" error). Notice the difference between a
firewall drop and an application refusal; it matters for diagnosis. Restore both.

**Check yourself:** What is the difference between the NAT and the host-only adapter? Why is 192.168.56.1 the only allowed source?

**Done when:** you can connect to the VM's PostgreSQL from your PC, and you understand why.

---

## Part 4: Kubernetes with kind (3–4 h)

**Goal:** checkout, inventory and loadgen run in kind; inventory uses the VM's database.
**Learn first:** Resources → Part 4.

| File | How | What it is |
|---|---|---|
| `deploy/kubernetes/10-inventory.yaml`, `20-checkout.yaml` | TYPE | Deployment + Service, probes, resources, securityContext |
| `deploy/kind/kind-config.yaml` | COPY | cluster + Loki port mapping (used in Part 7) |
| `deploy/kubernetes/00-namespace.yaml`, `30-loadgen.yaml`, `kustomization.yaml` | COPY | namespace, steady traffic, image tags |

**Read the code:**
- `selector.matchLabels` ↔ `template.metadata.labels` ↔ Service `selector`: the labels that tie Deployment, Pods and Service together.
- `ports: name: http`: the **port name** is used later by the ServiceMonitor (Part 5).
- `readinessProbe` vs `livenessProbe`: not ready = no traffic; not live = restart.
- `DB_DSN` comes from a Secret (`secretKeyRef`), never from the manifest.
- `securityContext`: non-root, read-only root filesystem, all capabilities dropped.
- kind config `listenAddress: "192.168.56.1"`: Loki will only be reachable on the private interface (needs vboxnet from Part 3).

**Do:**
```bash
kind create cluster --config deploy/kind/kind-config.yaml
for s in checkout inventory; do kind load docker-image aiops-$s:dev --name aiops-lab; done
kubectl create ns aiops-demo
kubectl -n aiops-demo create secret generic inventory-db \
  --from-literal=DB_DSN='postgresql://inventory:<password>@192.168.56.20:5432/inventory'
kubectl apply -k deploy/kubernetes/
kubectl -n aiops-demo get pods -w           # Ctrl-C when all Running
kubectl -n aiops-demo logs deploy/inventory --tail=5
```

**Break it:**
1. `kubectl -n aiops-demo delete pod -l app=checkout`: watch the Deployment recreate the Pods.
2. Change the readiness path to `/nope` and apply: Pods run but never become Ready. Why does the Service then send no traffic?
3. Stop PostgreSQL on the VM: inventory logs errors, but **no Pod restarts**. That is the probe design from Part 1 paying off.
4. `kubectl -n aiops-demo scale deploy/inventory --replicas=1`, then back to 2.

**Check yourself:** How does checkout find inventory (DNS name → Service → Pods)? Readiness vs liveness? Why is a Secret not really encrypted?

**Done when:** loadgen traffic flows end to end into the VM's PostgreSQL (check `qty` changing in the `stock` table).

---

## Part 5: Prometheus, PromQL and alerts (4–5 h)

**Goal:** Prometheus scrapes the apps; recording rules and alerts work; you can trigger and resolve an alert.
**Learn first:** Resources → Part 5 (do the PromLabs PromQL intro).

| File | How | What it is |
|---|---|---|
| `deploy/monitoring/servicemonitors.yaml` | TYPE | tells the Prometheus Operator what to scrape |
| `deploy/monitoring/rules-app.yaml` | TYPE | recording rules + CheckoutHighErrorRate etc. |
| `deploy/monitoring/kube-prometheus-values.yaml` | COPY | chart settings, host scrape jobs, Alertmanager routing |
| `scripts/versions.env`, `lib.sh` | COPY | versions + shell helpers |

**Read the code:**
- ServiceMonitor `selector` (app in checkout/inventory) + `port: http`. The Operator turns this into scrape config and
  **adds `service`, `namespace`, `pod` labels**. That's where the missing `service` label from Part 1 comes from.
- `service:http_errors:ratio5m`: errors ÷ total with `clamp_min(..., 1e-9)` to avoid division by zero.
- `CheckoutHighErrorRate`: `for: 2m` means the condition must hold for 2 minutes before firing (inactive → pending → firing).
- `CheckoutNoTraffic`: a 0/0 ratio is "no data", not "healthy". This is the most important alerting lesson in the project.
- Alert labels `service`, `team`, `business_flow`: the identity key travels with the alert.
- Values file: `additionalScrapeConfigs` (the VMs, used in Parts 8–9) and the Alertmanager `webhook_configs` → incident-service (Part 12).

**Do:**
```bash
source scripts/versions.env
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts && helm repo update
helm upgrade --install monitoring prometheus-community/kube-prometheus-stack -n monitoring --create-namespace \
  -f deploy/monitoring/kube-prometheus-values.yaml ${KPS_VERSION:+--version $KPS_VERSION} --wait
kubectl apply -f deploy/monitoring/servicemonitors.yaml    # the aiops-platform part errors until Part 11; that's fine
kubectl apply -f deploy/monitoring/rules-app.yaml
kubectl -n monitoring port-forward svc/monitoring-kube-prometheus-prometheus 9090 &
```
Expected for now: the `linux-hosts`/`windows-hosts`/`alloy-hosts` targets are **DOWN** (nothing installed yet), and
Alertmanager logs webhook errors (no incident-service yet). Both are fixed in later parts. Seeing them is part of the lesson.

PromQL exercises in http://localhost:9090 (graph tab):
```promql
up{namespace="aiops-demo"}
rate(http_requests_total{service="checkout"}[1m])
sum by (status_class) (rate(http_requests_total{service="checkout"}[5m]))
service:http_errors:ratio5m
histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{service="checkout"}[5m])))
sum by (outcome) (rate(dependency_requests_total[5m]))
```

**Break it:** `kubectl -n aiops-demo scale deploy/inventory --replicas=0`, then watch Alerts: pending → firing after about 2 minutes.
Scale it back to 2 and watch it resolve. Write down the four timestamps in `docs/notes.md`.
Then scale loadgen to 0: what happens to the error ratio and to `CheckoutNoTraffic`?

**Check yourself:** `rate` vs `increase`? Why use a recording rule? What does `up == 0` prove, and what doesn't it prove?

**Done when:** you can explain the alert life cycle with your own measured timings.

---

## Part 6: Grafana dashboards (1–2 h)

**Goal:** a dashboard showing golden signals, dependency outcomes and versions.
**Learn first:** Resources → Part 6.

| File | How | What it is |
|---|---|---|
| `scripts/gen-dashboard.py` | COPY | generates the dashboard ConfigMap from a panel list |
| `deploy/monitoring/dashboards/order-placement.yaml` | COPY | the generated ConfigMap (`grafana_dashboard: "1"` label) |

**Read the code:** the `grafana_dashboard: "1"` label is how the Grafana sidecar discovers dashboards
(provisioning as code). `PANELS` = (title, datasource, query). Same PromQL as Part 5.

**Do:**
```bash
kubectl apply -f deploy/monitoring/dashboards/
kubectl -n monitoring port-forward svc/monitoring-grafana 3000:80 &
kubectl -n monitoring get secret monitoring-grafana -o jsonpath='{.data.admin-password}' | base64 -d; echo
```
**Exercise:** build one new panel **in the UI** (for example "inventory p95 latency"), export the JSON (Share → Export), then
add the same panel to `PANELS` in `gen-dashboard.py`, regenerate, and apply. Now you know both ways.

**Done when:** you can show a fault injection on the dashboard live.

---

## Part 7: Loki, LogQL and Alloy in Kubernetes (2–3 h)

**Goal:** pod logs are searchable in Grafana; Loki is reachable from the VM network on 192.168.56.1:3100.
**Learn first:** Resources → Part 7 (read "Label best practices" first).

| File | How | What it is |
|---|---|---|
| `deploy/monitoring/alloy-values.yaml` | TYPE | Alloy pipeline: discover pods → relabel → parse JSON → push to Loki |
| `deploy/monitoring/loki-values.yaml` | COPY | single-binary Loki, filesystem storage, NodePort 31000 |

**Read the code (Alloy pipeline, top to bottom):**
`discovery.kubernetes` (find Pods) → `discovery.relabel` (turn `__meta_kubernetes_*` into `namespace`, `service`, `pod`) →
`loki.source.kubernetes` (read logs through the API) → `loki.process` (`stage.json` extracts `level`; `stage.labels` makes
**only** `level` a label; `stage.static_labels` adds cluster/env/os/site) → `loki.write`.
Notice that `request_id` stays in the log body. It is not a label.

**Do:**
```bash
helm repo add grafana https://grafana.github.io/helm-charts && helm repo update
helm upgrade --install loki  grafana/loki  -n monitoring -f deploy/monitoring/loki-values.yaml  --wait
helm upgrade --install alloy grafana/alloy -n monitoring -f deploy/monitoring/alloy-values.yaml --wait
curl -s http://192.168.56.1:3100/ready
```
LogQL exercises (Grafana → Explore → Loki):
```logql
{namespace="aiops-demo", service="checkout"}
{namespace="aiops-demo"} | json | level="error"
{namespace="aiops-demo"} | json | request_id="<copy one from an error line>"
sum by (service) (count_over_time({namespace="aiops-demo", level="error"}[1m]))
```

**Break it:** Add `request_id` as a label in the Alloy config, apply it, then look at the stream count in Loki. That's why not.
Revert. Then break the Loki URL in `loki.write` and look for the error in `kubectl -n monitoring logs deploy/alloy`.

**Check yourself:** Prometheus labels vs Loki labels: the same rule about cardinality? Why follow one request with `| json | request_id=...` instead of a label?

**Done when:** you can follow one failed request from checkout into inventory using only logs.

---

## Part 8: Monitoring the Linux host (3 h)

**Goal:** the VM's metrics and logs appear next to the Kubernetes data; host alerts work.
**Learn first:** Resources → Part 8.

| File | How | What it is |
|---|---|---|
| `alloy/linux.alloy` | TYPE | journald + PostgreSQL log files → Loki with host labels |
| `deploy/monitoring/rules-hosts.yaml` | TYPE (at least the `host.coverage` and `host.linux` groups) | HostTelemetryMissing, PostgresServiceDown, ... |
| `ansible/.../node_exporter.service.j2` | COPY (reference) | the systemd unit you will write by hand |

**Read the code:** `--collector.systemd --collector.systemd.unit-include=...` exposes `node_systemd_unit_state`, so
Prometheus can see PostgreSQL stop. `loki.source.journal` + `loki.relabel` (unit and priority labels).
`stage.static_labels { host = "linux-inventory-01" }` is the identity key again, the same value as the Prometheus scrape label.

**Do (by hand on purpose; Ansible automates it in Part 10):**
1. Install node_exporter by hand, following the same steps as `ansible/roles/node_exporter/tasks/main.yml` (download, checksum, systemd unit, `ufw allow from 192.168.56.1 to any port 9100`).
2. Install Alloy from the Grafana APT repository (Alloy docs → Install → Linux), then
   `scp alloy/linux.alloy labadmin@192.168.56.20:/tmp/config.alloy` and on the VM:
   `sudo mv /tmp/config.alloy /etc/alloy/config.alloy && sudo usermod -aG systemd-journal,adm alloy`, set
   `CUSTOM_ARGS="--server.http.listen-addr=192.168.56.20:12345"` in `/etc/default/alloy`, `sudo systemctl restart alloy`,
   and `sudo ufw allow from 192.168.56.1 to any port 12345 proto tcp`.
3. `kubectl apply -f deploy/monitoring/rules-hosts.yaml`
4. Prometheus → Targets: `linux-hosts` and `alloy-hosts` (Linux) are UP. Loki: `{host="linux-inventory-01"}`.

**Break it:**
- `sudo systemctl stop node_exporter` → after 3 minutes `HostTelemetryMissing` fires, **but logs still arrive**. So the host is alive and the exporter is the problem. Keep that reasoning; the assistant uses it.
- `sudo systemctl stop postgresql` → PostgresServiceDown + InventoryDbUnavailable + CheckoutHighErrorRate all fire. That is one cause with three symptoms across two worlds (VM and Kubernetes). Restore it.

**Check yourself:** How do you tell "host down" from "exporter down" from "firewall broken"? What does `node_systemd_unit_state` look like for an active unit?

**Done when:** you have triggered and explained the PostgreSQL chain of alerts.

---

## Part 9: Monitoring the Windows host (4 h)

**Goal:** Windows metrics, OrderSync job metrics and Event Logs appear in the same views.
**Learn first:** Resources → Part 9.

| File | How | What it is |
|---|---|---|
| `windows/Invoke-OrderSync.ps1` | TYPE | the job: writes Event Log entries and a `.prom` textfile |
| `alloy/windows.alloy` | TYPE | Application/System Event Logs → Loki |
| `vagrant/provision/windows.ps1` | COPY | accounts, WinRM HTTPS, Alloy install |
| `windows/Register-OrderSync.ps1`, `Set-MonitoringFirewall.ps1` | COPY | task registration, firewall |

**Read the code:**
- `Invoke-OrderSync.ps1`: Event ID **1000 = success, 1001 = failure**. The textfile is written atomically (tmp + `Move-Item`), UTF-8 **without BOM**.
  `last_success` is carried over from the previous file on failure; that is why the alert can measure "time since last success".
- `OrderSyncStale` (in rules-hosts) vs `OrderSyncNeverReported`: "stale" means it ran but didn't succeed; "never reported" means there is no data at all.
- `windows.alloy`: an `xpath_query` filter (only OrderSync, or Level 1–3 = critical/error/warning).
- `windows.ps1`: why `LocalAccountTokenFilterPolicy=1` (remote admin with a local account), and why the network profile must be **Private**.

**Do:**
```bash
cd vagrant && sed -i 's/^LAB_WINDOWS_AUTOSTART=.*/LAB_WINDOWS_AUTOSTART=true/' lab.env
vagrant up win-integration-01
vagrant snapshot save win-integration-01 base-win     # used in Part 10
vagrant upload ../windows C:/lab/windows win-integration-01
vagrant upload ../alloy/windows.alloy "C:/Program Files/GrafanaLabs/Alloy/config.alloy" win-integration-01
cd ..
```
On Windows (VirtualBox GUI or `vagrant powershell`), elevated:
1. Install windows_exporter from its MSI with the collectors and textfile dir (the same `msiexec` options as `ansible/roles/windows_exporter/tasks/main.yml`).
2. `C:\lab\windows\Set-MonitoringFirewall.ps1`, then `C:\lab\windows\Register-OrderSync.ps1` (GUI, it asks for the credential).
3. `Restart-Service Alloy`.

Check: Prometheus target `windows-hosts` is UP; `order_sync_last_run_success` exists; Loki `{host="win-integration-01", event_source="OrderSync"}`.

**Break it:** `Disable-ScheduledTask -TaskName OrderSync` → no new runs → after about 15 minutes `OrderSyncStale` fires. `Enable-ScheduledTask` to recover.
Remove the flag and watch it resolve. Then stop the `Alloy` service: which alert fires, and what can you still see?

**Check yourself:** Why use a textfile collector instead of an HTTP endpoint for a batch job? What do Event Log levels 1–3 mean?

**Done when:** one Grafana dashboard filtered by `os` shows Linux and Windows side by side.

---

## Part 10: Automate the hosts with Ansible (3–4 h)

**Goal:** rebuild the Linux and Windows host configuration from the Vagrant baseline; a second run reports `changed=0`.
**Learn first:** Resources → Part 10 (Jeff Geerling's Ansible 101, episodes 1–6).

| File | How | What it is |
|---|---|---|
| `roles/node_exporter/{tasks,handlers,defaults}/main.yml` | TYPE | your Part 8 manual steps, as idempotent tasks |
| `roles/alloy_linux/{tasks,handlers}/main.yml` | TYPE | APT repo, package, config template, listen args |
| `playbooks/configure-exporters.yml` | TYPE | which roles run on which group |
| `playbooks/{preflight,database,ordersync,platform,site}.yml` | COPY, then trace | ordered workflow, from host checks through platform deployment |
| `roles/postgresql_inventory/`, `roles/ordersync/` | COPY, then trace | PostgreSQL setup and the Windows scheduled job |
| `roles/{alloy_windows,windows_exporter}/` | COPY, then trace | Windows monitoring agents |
| `roles/{k8s_cluster,monitoring_stack,aiops_secrets,aiops_images,aiops_workloads}/` | COPY, then trace | cluster, Helm releases, secrets, images, and app deployment |
| inventory, group_vars, `ansible.cfg`, `requirements.yml`, templates | COPY | connections, defaults, encrypted-secret example, and shared configuration |

**Read the code:**
- `get_url ... checksum: "sha256:<url>/sha256sums.txt"`: supply-chain check.
- `notify: Restart node_exporter` + handlers: restart **only when** something changed.
- `template` with `validate: "alloy fmt %s"`: a broken config never reaches the server.
- `host = "{{ inventory_hostname }}"` in the Alloy template: the Ansible inventory name **becomes the monitoring identity**.
- group_vars for Windows: `ansible_connection: winrm`, port 5986, the password from the Vault.
- `site.yml` uses `import_playbook` to keep the run order visible: preflight → database → exporters → OrderSync → platform.
- `platform.yml` runs locally against the `platform` inventory group. `platform_runtime=kind` creates/uses kind; `existing` uses the selected Kubernetes context and pushes images to a registry.
- The new PostgreSQL, OrderSync, and platform roles make this more than host configuration: Ansible can also assemble the app platform, with the same inventory and Vault.

**Do:**
```bash
make vms-restore                         # restore the baseline snapshot from Part 3
make ansible-deps                        # install the collections listed in requirements.yml
cp ansible/inventories/lab/group_vars/all/vault.yml.example \
   ansible/inventories/lab/group_vars/all/vault.yml
$EDITOR ansible/inventories/lab/group_vars/all/vault.yml  # use the passwords from vagrant/lab.env
mkdir -p ~/.ansible && chmod 700 ~/.ansible
umask 077; $EDITOR ~/.ansible/aiops-lab.vault-pass        # enter a new Vault passphrase
export ANSIBLE_VAULT_PASSWORD_FILE=~/.ansible/aiops-lab.vault-pass
ansible-vault encrypt ansible/inventories/lab/group_vars/all/vault.yml
make ansible-check
make ansible EXTRA="--limit linux_hosts"                  # changed > 0
make ansible EXTRA="--limit linux_hosts"                  # changed = 0
```
Repeat the two `make ansible` runs with `--limit windows_hosts`. Before that, fill in `windows_exporter_sha256` in the example variables with the checksum for the pinned exporter release. `make ansible-check` runs the preflight and a check-mode exporter pass; check mode is a preview, not proof of idempotency.

**Break it:** Replace one module with `ansible.builtin.shell: curl ... | tar ...` and run twice: it is "changed" every time.
That's why modules beat shell. Put a typo in `config.alloy.j2` and see `validate` stop it.

**Check yourself:** What is idempotency, and how do you prove it? Handlers vs tasks? Why encrypt only the vault file? Which playbook runs locally, and why must the database exist before the apps start?

**Done when:** restore snapshot → one playbook run → host back in Prometheus and Loki with the same labels.

### Capstone after Part 14: deploy the full lab with Ansible

The platform playbook consumes files built in later parts (Kubernetes manifests, monitoring rules,
apps, and graph-discovery assets), so run the full site only after those parts are complete.
`ansible/README.md` documents the individual playbooks and the `existing`-cluster option.

```bash
# Start from the Vagrant baseline and create the encrypted vault as above.
make ansible-deps
make ansible-site
make ansible-site                       # second run should report changed=0
make pf
make check
```

`ansible-site` imports the playbooks in dependency order: preflight (including WinRM and Loki
checks), PostgreSQL, exporters and Alloy, the Windows OrderSync task, then the platform (kind,
Helm stack, secrets, images, workloads, and graph discovery). To target an already-existing
cluster instead of kind:

```bash
docker login registry.example.com
make ansible-platform EXTRA="-e platform_runtime=existing -e kube_context=my-cluster \
                             -e image_registry=registry.example.com/aiops/"
```

In `existing` mode Ansible does not create the cluster; it uses the selected context and pushes
images to the registry. Never put real passwords or API keys in the example vault or ordinary
group variables; keep them in the encrypted `vault.yml`.

---

## Part 11: The dependency graph in Neo4j (2–3 h)

**Goal:** a graph of services, hosts and business flows, plus a query that answers "what breaks if X fails?".
**Learn first:** Resources → Part 11 (GraphAcademy Neo4j + Cypher Fundamentals).

| File | How | What it is |
|---|---|---|
| `graph/discover.py` | TYPE | builds nodes and edges from Prometheus (`app_build_info`, `up`, `dependency_requests_total`), marks drift `stale` |
| `graph/impact.cypher` | TYPE | origin (service or host) → affected services + business flows |
| `graph/catalog.json`, `deploy/platform/00-namespace.yaml`, `10-neo4j.yaml`, `50-graph-discovery.yaml`, `scripts/discover-graph.sh`, `lib.sh` | COPY | |

**Read the code:**
- Arrow direction: **dependent → dependency** (`checkout -CALLS-> inventory -CALLS-> inventory-db -RUNS_ON-> host`).
  Edges come from real traffic; only ownership and business flows are declared in `catalog.json`.
  "What breaks if X fails" is therefore an **incoming** traversal.
- `MERGE` + `SET` makes discovery re-runnable; `CREATE CONSTRAINT ... IS UNIQUE` enforces one node per id. Each run stamps
  `run`/`last_seen`; anything not seen this run becomes `stale` (drift) and `impact.cypher` ignores it.
- `impact.cypher`: if the origin is a Host, first find the services that `RUNS_ON` it; then `(svc)-[:CALLS|DEPENDS_ON*0..4]->(seed)`
  (`*0..4` includes the origin itself); then `SUPPORTS_FLOW`. It also returns `dependencies` (what the origin needs)
  and their hosts, which the assistant's generic plans query. `oldest_fact` shows how old the map is.

**Do:**
```bash
kubectl apply -f deploy/platform/00-namespace.yaml
kubectl -n aiops-platform create secret generic neo4j-auth --from-literal=NEO4J_AUTH='neo4j/<password>'
kubectl apply -f deploy/platform/10-neo4j.yaml
kubectl -n aiops-platform rollout status statefulset/neo4j
kubectl -n aiops-platform port-forward svc/neo4j 7474 7687 &    # browser: http://localhost:7474
NEO4J_AUTH='neo4j/<password>' python3 graph/discover.py         # needs Prometheus on :9090 too
```
Exercises in the Neo4j browser:
```cypher
MATCH p=()-[]->() RETURN p;
MATCH (s:Service)-[:SUPPORTS_FLOW]->(f) RETURN s.id, f.id;
MATCH p=(s:Service)-[:CALLS|DEPENDS_ON*]->(:Service {id:'inventory-db'}) RETURN p;
```
Run `impact.cypher` with `:param origin => 'linux-inventory-01'`, then with `'order-sync'`, then with `'nope'` (no rows).

**Break it:** Add a new service `payments` that checkout CALLS and that depends on `inventory-db`. Run impact for
`inventory-db` again. Then reverse one arrow by mistake and see the result go wrong. That's why the direction convention matters.

**Check yourself:** Why use a graph instead of a table? What happens to impact results when the graph is out of date?

**Done when:** the impact query for `inventory-db` returns `affected_services` = inventory and checkout, `business_flows` = order-placement, and `dependency_hosts` = linux-inventory-01.

---

## Part 12: The incident service: alerts, deployments, correlation (4 h)

**Goal:** Alertmanager opens incidents; deployment events are stored idempotently; `/context` shows graph impact and nearby deployments.
**Learn first:** Resources → Part 12.

| File | How | What it is |
|---|---|---|
| `incident-service/app/github.py` | TYPE | HMAC verification, deployment_status parsing |
| `incident-service/app/correlate.py` | TYPE | time window + graph impact + expected hosts |
| `incident-service/app/main.py` | TYPE | endpoints: `/alerts`, `/webhooks/github`, `/events/deployments`, `/incidents/{id}/context` |
| `app/{db,ts}.py`, `schema.sql`, `tests/*`, Dockerfile, manifest, `simulate-deploy.sh`, workflow | COPY | |

**Read the code (in this order):**
1. `tests/test_incident_service.py`: **read the tests first**; they are the specification.
2. `schema.sql`: `dedup_key UNIQUE` (idempotent deployments); the partial unique index means one *open* incident per fingerprint.
3. `github.py`: `hmac.compare_digest` (constant-time compare); the signature is computed over the **raw body bytes**.
4. `ts.py`: why every timestamp is normalized (Alertmanager sends nanoseconds; SQL `BETWEEN` compares strings).
5. `correlate.py`: lookback 2h / lookahead 10m; `minutes_before_incident`; the note "leads, not proof".

**Do:**
```bash
cd incident-service && pip install -r requirements-dev.txt && python -m pytest -v && cd ..
docker build -f incident-service/Dockerfile -t aiops-incident-service:dev . && kind load docker-image aiops-incident-service:dev --name aiops-lab
kubectl -n aiops-platform create secret generic incident-service \
  --from-literal=NEO4J_PASSWORD='<neo4j password>' --from-literal=GITHUB_WEBHOOK_SECRET="$(openssl rand -hex 32)"
kubectl apply -f deploy/platform/20-incident-service.yaml
kubectl -n aiops-platform port-forward svc/incident-service 8081 &
kubectl -n aiops-demo scale deploy/inventory --replicas=0   # wait ~3 min for the alert, then scale back to 2
curl -s localhost:8081/incidents | python3 -m json.tool
curl -s localhost:8081/incidents/<ID>/context | python3 -m json.tool
./scripts/simulate-deploy.sh checkout          # then check /context of a new incident
```
HMAC by hand (do this once, it makes the idea click):
```bash
SECRET=$(kubectl -n aiops-platform get secret incident-service -o jsonpath='{.data.GITHUB_WEBHOOK_SECRET}' | base64 -d)
BODY='{"zen":"hello"}'
SIG=$(printf '%s' "$BODY" | openssl dgst -sha256 -hmac "$SECRET" | awk '{print $2}')
curl -s -X POST localhost:8081/webhooks/github -H "X-GitHub-Event: ping" -H "X-Hub-Signature-256: sha256=$SIG" -d "$BODY"; echo
curl -s -X POST localhost:8081/webhooks/github -H "X-GitHub-Event: ping" -H "X-Hub-Signature-256: sha256=bad" -d "$BODY"; echo
```

**Break it:** Post the same simulated deployment twice (`inserted: false` the second time). Remove the `ts.norm(...)` calls,
run the tests, and see which ones fail and why. Stop Neo4j and call `/context`: the incident still works and the graph error is reported.

**Check yourself:** What is idempotency for webhooks, and why do providers retry? Why is a deployment 4 minutes before an incident not proof?

**Done when:** the tests pass, and a real alert produces an incident whose context shows the impact path.

---

## Part 13: The LangGraph diagnosis assistant (4–5 h)

**Goal:** a report that cites evidence, separates facts from hypotheses, and never suggests destructive actions.
**Learn first:** Resources → Part 13 (LangChain Academy LangGraph modules 1–3, OWASP LLM01/LLM06).

| File | How | What it is |
|---|---|---|
| `diag/state.py` | TYPE | Evidence, Claim, Hypothesis, DiagnosisReport (Pydantic), graph state |
| `diag/tools.py` | TYPE | read-only Prometheus/Loki/incident calls with **deterministic summaries** |
| `diag/plans.py` | TYPE | reviewed queries per alert (the model never invents queries) |
| `diag/prompts.py` | TYPE | system rules + packet rendering with `<evidence>` wrapping |
| `diag/guard.py` | TYPE | citation verification, read-only denylist, fallback report |
| `diag/graph.py` | TYPE | the LangGraph: nodes, conditional edges |
| `diag/{api,render}.py`, `tests/*`, Dockerfile, manifest, `diagnose.sh` | COPY | |

**Read the code (in this order):** `tests/test_assistant.py` (the behaviours) → `state.py` → `graph.py` `build_graph()`
(draw the graph on paper) → `guard.py` → `prompts.py` → `tools.py`.
Key ideas: the model receives a **finished, bounded packet** and has no tools; every claim must cite IDs that exist;
`check_sufficiency` skips the model when evidence is thin; any model exception → `fallback_report` (status `degraded`).

**Do:**
```bash
cd assistant && pip install -r requirements-dev.txt && python -m pytest -v && cd ..
docker build -t aiops-assistant:dev assistant && kind load docker-image aiops-assistant:dev --name aiops-lab
kubectl -n aiops-platform create secret generic assistant-llm --from-literal=ANTHROPIC_API_KEY='<key>'   # optional
kubectl apply -f deploy/platform/30-assistant.yaml
kubectl -n aiops-platform port-forward svc/assistant 8082 &
./scripts/diagnose.sh          # newest incident → docs/incidents/<id>.md
```

**Break it:**
1. Delete the `MUTATING` filter call in `finalize` and run `test_prompt_injection...`: see what gets through.
2. Make `FakeLLM` cite `M42` and watch `verify_citations` remove the claim.
3. Run without an API key: the report is `degraded`, but monitoring keeps working.
4. Add a new alert plan (for example `CheckoutHighLatency` with different queries) and a test for it.

**Check yourself:** Why not let the LLM query Prometheus directly? What does structured output give you? How do you defend against prompt injection in logs? What happens when the provider is down?

**Done when:** you can walk someone through a real report and point each sentence to its evidence.

---

## Part 14: Operate it end to end (3–4 h)

**Goal:** the whole lab comes up from scratch with one command, and the fault catalog runs with measured results.

| File | How | What it is |
|---|---|---|
| `Makefile`, `scripts/{up,down,create-secrets,build-and-load,port-forward,check-lab}.sh` | COPY | automation around what you did by hand |
| `chaos/run.py`, `chaos/faults/*.yaml`, `chaos/README.md` | COPY | fault catalog + runner (TYPE one fault yourself) |
| `deploy/platform/40-networkpolicy.yaml`, `.gitignore` | COPY | |

**Read the code:** `up.sh` is Parts 4–13 in the right order; compare it with your notes. `check-lab.sh` = the acceptance
criteria as code. `chaos/faults/` = the failure catalogue; `chaos/run.py` injects, measures and reverts.

**Do:**
```bash
kind delete cluster --name aiops-lab      # really start from zero
make up && make pf      # second terminal for pf
make check
make chaos-all TAG=linux        # then TAG=kubernetes, TAG=windows; results in chaos/results/runs.csv
```
Fill in `docs/demo-results.md` and `docs/assistant-eval.md` (copied in Part 15) with your measurements.

**Done when:** `make check` is all PASS after a cold start, and `chaos/results/runs.csv` has a passing row per fault.

---

## Part 15: Document and present (2–3 h)

| File | How | What it is |
|---|---|---|
| `docs/*.md`, `docs/diagrams/*`, `README.md` | COPY, then **rewrite in your words** | decisions, targets, alerts, runbook, security, limitations, diagram |

**Do:** Update `docs/diagrams/architecture.excalidraw` (open at excalidraw.com) to match what *you* built. Replace
`docs/sample-incident.md` with your best real report. Go through the expected questions in `docs/PROJECT_GUIDE.md` (each step, and §10) and answer them
using your `docs/notes.md`: real timings, real failures, real fixes. Record a 10-minute demo: architecture (2 min), live `pg-down` from injection to report (6 min), results table (2 min).

**Done when:** you can give the demo and answer "why did you do it this way?" for every box on the diagram.

---

## Progress tracker

| Part | Topic | Files written by me | Tag | Notes written |
|---|---|---|---|---|
| 1 | Python services | | part-1 | ☐ |
| 2 | Docker | | part-2 | ☐ |
| 3 | Vagrant Linux VM | | part-3 | ☐ |
| 4 | Kubernetes / kind | | part-4 | ☐ |
| 5 | Prometheus & alerts | | part-5 | ☐ |
| 6 | Grafana | | part-6 | ☐ |
| 7 | Loki & Alloy | | part-7 | ☐ |
| 8 | Linux host monitoring | | part-8 | ☐ |
| 9 | Windows host monitoring | | part-9 | ☐ |
| 10 | Ansible | | part-10 | ☐ |
| 11 | Neo4j | | part-11 | ☐ |
| 12 | Incident service | | part-12 | ☐ |
| 13 | LangGraph assistant | | part-13 | ☐ |
| 14 | End to end | | part-14 | ☐ |
| 15 | Docs & demo | | part-15 | ☐ |

## When you are stuck

1. Read the error message fully; most errors name the file and the field.
2. Compare your file with the reference: `diff -u _reference/part-NN/<path> <path>`.
3. Check the matching step in `docs/PROJECT_GUIDE.md` and the alert's entry in `docs/runbook.md`.
4. Look at the component's own logs: `kubectl logs`, `journalctl -u <unit>`, Windows Event Viewer, Alloy UI on `:12345`.
5. Write down what you tried in `docs/notes.md`. That record is useful later too.
