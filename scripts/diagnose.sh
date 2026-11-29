#!/usr/bin/env bash
# Usage: diagnose.sh [INCIDENT_ID]   (default: newest incident). Needs port-forwards 8081 and 8082.
source "$(dirname "$0")/lib.sh"
cd "$ROOT"
ID=${1:-$(curl -sf "http://localhost:8081/incidents?limit=1" | python3 -c 'import sys,json; print(json.load(sys.stdin)[0]["id"])')}
curl -sf -X POST http://localhost:8082/diagnose -H 'Content-Type: application/json' \
  -d "{\"incident_id\":\"$ID\"}" > "docs/incidents/$ID.json"
python3 -c 'import sys,json; print(json.load(open(sys.argv[1]))["markdown"])' "docs/incidents/$ID.json" \
  | tee "docs/incidents/$ID.md"
echo "Saved docs/incidents/$ID.md and .json"
