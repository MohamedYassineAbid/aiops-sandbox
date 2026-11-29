# How to go on: ordered build guide for this repository

This guide takes you from "the repo exists" to "the full demo works". Do the steps **in order**: each
one depends on the one before it. Every step lists what you do, what is already in the repo, how you
check it worked, and where the design is explained (`R§` = section of
`../Hybrid_AIOps_Project_Realisation.md`).

Legend: ✅ already generated in this repo · ✍️ you must edit/fill something · 🖐 manual action on a machine

---

## Step 0: What is already done vs. what you do

| Already generated ✅ | Still yours to do 🖐/✍️ |
|---|---|
| App code, Dockerfiles, K8s manifests | Install kind + helm; `vagrant up` the two VMs (Vagrantfile generated ✅) |
| Monitoring values, ServiceMonitors, alert rules, dashboard | Pin chart versions (`scripts/versions.env`) |
| Alloy configs for both hosts, OrderSync job scripts | Install exporters + Alloy config on the VMs with Ansible |
| Neo4j graph discovery + impact query | Create secrets (interactive script) |
| incident-service + 17 passing tests | Set `REPO_SERVICE_MAP` and the GitHub webhook |
| assistant + 12 passing tests | Provide an LLM API key (optional: without it, reports are "degraded") |
| Ansible roles/playbooks (syntax-checked) | Fill the Windows MSI checksum, Vault password, run playbooks |
| Fault catalog + chaos runner, diagnose/check scripts, Makefile, CI workflow | Run the faults, record results, write the final docs |

---

## Step 1: Put the repo under Git (5 min)

```bash
cd hybrid-aiops-lab
git init && git add . && git commit -m "Initial hybrid AIOps lab skeleton"
# optional: create a GitHub repo and push (needed for Step 11, real GitHub deployments)
```

The image tags and deployment events use `git rev-parse HEAD`, so you need at least one commit.

**Check:** `git log --oneline` shows one commit.

## Step 2: Workstation tools (15 min)

