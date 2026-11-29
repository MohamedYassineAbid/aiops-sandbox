"""Fixture packets for the scenarios. Replace with recorded evidence from your lab
(scripts/diagnose.sh saves each run as docs/incidents/<id>.json) once the scenarios run end to end."""
import pytest

from diag import graph as G
from diag import tools
from diag.state import Claim, DiagnosisReport, Evidence, Hypothesis

BASE_INC = {"id": "INC-TEST-0001", "alertname": "CheckoutHighErrorRate", "service": "checkout",
            "host": None, "severity": "page", "status": "firing",
            "labels_json": '{"alertname": "CheckoutHighErrorRate", "service": "checkout", "namespace": "aiops-demo"}',
            "annotations_json": "{}",
            "starts_at": "2026-11-26T14:04:30Z", "ends_at": None}
IMPACT = {"origin": "checkout", "found": True, "affected_services": ["checkout"],
          "business_flows": ["order-placement"]}


def make_context(deployments=(), impact=IMPACT, alertname="CheckoutHighErrorRate"):
    return {"incident": {**BASE_INC, "alertname": alertname}, "impact": impact,
            "deployments": list(deployments),
            "expected_hosts": ["linux-inventory-01", "win-integration-01"]}


class FakeTools:
    """Stands in for Prometheus/Loki/incident-service."""

    def __init__(self, context, metric_summary="checkout: max=0.31", log_lines=None,
                 missing_hosts=(), fail_queries=False):
        self.context, self.metric_summary = context, metric_summary
        self.log_lines = log_lines if log_lines is not None else [
            {"ts": "1", "labels": {"service": "inventory"}, "line": '{"msg":"database unavailable"}'}]
        self.missing_hosts, self.fail_queries = list(missing_hosts), fail_queries

    def get_context(self, _id):
        return self.context

    def prom_range(self, eid, q, s, e, step="30s"):
        if self.fail_queries:
            raise RuntimeError("prometheus down")
        return Evidence(id=eid, kind="metric", source="prometheus", query=q, window=(s, e),
                        summary=self.metric_summary, data=[])

    def loki_lines(self, eid, q, s, e, limit=30):
        if self.fail_queries:
            raise RuntimeError("loki down")
        summ = f"{len(self.log_lines)} lines" if self.log_lines else "NO log lines matched in the window"
        return Evidence(id=eid, kind="log", source="loki", query=q, window=(s, e), summary=summ,
                        data=self.log_lines)

    def coverage(self, eid, expected, at):
        summ = ("all expected hosts reporting" if not self.missing_hosts
                else f"NOT REPORTING (state unknown): {', '.join(self.missing_hosts)}")
        return Evidence(id=eid, kind="coverage", source="prometheus", query="up", window=(at, at),
                        summary=summ, data={"missing": self.missing_hosts})


class FakeLLM:
    """Returns a canned report, and records the prompt it was given."""

    def __init__(self, report=None, raise_exc=None):
        self.report, self.raise_exc, self.messages = report, raise_exc, None

    def with_structured_output(self, _schema):
        return self

    def invoke(self, messages):
        self.messages = messages
        if self.raise_exc:
            raise self.raise_exc
        return self.report


def good_report(**over):
    base = dict(
        summary="Checkout errors caused by inventory failures.",
        timeline=[Claim(text="errors start", evidence_ids=["M1"])],
        observations=[Claim(text="inventory logs database unavailable", evidence_ids=["L1"])],
        hypotheses=[Hypothesis(text="inventory cannot reach inventory-db", evidence_ids=["M2", "L1"],
                               confidence="high", how_to_verify="query inventory error ratio")],
        impact=Claim(text="order-placement affected", evidence_ids=["G1"]),
        deployment_assessment="No deployment evidence exists in the window.",
        safe_checks=["Review inventory error logs in Grafana Explore"],
    )
    base.update(over)
    return DiagnosisReport(**base)


@pytest.fixture()
def run(monkeypatch):
    def _run(fake_tools, fake_llm):
        for name in ("get_context", "prom_range", "loki_lines", "coverage"):
            monkeypatch.setattr(tools, name, getattr(fake_tools, name))
        monkeypatch.setattr(G, "make_llm", lambda: fake_llm)
        return G.build_graph().invoke({"incident_id": "INC-TEST-0001"})
    return _run
