#!/usr/bin/env python3
"""Generates deploy/monitoring/dashboards/order-placement.yaml (a Grafana dashboard ConfigMap).

Edit PANELS and re-run; or build the dashboard in Grafana and paste its JSON model instead.
"""
import json
import pathlib

PROM = {"type": "prometheus", "uid": "prometheus"}
LOKI = {"type": "loki", "uid": "loki"}

PANELS = [
    # (title, datasource, expr, legend, unit, panel type)
    ("Request rate by service", PROM, "service:http_requests:rate5m", "{{service}}", "reqps", "timeseries"),
    ("Error ratio by service", PROM, "service:http_errors:ratio5m", "{{service}}", "percentunit", "timeseries"),
    ("p95 latency", PROM, "service:http_latency:p95_5m", "{{service}}", "s", "timeseries"),
    ("Checkout → inventory outcomes", PROM,
     'sum by (outcome) (rate(dependency_requests_total{service="checkout"}[5m]))', "{{outcome}}", "reqps", "timeseries"),
    ("Inventory DB reachable", PROM, "min(inventory_db_up)", "db_up", "none", "stat"),
    ("Pod restarts (15m)", PROM,
     'sum by (pod) (increase(kube_pod_container_status_restarts_total{namespace="aiops-demo"}[15m]))', "{{pod}}", "none", "timeseries"),
    ("Host exporters up", PROM, 'up{job=~"linux-hosts|windows-hosts|alloy-hosts", os=~"$os"}', "{{host}} {{job}}", "none", "stat"),
    ("Linux DB host CPU", PROM,
     '1 - avg(rate(node_cpu_seconds_total{host="linux-inventory-01",mode="idle"}[5m]))', "cpu", "percentunit", "timeseries"),
    ("PostgreSQL unit active", PROM,
     'node_systemd_unit_state{host="linux-inventory-01", name=~"postgresql@.*", state="active"}', "{{name}}", "none", "stat"),
    ("OrderSync age of last success", PROM,
     'time() - order_sync_last_success_timestamp_seconds', "{{host}}", "s", "stat"),
    ("Running versions", PROM, 'count by (service, version) (app_build_info{namespace="aiops-demo"})', "{{service}} {{version}}", "none", "table"),
    ("Error log lines", LOKI, '{namespace="aiops-demo", level="error"}', "", "", "logs"),
    ("Windows Event Log (OrderSync + errors)", LOKI, '{host="win-integration-01"}', "", "", "logs"),
]


def panel(i, title, ds, expr, legend, unit, ptype):
    w, h = (24, 8) if ptype == "logs" else (12, 7)
    x = 0 if (ptype == "logs" or i % 2 == 0) else 12
    p = {
        "id": i + 1, "title": title, "type": ptype, "datasource": ds,
        "gridPos": {"x": x, "y": (i // 2) * 8, "w": w, "h": h},
        "targets": [{"refId": "A", "expr": expr, "datasource": ds}],
    }
    if ds is PROM:
        p["targets"][0]["legendFormat"] = legend
        p["fieldConfig"] = {"defaults": {"unit": unit}, "overrides": []}
    return p


dashboard = {
    "uid": "order-placement",
    "title": "Order placement – service view",
    "schemaVersion": 39,
    "time": {"from": "now-1h", "to": "now"},
    "refresh": "30s",
    "tags": ["aiops-lab"],
    "templating": {"list": [{
        "name": "os", "type": "custom", "query": "linux,windows",
        "current": {"text": "All", "value": "$__all"}, "includeAll": True, "allValue": ".*",
        "options": [],
    }]},
    "panels": [panel(i, *p) for i, p in enumerate(PANELS)],
}

out = pathlib.Path(__file__).resolve().parent.parent / "deploy/monitoring/dashboards/order-placement.yaml"
body = json.dumps(dashboard, indent=2)
out.write_text(
    "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: dashboard-order-placement\n"
    "  namespace: monitoring\n  labels:\n    grafana_dashboard: \"1\"\ndata:\n"
    "  order-placement.json: |\n" + "\n".join("    " + l for l in body.splitlines()) + "\n"
)
print(f"wrote {out}")
