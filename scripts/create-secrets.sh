#!/usr/bin/env bash
# Creates all lab secrets interactively. Nothing is written to disk or Git.
source "$(dirname "$0")/lib.sh"
ask() { local v; read -r -s -p "$1: " v; echo >&2; printf '%s' "$v"; }
apply_secret() { kubectl create secret generic "$@" --dry-run=client -o yaml | kubectl apply -f -; }

kubectl get ns aiops-demo >/dev/null 2>&1 || kubectl create ns aiops-demo
kubectl get ns aiops-platform >/dev/null 2>&1 || kubectl create ns aiops-platform

DB_PW=$(ask "PostgreSQL password for role 'inventory' (on linux-inventory-01)")
DB_HOST=${DB_HOST:-192.168.56.20}
apply_secret inventory-db -n aiops-demo --from-literal=DB_DSN="postgresql://inventory:${DB_PW}@${DB_HOST}:5432/inventory"

NEO_PW=$(ask "New Neo4j password (min 8 chars)")
apply_secret neo4j-auth -n aiops-platform --from-literal=NEO4J_AUTH="neo4j/${NEO_PW}"

WH=$(ask "GitHub webhook secret (Enter = generate one)")
[ -z "$WH" ] && WH=$(openssl rand -hex 32) && echo "Generated webhook secret; paste it into GitHub: $WH"
apply_secret incident-service -n aiops-platform \
  --from-literal=NEO4J_PASSWORD="$NEO_PW" --from-literal=GITHUB_WEBHOOK_SECRET="$WH"

# Env var name must match DIAG_MODEL's provider in deploy/platform/30-assistant.yaml (groq:... -> GROQ_API_KEY)
LLM_KEY_ENV=${LLM_KEY_ENV:-GROQ_API_KEY}
KEY=$(ask "LLM API key for $LLM_KEY_ENV (Enter = skip, reports will be 'degraded')")
if [ -n "$KEY" ]; then
  apply_secret assistant-llm -n aiops-platform --from-literal="$LLM_KEY_ENV"="$KEY"
fi
echo "Secrets created."
