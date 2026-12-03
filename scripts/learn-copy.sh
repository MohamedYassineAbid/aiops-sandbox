#!/usr/bin/env bash
# Copy the files needed for one learning part (docs/LEARNING_PATH.md) into your own folder.
#
#   scripts/learn-copy.sh <part 1-15> <dest-folder> [--reference] [--list]
#
#   default      copy every file of the part into <dest> (same relative paths)
#   --reference  copy only the "COPY" files into <dest>; put the "TYPE yourself" files into
#                <dest>/_reference/part-NN/ so you write your own version and compare afterwards
#   --list       only print what would be copied
# Existing files in <dest> are never overwritten.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PART=${1:?part number 1-15}; DEST=${2:?destination folder}; shift 2
MODE=all; LIST=false
for a in "$@"; do case "$a" in --reference) MODE=reference;; --list) LIST=true;; *) echo "unknown option $a"; exit 1;; esac; done

COPY=(); TYPE=()
case "$PART" in
  1)  TYPE=(app/checkout/main.py app/inventory/main.py)
      COPY=(app/checkout/requirements.txt app/inventory/requirements.txt);;
  2)  TYPE=(app/checkout/Dockerfile)
      COPY=(app/inventory/Dockerfile);;
  3)  TYPE=(vagrant/provision/linux.sh)
      COPY=(vagrant/Vagrantfile vagrant/lab.env.example vagrant/README.md);;
  4)  TYPE=(deploy/kubernetes/10-inventory.yaml deploy/kubernetes/20-checkout.yaml)
      COPY=(deploy/kind/kind-config.yaml deploy/kubernetes/00-namespace.yaml deploy/kubernetes/30-loadgen.yaml
            deploy/kubernetes/kustomization.yaml);;
  5)  TYPE=(deploy/monitoring/servicemonitors.yaml deploy/monitoring/rules-app.yaml)
      COPY=(deploy/monitoring/kube-prometheus-values.yaml scripts/versions.env scripts/lib.sh);;
  6)  TYPE=()
      COPY=(scripts/gen-dashboard.py deploy/monitoring/dashboards/order-placement.yaml);;
  7)  TYPE=(deploy/monitoring/alloy-values.yaml)
      COPY=(deploy/monitoring/loki-values.yaml);;
  8)  TYPE=(alloy/linux.alloy deploy/monitoring/rules-hosts.yaml)
      COPY=(ansible/roles/node_exporter/templates/node_exporter.service.j2);;
  9)  TYPE=(windows/Invoke-OrderSync.ps1 alloy/windows.alloy)
      COPY=(vagrant/provision/windows.ps1 windows/Register-OrderSync.ps1 windows/Set-MonitoringFirewall.ps1);;
  10) TYPE=(ansible/roles/node_exporter/tasks/main.yml ansible/roles/node_exporter/handlers/main.yml
            ansible/roles/node_exporter/defaults/main.yml ansible/roles/alloy_linux/tasks/main.yml
            ansible/roles/alloy_linux/handlers/main.yml ansible/playbooks/configure-exporters.yml)
      COPY=(ansible/ansible.cfg ansible/requirements.yml ansible/inventories/lab/hosts.ini
            ansible/inventories/lab/group_vars/all/main.yml ansible/inventories/lab/group_vars/all/vault.yml.example
            ansible/inventories/lab/group_vars/linux_hosts/main.yml ansible/inventories/lab/group_vars/windows_hosts/main.yml
            ansible/inventories/lab/group_vars/platform/main.yml ansible/README.md
            ansible/roles/alloy_linux/templates/config.alloy.j2
            ansible/roles/windows_exporter/tasks/main.yml
            ansible/roles/alloy_windows/tasks/main.yml ansible/roles/alloy_windows/handlers/main.yml
            ansible/roles/alloy_windows/templates/config.alloy.j2
            ansible/roles/postgresql_inventory/tasks/main.yml
            ansible/roles/postgresql_inventory/handlers/main.yml
            ansible/roles/postgresql_inventory/defaults/main.yml
            ansible/roles/ordersync/tasks/main.yml ansible/roles/ordersync/defaults/main.yml
            ansible/roles/aiops_images/tasks/main.yml ansible/roles/aiops_images/defaults/main.yml
            ansible/roles/aiops_secrets/tasks/main.yml ansible/roles/aiops_secrets/templates/secrets.yaml.j2
            ansible/roles/aiops_workloads/tasks/main.yml ansible/roles/k8s_cluster/tasks/main.yml
            ansible/roles/monitoring_stack/tasks/main.yml
            ansible/playbooks/preflight.yml ansible/playbooks/database.yml
            ansible/playbooks/ordersync.yml ansible/playbooks/platform.yml ansible/playbooks/site.yml);;
  11) TYPE=(graph/discover.py graph/impact.cypher)
      COPY=(graph/catalog.json deploy/platform/00-namespace.yaml deploy/platform/10-neo4j.yaml
            deploy/platform/50-graph-discovery.yaml scripts/discover-graph.sh scripts/lib.sh);;
  12) TYPE=(incident-service/app/github.py incident-service/app/correlate.py incident-service/app/main.py)
      COPY=(incident-service/Dockerfile incident-service/requirements.txt incident-service/requirements-dev.txt
            incident-service/pytest.ini incident-service/app/__init__.py incident-service/app/schema.sql
            incident-service/app/db.py incident-service/app/ts.py incident-service/tests/__init__.py
            incident-service/tests/conftest.py incident-service/tests/test_incident_service.py
            deploy/platform/20-incident-service.yaml scripts/simulate-deploy.sh);;
  13) TYPE=(assistant/diag/state.py assistant/diag/tools.py assistant/diag/plans.py assistant/diag/prompts.py
            assistant/diag/guard.py assistant/diag/graph.py)
      COPY=(assistant/Dockerfile assistant/requirements.txt assistant/requirements-dev.txt assistant/pytest.ini
            assistant/diag/__init__.py assistant/diag/render.py assistant/diag/api.py
            assistant/tests/__init__.py assistant/tests/conftest.py assistant/tests/test_assistant.py
            assistant/tests/test_plans.py
            assistant/tests/fixtures/.gitkeep deploy/platform/30-assistant.yaml scripts/diagnose.sh
            docs/incidents/.gitkeep);;
  14) TYPE=()
      COPY=(Makefile .gitignore scripts/up.sh scripts/down.sh scripts/create-secrets.sh scripts/build-and-load.sh
            scripts/port-forward.sh scripts/check-lab.sh deploy/platform/40-networkpolicy.yaml
            chaos/run.py chaos/README.md chaos/.gitignore chaos/faults/*.yaml);;
  15) TYPE=()
      COPY=(README.md docs/PROJECT_GUIDE.md docs/decisions.md docs/targets.md docs/alerts.md docs/versions.md
            docs/runbook.md docs/security.md docs/limitations.md docs/demo-results.md docs/assistant-eval.md
            docs/sample-incident.md docs/diagrams/architecture.excalidraw docs/diagrams/architecture.png
            docs/diagrams/architecture.svg docs/diagrams/gen_architecture.py docs/incidents/.gitkeep);;
  *) echo "part must be 1-15"; exit 1;;
esac

put() { # src-relative dest-root
  local src="$ROOT/$1" dst="$2/$1"
  if $LIST; then echo "  $1 -> ${dst#$DEST/}"; return; fi
  if [ -e "$dst" ]; then echo "  skip (exists) $1"; return; fi
  mkdir -p "$(dirname "$dst")"; cp -p "$src" "$dst"; echo "  copied $1"
}

mkdir -p "$DEST/docs"
PP=$(printf "%02d" "$PART")
echo "Part $PART → $DEST  (mode: $MODE)"
echo "COPY files:"; for f in "${COPY[@]}"; do put "$f" "$DEST"; done
if [ ${#TYPE[@]} -gt 0 ]; then
  if [ "$MODE" = all ]; then
    echo "TYPE-yourself files (copied because no --reference):"; for f in "${TYPE[@]}"; do put "$f" "$DEST"; done
  else
    echo "TYPE-yourself files → write them at the same path in $DEST; reference copies in _reference/part-$PP/:"
    for f in "${TYPE[@]}"; do put "$f" "$DEST/_reference/part-$PP"; done
  fi
fi
