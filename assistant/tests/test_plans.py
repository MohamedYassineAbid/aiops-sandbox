import json

from diag.plans import build_plan, render, signal_for, variables

IMPACT = {"found": True, "affected_services": ["inventory", "checkout"],
          "dependencies": ["inventory-db"], "dependency_hosts": ["linux-inventory-01"]}


def inc(labels, annotations=None, **cols):
    return {"labels_json": json.dumps(labels), "annotations_json": json.dumps(annotations or {}),
            "service": labels.get("service"), "host": labels.get("host"), **cols}


def test_signal_selection():
    assert signal_for({"namespace": "shop", "service": "checkout"}) == "service"
    assert signal_for({"service": "inventory-db", "host": "linux-inventory-01"}) == "hostservice"
    assert signal_for({"host": "h1"}) == "host"
    assert signal_for({"host": "w1", "os": "windows"}) == "host_windows"
    assert signal_for({"host": "h1", "signal": "telemetry"}) == "telemetry"
    assert signal_for({"signal": "bogus"}) == "default"


def test_service_plan_uses_graph_dependencies_and_hosts():
    sig, plan, _ = build_plan(inc({"service": "inventory", "namespace": "aiops-demo"}), IMPACT)
    assert sig == "service"
    queries = [q for _, q in plan]
    assert 'service:http_errors:ratio5m{service=~"inventory|checkout|inventory-db"}' in queries
    assert 'up{host=~"linux-inventory-01"}' in queries
    assert any(q.startswith('{host=~"linux-inventory-01"}') for k, q in plan if k == "log")
    assert not any("{" + v + "}" in q for q in queries for v in ("service", "hosts", "related"))


def test_missing_variable_skips_query_and_reports_gap():
    sig, plan, gaps = build_plan(inc({"service": "checkout", "namespace": "aiops-demo"}),
                                 {"affected_services": ["checkout"]})
    assert sig == "service"
    assert not any("host=~" in q for _, q in plan)
    assert any("no hosts known" in g for g in gaps)


def test_annotation_evidence_comes_first():
    a = {"evidence_metric": "order_sync_last_run_success", "evidence_log": '{event_source="OrderSync"}'}
    sig, plan, _ = build_plan(inc({"service": "order-sync", "host": "win-integration-01"}, a), {})
    assert sig == "hostservice"
    assert plan[0] == ("metric", "order_sync_last_run_success")
    assert plan[1] == ("log", '{event_source="OrderSync"}')


def test_unsafe_label_values_never_reach_a_query():
    v = variables({"service": 'x"} or vector(1) #', "host": "ok-host"}, {"affected_services": ['a"b']})
    assert v["service"] == "" and v["upstream"] == "" and v["hosts"] == "ok-host"


def test_render_leaves_promql_braces_alone():
    q, missing = render('sum(rate(x{host="{host}", mode="idle"}[5m]))', {"host": "h1"})
    assert q == 'sum(rate(x{host="h1", mode="idle"}[5m]))' and missing == []
