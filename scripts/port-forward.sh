#!/usr/bin/env bash
# Local access: Grafana :3000, Prometheus :9090, Alertmanager :9093, incident-service :8081,
# assistant :8082, Neo4j browser :7474/:7687. Ctrl-C stops all.
source "$(dirname "$0")/lib.sh"
trap 'kill 0' EXIT
kubectl -n monitoring port-forward svc/monitoring-grafana 3000:80 >/dev/null &
kubectl -n monitoring port-forward svc/monitoring-kube-prometheus-prometheus 9090 >/dev/null &
kubectl -n monitoring port-forward svc/monitoring-kube-prometheus-alertmanager 9093 >/dev/null &
kubectl -n aiops-platform port-forward svc/incident-service 8081 >/dev/null &
kubectl -n aiops-platform port-forward svc/assistant 8082 >/dev/null &
kubectl -n aiops-platform port-forward svc/neo4j 7474 7687 >/dev/null &
echo "Grafana admin password:"
kubectl -n monitoring get secret monitoring-grafana -o jsonpath='{.data.admin-password}' | base64 -d; echo
echo "Forwarding... (Ctrl-C to stop)"
wait