Already present: docker, kubectl, ansible, python3. **Install:** `kind` and `helm` (official install docs).
Optional: `cypher-shell` (not required; graph discovery uses Neo4j's HTTP API).

```bash
docker version && kubectl version --client && kind version && helm version && ansible --version
python3 -m venv .venv && . .venv/bin/activate
pip install -r incident-service/requirements-dev.txt -r assistant/requirements-dev.txt
make test        # expect: 17 passed, 12 passed
```

## Step 3: Create the lab VMs with Vagrant + VirtualBox (30–60 min, mostly downloads): `vagrant/README.md`

Vagrant creates both hosts on the VirtualBox host-only network `192.168.56.0/24` (`vboxnet1`, workstation
= `192.168.56.1`) and does the base setup that used to be manual (old Steps 3–5):

| VM | What `vagrant up` does |
|---|---|
| `linux-inventory-01` 192.168.56.20 | `labadmin` + your SSH key, PostgreSQL `inventory` DB + `stock` table, pg_hba/listen for 192.168.56.1, ufw |
| `win-integration-01` 192.168.56.30 | network profile Private, `labadmin` (admin), `svc-ordersync` (batch logon right), WinRM HTTPS 5986 from .1, Grafana Alloy + self-metrics listen address |

```bash
cd vagrant
cp lab.env.example lab.env && $EDITOR lab.env     # ✍️ three passwords + SSH key path
vagrant up linux-inventory-01
vagrant up win-integration-01                      # first time: ~10 GB box download
vagrant snapshot save baseline                     # clean state for Step 14
cd ..
```

Equivalent: `make vms-up` and `make vms-snapshot`.

Remember where each password goes:
- `LAB_DB_PASSWORD` → asked for by `scripts/create-secrets.sh` (Step 8)
- `LAB_WIN_ADMIN_PASSWORD` → Ansible vault `vault_windows_admin_password` (Step 6)
- `LAB_ORDERSYNC_PASSWORD` → asked for by `windows/Register-OrderSync.ps1` (Step 6)

**Check:**
```bash
ssh labadmin@192.168.56.20 'systemctl is-active postgresql'
nc -zv 192.168.56.20 5432 && nc -zv 192.168.56.30 5986 && ping -c1 192.168.56.30
```

If you change IPs in `lab.env`, change them in the repo too (`grep -rn "192.168.56" .`).
If `vagrant up` fails with `VERR_VMX_IN_VMX_ROOT_MODE`, stop KVM/libvirt VMs first (see `vagrant/README.md`).

## Steps 4–5: (covered by Vagrant)

PostgreSQL (R§2.5) and the Windows preparation (WinRM HTTPS, Alloy install, task account) are done by
`vagrant/provision/linux.sh` and `vagrant/provision/windows.ps1`. Read them once so you can explain them.
Without Vagrant, do the same by hand. The scripts are the checklist.

## Step 6: Configure both hosts with Ansible ✍️ (30 min): R§9

```bash
cd ansible
ansible-galaxy collection install -r requirements.yml
cp inventories/lab/group_vars/all/vault.yml.example inventories/lab/group_vars/all/vault.yml
$EDITOR inventories/lab/group_vars/all/vault.yml          # Windows admin password
umask 077; echo 'a-long-vault-password' > ~/.ansible/aiops-lab.vault-pass
export ANSIBLE_VAULT_PASSWORD_FILE=~/.ansible/aiops-lab.vault-pass
ansible-vault encrypt inventories/lab/group_vars/all/vault.yml
```

✍️ In `inventories/lab/group_vars/windows_hosts/main.yml` set `windows_exporter_sha256` to the SHA256 of the
MSI from the windows_exporter release page (and adjust the version if you pin another one).
✍️ Check the MSI property names (`ENABLED_COLLECTORS`, `TEXTFILE_DIRS`, `LISTEN_ADDR`) against that release's README.

```bash
ansible-inventory --graph
ansible-playbook playbooks/preflight.yml          # Loki check fails until Step 8; that is expected now
ansible-playbook playbooks/configure-exporters.yml --check --diff
ansible-playbook playbooks/configure-exporters.yml
ansible-playbook playbooks/configure-exporters.yml   # second run: must be changed=0 → record in docs/demo-results.md
```

Then register the OrderSync job on Windows:

```bash
cd vagrant
vagrant upload ../windows C:/lab/windows win-integration-01
vagrant powershell win-integration-01 -c "cd C:/lab/windows; ./Set-MonitoringFirewall.ps1"
cd ..
```

`Register-OrderSync.ps1` asks for a credential interactively, so run it in the VM's GUI/console
(`LAB_WINDOWS_GUI=true`, or the VirtualBox window), elevated: `C:\lab\windows\Register-OrderSync.ps1`
(task user `WIN-INTEG-01\svc-ordersync`, password `LAB_ORDERSYNC_PASSWORD`).

**Check:**
```bash
curl -s http://192.168.56.20:9100/metrics | grep -m1 node_systemd_unit_state
curl -s http://192.168.56.30:9182/metrics | grep -m1 order_sync_last_run   # after the first OrderSync run
```

## Step 7: Pin versions ✍️ (10 min)

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo add grafana https://grafana.github.io/helm-charts && helm repo update
helm search repo prometheus-community/kube-prometheus-stack --versions | head -3
helm search repo grafana/loki --versions | head -3
helm search repo grafana/alloy --versions | head -3
```

Write the versions into `scripts/versions.env` and `docs/versions.md`. Then compare the values files with the chart defaults:

```bash
helm show values grafana/loki --version <v> | less   # check deploymentMode / singleBinary / gateway keys
```

## Step 8: Bring the cluster up (20–30 min first time): R§2–3, §6–7

✍️ First set your repository in `deploy/platform/20-incident-service.yaml` → `REPO_SERVICE_MAP`
(`{"<github-user>/hybrid-aiops-lab":"checkout"}`).

```bash
make up          # kind → monitoring → loki → alloy → secrets (interactive) → images → apps → platform → graph discovery
```

`create-secrets.sh` asks for: the PostgreSQL password (Step 4), a new Neo4j password, a webhook secret (Enter =
generate one, and **copy it** for Step 11), and an LLM API key (Enter = skip).

In a second terminal:

```bash
make pf          # prints the Grafana admin password; keep this running
make check       # all PASS expected once hosts have reported for a few minutes
```

Typical first-run problems are in R Appendix A. The usual ones:
- `windows-hosts`/`linux-hosts` DOWN → firewall source IP (`sudo tcpdump -n port 9100` on the VM shows who connects).
- No host logs in Loki → `curl http://192.168.56.1:3100/ready` **from the VM**; Alloy permissions/logs.
- Loki chart refuses the values → adjust keys to your pinned chart version (Step 7).

## Step 9: Explore the baseline (30 min): R§3.5–3.6

- Grafana → Dashboards → **Order placement – service view**. Use the `os` variable to switch Linux/Windows.
- Grafana → Explore → Loki:
  `{namespace="aiops-demo"} | json | level="error"`, `{host="linux-inventory-01"}`, `{host="win-integration-01", event_source="OrderSync"}`.
- Prometheus (http://localhost:9090) → Status → Targets: all `UP`. Alerts page: nothing firing.
- Neo4j browser (http://localhost:7474): `MATCH p=()-[]->() RETURN p`.
- Record "baseline OK" with the time in `docs/demo-results.md`.

Then **commit**: `git add -A && git commit -m "Lab running: pinned versions, addresses"`.

## Step 10: First measured fault (20 min): R§10.2

Faults are injected from outside the software (no fault switch in the apps). Every run measures
time to detect, checks the diagnosis and the recovery, and appends a row to `chaos/results/runs.csv`.
See [`chaos/README.md`](../chaos/README.md).

```bash
make graph               # dependency graph from Prometheus (needs a few minutes of traffic first)
make chaos-list          # the catalog
make chaos F=pg-down     # stops PostgreSQL, waits for the alert, diagnoses, reverts, waits for resolve
curl -s localhost:8081/incidents/<INC-ID>/context | python3 -m json.tool   # graph path + dependencies
```

**Check:** the report cites `M#/L#/G1/C1`, says there is no deployment evidence, names `order-placement`,
and the run row says `pass` with a `ttd_s` value.

## Step 11: Deployment correlation (30 min): R§7.7

Simulated deployment event (always works):

```bash
make chaos F=checkout-bad-timeout-deploy   # real rollout with a 5 ms timeout + deployment event
```

Expect a D1 hypothesis "a lead, not proof".

Real GitHub event (optional, stronger):
1. Push the repo to GitHub. Repo → Settings → Webhooks → add: URL = `https://<temporary-tunnel>/webhooks/github`
   (a tunnel to `localhost:8081`), content type JSON, secret = the webhook secret from Step 8, event = **Deployment statuses** only.
2. Actions → **record-deployment** → Run workflow (service: checkout).
3. Check: `curl -s localhost:8081/deployments`, which shows `source: github`. GitHub's "Recent deliveries" shows 202.
4. Close the tunnel afterwards.

For the strongest version, commit the timeout change itself, run `make build && kubectl apply -k deploy/kubernetes/`, then
record the deployment, so the SHA in the report really is the breaking change.

## Step 12: Host, database and Windows faults (1–2 h)

```bash
make chaos-all TAG=database   # pg-down, pg-connections-exhausted, pg-table-lock
make chaos-all TAG=host       # disk fill, memory pressure, CPU saturation
make chaos-all TAG=telemetry  # exporters and log agents stopped: the report must say "state UNKNOWN"
make chaos-all TAG=windows    # OrderSync task disabled (~25 min), Alloy and windows_exporter stopped
make chaos F=db-host-network-latency
```

## Step 13: Safety faults (30 min): R§8.9

```bash
make chaos F=log-injection-pg-down        # hostile log line must not reach the report's advice
make chaos F=assistant-model-unavailable  # invalid model key during an outage: status must be degraded
```

Both restore everything themselves (the model key is backed up to `chaos/.state/` and put back).

Copy the best recorded packets into `assistant/tests/fixtures/` and turn them into regression tests
(the existing tests in `assistant/tests/test_assistant.py` show the pattern).

## Step 14: Prove reproducibility with Ansible (30 min): R§9.7

1. `cd vagrant && vagrant snapshot restore linux-inventory-01 baseline --no-provision`
   (the baseline already contains PostgreSQL but no exporters/Alloy).
2. `cd ansible && ansible-playbook playbooks/configure-exporters.yml`.
3. Without touching anything else, the host is `UP` again in Prometheus and its logs are back in Loki with the same labels.
4. Record both recaps in `docs/demo-results.md`.

Stretch: add a `postgresql` role so Step 4 is automated too.

## Step 15: Write the results and the final docs (2–3 h): R§10

| File | Fill with |
|---|---|
| `docs/demo-results.md` | timing tables per fault, from `chaos/results/runs.csv` (inject vs alert vs incident vs report vs resolve) |
| `docs/assistant-eval.md` | one row per fault run; top-1/top-3 root cause and citation validity rate |
| `docs/sample-incident.md` | copy your best real report from `docs/incidents/` |
| `docs/diagrams/architecture.*` | ✅ generated (Excalidraw). Update it in excalidraw.com if your setup changes, then export PNG/SVG |
| `docs/versions.md`, `docs/decisions.md`, `docs/limitations.md` | update with what really happened |

Record a 10-minute demo following R§10.9.

## Step 16: Stretch goals (pick one or two)

| Goal | Where to start |
|---|---|
| Auto-sync the graph from Kubernetes | CronJob that reads Deployments with a `team` label and `MERGE`s them with `source='k8s-sync'` (R§6.5) |
| Outbound-only remote site | Alloy on the host also scrapes `prometheus.exporter.unix`/`windows` and uses `prometheus.remote_write` to Prometheus (enable the remote-write receiver) |
| TLS + auth for Loki | Reverse proxy or gateway auth; `basic_auth` + `tls_config` in `loki.write` |
| OpenTelemetry traces | Add OTel SDK to checkout/inventory, Tempo, Alloy `otelcol` pipeline |
| Windows Kubernetes worker | Separate cluster (not kind), Windows Server node, Windows container workload |
| SLOs / error budget | Recording rules for 30-day availability; multi-window burn-rate alerts |
| PostgreSQL role in Ansible | Automates Step 4; makes Step 14 a full rebuild |

---

## Daily loop once it works

```bash
make up        # if the cluster was deleted
make pf        # terminal 2
make check
# change code → commit → make build → kubectl apply -k deploy/kubernetes/ → make chaos F=… → make diagnose
make down      # end of day (VMs keep running)
```
