#!/usr/bin/env bash
# Brings the whole lab up in the right order. Safe to re-run.
source "$(dirname "$0")/lib.sh"
need kind; need kubectl; need helm; need docker
cd "$ROOT"

kind get clusters | grep -qx "$KIND_CLUSTER" || kind create cluster --config deploy/kind/kind-config.yaml

helm repo add prometheus-community https://prometheus-community.github.io/helm-charts >/dev/null
helm repo add grafana https://grafana.github.io/helm-charts >/dev/null
helm repo update >/dev/null

# shellcheck disable=SC2046
helm upgrade --install monitoring prometheus-community/kube-prometheus-stack -n monitoring --create-namespace \
  -f deploy/monitoring/kube-prometheus-values.yaml $(ver_flag "$KPS_VERSION") --wait --timeout 10m
# shellcheck disable=SC2046
helm upgrade --install loki grafana/loki -n monitoring \
  -f deploy/monitoring/loki-values.yaml $(ver_flag "$LOKI_VERSION") --wait --timeout 10m
# shellcheck disable=SC2046
helm upgrade --install alloy grafana/alloy -n monitoring \
  -f deploy/monitoring/alloy-values.yaml $(ver_flag "$ALLOY_VERSION") --wait

kubectl get secret -n aiops-demo inventory-db >/dev/null 2>&1 || ./scripts/create-secrets.sh

./scripts/build-and-load.sh
kubectl apply -k deploy/kubernetes/
kubectl apply -f deploy/platform/00-namespace.yaml
kubectl -n aiops-platform create configmap graph-discovery \
  --from-file=graph/discover.py --from-file=graph/catalog.json --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f deploy/platform/
kubectl apply -f deploy/monitoring/servicemonitors.yaml -f deploy/monitoring/rules-app.yaml \
              -f deploy/monitoring/rules-hosts.yaml -f deploy/monitoring/dashboards/
kubectl -n aiops-platform rollout restart deploy/incident-service deploy/assistant
kubectl -n aiops-demo rollout status deploy/checkout --timeout=180s
kubectl -n aiops-demo rollout status deploy/inventory --timeout=180s
kubectl -n aiops-platform rollout status statefulset/neo4j --timeout=300s
# The graph is discovered from Prometheus, so call edges appear once traffic flows; the CronJob
# refreshes it every 10 minutes. A failure here is not fatal.
./scripts/discover-graph.sh || echo "graph discovery failed for now; the CronJob retries every 10 min"

echo
echo "Lab is up. Versions: KPS=${KPS_VERSION:-latest} LOKI=${LOKI_VERSION:-latest} ALLOY=${ALLOY_VERSION:-latest}"
echo "Next: ./scripts/port-forward.sh   then   ./scripts/check-lab.sh"
