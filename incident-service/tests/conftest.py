import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", "test-secret")
    monkeypatch.setenv("ALLOW_SIMULATED", "true")
    monkeypatch.setenv("REPO_SERVICE_MAP", '{"you/hybrid-aiops-lab": "checkout"}')
    from app import correlate, main

    def fake_impact(origin):
        graph = {
            "checkout": ["checkout"],
            "inventory": ["inventory", "checkout"],
            "inventory-db": ["inventory-db", "inventory", "checkout"],
        }
        if origin not in graph:
            return {"origin": origin, "found": False, "affected_services": [origin], "business_flows": []}
        return {"origin": origin, "found": True, "affected_services": graph[origin],
                "business_flows": ["order-placement"]}

    monkeypatch.setattr(correlate, "graph_impact", fake_impact)
    with TestClient(main.app) as c:
        yield c
