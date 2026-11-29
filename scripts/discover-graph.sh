#!/usr/bin/env bash
# Rebuild the dependency graph from Prometheus now (the graph-discovery CronJob does it every 10 min).
# Usage: discover-graph.sh            run once inside the cluster and print the drift report
#        discover-graph.sh --local    run on this PC through `make pf` (Prometheus :9090, Neo4j :7474)
#        discover-graph.sh --dry-run  local, print what was observed, write nothing
source "$(dirname "$0")/lib.sh"
cd "$ROOT"
AUTH=$(kubectl -n aiops-platform get secret neo4j-auth -o jsonpath='{.data.NEO4J_AUTH}' | base64 -d)

case "${1:-}" in
  --local)   NEO4J_AUTH="$AUTH" python3 graph/discover.py ;;
  --dry-run) python3 graph/discover.py --dry-run ;;
  *)
    kubectl -n aiops-platform create configmap graph-discovery \
      --from-file=graph/discover.py --from-file=graph/catalog.json --dry-run=client -o yaml | kubectl apply -f - >/dev/null
    JOB="graph-discovery-manual-$(date +%s)"
    kubectl -n aiops-platform create job --from=cronjob/graph-discovery "$JOB" >/dev/null
    kubectl -n aiops-platform wait --for=condition=complete "job/$JOB" --timeout=180s >/dev/null \
      || echo "job $JOB did not complete; logs:" >&2
    kubectl -n aiops-platform logs "job/$JOB"
    ;;
esac
