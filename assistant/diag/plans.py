"""Evidence plans chosen from the alert's labels and filled from labels + the dependency graph.

The model never writes queries. Every query is either a reviewed template below or an
`evidence_metric` / `evidence_log` annotation on a reviewed alert rule (deploy/monitoring/rules-*.yaml).

Plan selection (first match wins):
  1. label `signal` (service | hostservice | host | telemetry), if set on the alert rule
  2. `namespace` and `service` labels  -> service      (a Kubernetes workload)
  3. `service` label                   -> hostservice  (e.g. PostgreSQL or a scheduled job on a VM)
  4. `host` label                      -> host
  5. otherwise                         -> default

Template variables:
  {service} {host} {namespace} {os}  alert labels
  {upstream}    services that depend on the origin, incl. itself (graph: affected_services)
  {downstream}  the origin plus what it depends on                 (graph: dependencies)
  {related}     upstream + downstream
  {hosts}       the alert's host plus hosts the origin's dependencies run on
List variables become a PromQL/LogQL regex alternation ("a|b"). A template whose variable is
empty is skipped and reported as a gap, never run with a blank matcher.
"""
import json
import re

ERR_WORDS = "(?i)(error|fatal|fail|panic|denied|invalid|refused|timeout)"

SERVICE = [
    ("metric", 'service:http_errors:ratio5m{service=~"{related}"}'),
    ("metric", 'service:http_latency:p95_5m{service=~"{related}"}'),
    ("metric", 'sum by (service, dependency, outcome) (rate(dependency_requests_total{service=~"{related}"}[5m]))'),
    ("metric", 'sum by (pod) (increase(kube_pod_container_status_restarts_total{namespace="{namespace}"}[10m]))'),
    ("metric", 'count by (service, version) (app_build_info{namespace="{namespace}"})'),
    ("metric", 'up{host=~"{hosts}"}'),
    ("log", '{service=~"{related}", level="error"}'),
    ("log", '{host=~"{hosts}"} |~ "' + ERR_WORDS + '"'),
]

HOSTSERVICE = [
    ("metric", 'node_systemd_unit_state{host=~"{hosts}", state="active"}'),
    ("metric", 'up{host=~"{hosts}"}'),
    ("metric", 'service:http_errors:ratio5m{service=~"{upstream}"}'),
    ("log", '{service="{service}"}'),
    ("log", '{host=~"{hosts}"} |~ "' + ERR_WORDS + '"'),
    ("log", '{service=~"{upstream}", level="error"}'),
]

HOST_LINUX = [
    ("metric", 'up{host="{host}"}'),
    ("metric", 'node_systemd_unit_state{host="{host}", state="active"}'),
    ("metric", '1 - avg by (host) (rate(node_cpu_seconds_total{host="{host}", mode="idle"}[5m]))'),
    ("metric", 'node_memory_MemAvailable_bytes{host="{host}"} / node_memory_MemTotal_bytes{host="{host}"}'),
    ("metric", 'min by (mountpoint) (node_filesystem_avail_bytes{host="{host}", fstype!~"tmpfs|overlay"}'
               ' / node_filesystem_size_bytes{host="{host}", fstype!~"tmpfs|overlay"})'),
    ("metric", 'service:http_errors:ratio5m{service=~"{upstream}"}'),
    ("log", '{host="{host}"} |~ "' + ERR_WORDS + '"'),
]

HOST_WINDOWS = [
    ("metric", 'up{host="{host}"}'),
    ("metric", 'windows_service_state{host="{host}", state="running"}'),
    ("metric", '1 - avg by (host) (rate(windows_cpu_time_total{host="{host}", mode="idle"}[5m]))'),
    ("metric", 'windows_os_physical_memory_free_bytes{host="{host}"} / windows_cs_physical_memory_bytes{host="{host}"}'),
    ("metric", 'service:http_errors:ratio5m{service=~"{upstream}"}'),
    ("log", '{host="{host}", level=~"(?i)error|warning"}'),
]

# Missing data: is the host down, or only one agent? Logs still arriving = host is alive.
TELEMETRY = [
    ("metric", 'up{host="{host}"}'),
    ("metric", 'up{host=~"{hosts}"}'),
    ("log", '{host="{host}"}'),
    ("metric", 'service:http_errors:ratio5m{service=~"{upstream}"}'),
]

DEFAULT = [("metric", "up"), ("log", '{level="error"}')]

PLANS = {"service": SERVICE, "hostservice": HOSTSERVICE, "host": HOST_LINUX,
         "host_windows": HOST_WINDOWS, "telemetry": TELEMETRY, "default": DEFAULT}

_VAR = re.compile(r"\{(service|host|namespace|os|upstream|downstream|related|hosts)\}")
_SAFE = re.compile(r"^[A-Za-z0-9_.:-]+$")   # label values allowed into a query


def _json(v) -> dict:
    if isinstance(v, dict):
        return v
    try:
        return json.loads(v or "{}")
    except (TypeError, ValueError):
        return {}


def _safe(values) -> list[str]:
    return [v for v in dict.fromkeys(values) if v and _SAFE.match(str(v))]


def signal_for(labels: dict) -> str:
    sig = labels.get("signal")
    if sig in PLANS:
        return sig
    if labels.get("namespace") and labels.get("service"):
        return "service"
    if labels.get("service"):
        return "hostservice"
    if labels.get("host"):
        return "host_windows" if labels.get("os") == "windows" else "host"
    return "default"


def variables(labels: dict, impact: dict) -> dict[str, str]:
    one = {k: (_safe([labels.get(k)]) or [""])[0] for k in ("service", "host", "namespace", "os")}
    upstream = _safe(impact.get("affected_services", []) + ([one["service"]] if one["service"] else []))
    downstream = _safe([one["service"]] + impact.get("dependencies", []))
    hosts = _safe([one["host"]] + impact.get("dependency_hosts", []))
    many = {"upstream": upstream, "downstream": downstream,
            "related": _safe(upstream + downstream), "hosts": hosts}
    return {**one, **{k: "|".join(v) for k, v in many.items()}}


def render(template: str, vars_: dict[str, str]) -> tuple[str | None, list[str]]:
    """Returns (query, []) or (None, [missing variable names])."""
    missing = sorted({m for m in _VAR.findall(template) if not vars_.get(m)})
    if missing:
        return None, missing
    return _VAR.sub(lambda m: vars_[m.group(1)], template), []


def build_plan(incident: dict, impact: dict) -> tuple[str, list[tuple[str, str]], list[str]]:
    """Returns (signal, [(kind, query)], gaps). The alert's own annotated evidence comes first."""
    labels = {**_json(incident.get("labels_json")),
              **{k: incident[k] for k in ("service", "host") if incident.get(k)}}
    annotations = _json(incident.get("annotations_json"))
    sig = signal_for(labels)
    vars_ = variables(labels, impact)
    steps = []
    if annotations.get("evidence_metric"):
        steps.append(("metric", annotations["evidence_metric"]))
    if annotations.get("evidence_log"):
        steps.append(("log", annotations["evidence_log"]))
    steps += PLANS[sig]
    plan, gaps, seen = [], [], set()
    for kind, tpl in steps:
        q, missing = render(tpl, vars_)
        if q is None:
            gaps.append(f"skipped {kind} query (no {', '.join(missing)} known): {tpl}")
        elif q not in seen:
            seen.add(q)
            plan.append((kind, q))
    return sig, plan, gaps
