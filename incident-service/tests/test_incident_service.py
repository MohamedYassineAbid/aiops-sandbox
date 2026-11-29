import hashlib
import hmac
import json

SHA = "a" * 40
SHA2 = "b" * 40


def sign(body: bytes, secret=b"test-secret"):
    return "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()


def gh_payload(sha=SHA, created="2026-11-26T13:58:00Z", service="checkout"):
    return {
        "deployment": {"sha": sha, "environment": "lab", "payload": {"service": service}},
        "deployment_status": {"state": "success", "created_at": created},
        "repository": {"full_name": "you/hybrid-aiops-lab"},
    }


def post_gh(client, payload, delivery="d-1", signature=None, event="deployment_status"):
    body = json.dumps(payload).encode()
    headers = {"X-GitHub-Event": event, "X-GitHub-Delivery": delivery, "Content-Type": "application/json"}
    if signature is not False:
        headers["X-Hub-Signature-256"] = signature or sign(body)
    return client.post("/webhooks/github", content=body, headers=headers)


def alert(status="firing", fp="fp1", service="checkout", starts="2026-11-26T14:02:30.123456789Z",
          ends="0001-01-01T00:00:00Z", alertname="CheckoutHighErrorRate"):
    return {"status": status, "alerts": [{
        "status": status, "fingerprint": fp, "startsAt": starts, "endsAt": ends,
        "labels": {"alertname": alertname, "service": service, "severity": "page"},
        "annotations": {"summary": "x"}}]}


# ---- GitHub webhook ----
def test_signature_valid(client):
    r = post_gh(client, gh_payload())
    assert r.status_code == 202 and r.json() == {"inserted": True}


def test_signature_invalid(client):
    assert post_gh(client, gh_payload(), signature="sha256=deadbeef").status_code == 401


def test_signature_missing(client):
    assert post_gh(client, gh_payload(), signature=False).status_code == 401


def test_ping(client):
    assert post_gh(client, {"zen": "hi"}, event="ping").json() == {"ok": True}


def test_github_redelivery_idempotent(client):
    post_gh(client, gh_payload(), delivery="same")
    r = post_gh(client, gh_payload(), delivery="same")
    assert r.json() == {"inserted": False}
    assert len(client.get("/deployments").json()) == 1


def test_github_payload_as_string(client):
    p = gh_payload()
    p["deployment"]["payload"] = json.dumps({"service": "inventory"})
    post_gh(client, p, delivery="str")
    assert client.get("/deployments").json()[0]["service"] == "inventory"


# ---- simulated events ----
def sim(client, **over):
    ev = {"repository": "you/hybrid-aiops-lab", "service": "checkout", "environment": "lab",
          "commit_sha": SHA, "status": "success", "occurred_at": "2026-11-26T13:58:00Z", **over}
    return client.post("/events/deployments", json=ev)


def test_simulated_duplicate_idempotent(client):
    assert sim(client).json() == {"inserted": True}
    assert sim(client).json() == {"inserted": False}


def test_bad_sha_rejected(client):
    assert sim(client, commit_sha="abc123").status_code == 422


def test_simulated_disabled(client, monkeypatch):
    monkeypatch.setenv("ALLOW_SIMULATED", "false")
    assert sim(client).status_code == 404


# ---- alerts / incidents ----
def test_alert_refire_same_incident(client):
    for _ in range(3):
        client.post("/alerts", json=alert())
    assert len(client.get("/incidents").json()) == 1


def test_alert_resolve_then_refire(client):
    client.post("/alerts", json=alert())
    r = client.post("/alerts", json=alert(status="resolved", ends="2026-11-26T14:10:00Z"))
    assert r.json()["resolved"] == 1
    client.post("/alerts", json=alert(starts="2026-11-26T15:00:00Z"))
    incs = client.get("/incidents").json()
    assert len(incs) == 2
    assert {i["status"] for i in incs} == {"firing", "resolved"}


def test_nanosecond_timestamps_normalized(client):
    inc_id = client.post("/alerts", json=alert()).json()["opened"][0]
    assert client.get(f"/incidents/{inc_id}").json()["starts_at"] == "2026-11-26T14:02:30Z"


# ---- correlation ----
def test_context_no_deploys(client):
    inc_id = client.post("/alerts", json=alert()).json()["opened"][0]
    ctx = client.get(f"/incidents/{inc_id}/context").json()
    assert ctx["deployments"] == []
    assert "No deployments" in ctx["deployment_note"]


def test_context_deploy_found_with_minutes(client):
    sim(client, occurred_at="2026-11-26T13:58:00Z")
    inc_id = client.post("/alerts", json=alert()).json()["opened"][0]
    ctx = client.get(f"/incidents/{inc_id}/context").json()
    assert len(ctx["deployments"]) == 1
    assert ctx["deployments"][0]["minutes_before_incident"] == 4.5


def test_context_deploy_dependency(client):
    """A deploy of inventory-db is relevant to an inventory-db incident; a checkout deploy too (upstream)."""
    sim(client, service="checkout", commit_sha=SHA)
    sim(client, service="order-sync", commit_sha=SHA2)  # unrelated: must not appear
    inc_id = client.post("/alerts", json=alert(service="inventory-db", alertname="PostgresServiceDown")
                         ).json()["opened"][0]
    services = {d["service"] for d in client.get(f"/incidents/{inc_id}/context").json()["deployments"]}
    assert services == {"checkout"}


def test_context_deploy_outside_window_ignored(client):
    sim(client, occurred_at="2026-11-26T08:00:00Z")
    inc_id = client.post("/alerts", json=alert()).json()["opened"][0]
    assert client.get(f"/incidents/{inc_id}/context").json()["deployments"] == []


def test_context_unknown_service(client):
    inc_id = client.post("/alerts", json=alert(service="mystery")).json()["opened"][0]
    ctx = client.get(f"/incidents/{inc_id}/context").json()
    assert ctx["impact"]["found"] is False
