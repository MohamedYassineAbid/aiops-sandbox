#!/usr/bin/env bash
# Acceptance checks against the running lab (needs port-forward.sh running).
source "$(dirname "$0")/lib.sh"
pass=0; fail=0
check() { if eval "$2" >/dev/null 2>&1; then echo "PASS  $1"; pass=$((pass+1)); else echo "FAIL  $1"; fail=$((fail+1)); fi; }
prom() { curl -sf --get http://localhost:9090/api/v1/query --data-urlencode "query=$1" | python3 -c '
import sys, json; r = json.load(sys.stdin)["data"]["result"]; sys.exit(0 if r and all(float(x["value"][1]) > 0 for x in r) else 1)'; }

check "kubernetes nodes Ready"              "kubectl get nodes | grep -q ' Ready'"
check "demo pods Ready"                     "! kubectl -n aiops-demo get pods --no-headers | grep -v Running"
check "checkout/inventory targets up"       "prom 'up{namespace=\"aiops-demo\"}'"
check "linux node_exporter up"              "prom 'up{job=\"linux-hosts\"}'"
check "windows_exporter up"                 "prom 'up{job=\"windows-hosts\"}'"
check "host Alloy agents up"                "prom 'up{job=\"alloy-hosts\"}'"
check "checkout traffic present"            "prom 'service:http_requests:rate5m{service=\"checkout\"} > 0'"
check "inventory DB reachable"              "prom 'min(inventory_db_up)'"
check "OrderSync metrics present"           "prom 'count(order_sync_last_run_timestamp_seconds)'"
check "Loki ready (host-facing port)"       "curl -sf http://192.168.56.1:3100/loki/api/v1/status/buildinfo"
check "logs from linux host in Loki"        "curl -sf --get http://192.168.56.1:3100/loki/api/v1/query --data-urlencode 'query=count_over_time({host=\"linux-inventory-01\"}[10m])' | grep -q value"
check "logs from windows host in Loki"      "curl -sf --get http://192.168.56.1:3100/loki/api/v1/query --data-urlencode 'query=count_over_time({host=\"win-integration-01\"}[15m])' | grep -q value"
check "incident-service healthy"            "curl -sf http://localhost:8081/health"
check "assistant healthy"                   "curl -sf http://localhost:8082/health"
echo "---- $pass passed, $fail failed"
[ "$fail" -eq 0 ]
