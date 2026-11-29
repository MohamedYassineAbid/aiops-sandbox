#!/usr/bin/env bash
# Usage: simulate-deploy.sh <service> [status]   (needs port-forward to incident-service :8081)
source "$(dirname "$0")/lib.sh"
SERVICE=${1:?service}; STATUS=${2:-success}
cd "$ROOT"
SHA=$(git rev-parse HEAD)
REPO=$(git remote get-url origin 2>/dev/null | sed -E 's#.*[:/]([^/]+/[^/.]+)(\.git)?$#\1#' || true)
REPO=${REPO:-local/hybrid-aiops-lab}
NOW=$(date -u +%Y-%m-%dT%H:%M:%SZ)
curl -sf -X POST http://localhost:8081/events/deployments -H 'Content-Type: application/json' \
  -d "{\"repository\":\"$REPO\",\"service\":\"$SERVICE\",\"environment\":\"lab\",\"commit_sha\":\"$SHA\",\"status\":\"$STATUS\",\"occurred_at\":\"$NOW\"}"
echo
echo "deploy $SERVICE ${SHA:0:7} $STATUS at $NOW" | tee -a docs/demo-results.md
