#!/usr/bin/env bash
# Usage: diagnose.sh [INCIDENT_ID]   (default: newest incident). Needs port-forwards 8081 and 8082.
source "$(dirname "$0")/lib.sh"
cd "$ROOT"
mkdir -p incidents
ID=${1:-$(curl -sf "http://localhost:8081/incidents?limit=1" | python3 -c 'import sys,json; print(json.load(sys.stdin)[0]["id"])')}
curl -sf -X POST http://localhost:8082/diagnose -H 'Content-Type: application/json' \
  -d "{\"incident_id\":\"$ID\"}" > "incidents/$ID.json"
python3 -c 'import sys,json; print(json.load(open(sys.argv[1]))["markdown"])' "incidents/$ID.json" \
  | tee "incidents/$ID.md"
echo "Saved incidents/$ID.md and .json"
