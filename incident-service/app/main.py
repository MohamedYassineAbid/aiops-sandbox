import hashlib
import json
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, Header, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest

from . import correlate, db, ts
from .github import parse_deployment_status, verify_signature

EVENTS = Counter("incident_events_total", "Events received", ["kind", "outcome"])
REQUIRED = ("repository", "service", "environment", "commit_sha", "status", "occurred_at")


def _secret() -> bytes:
    return os.getenv("GITHUB_WEBHOOK_SECRET", "").encode()


def _allow_simulated() -> bool:
    return os.getenv("ALLOW_SIMULATED", "true") == "true"


def _repo_map() -> dict:
    return json.loads(os.getenv("REPO_SERVICE_MAP", "{}"))


@asynccontextmanager
async def lifespan(_app):
    db.init()
    yield


app = FastAPI(title="incident-service", lifespan=lifespan)


def insert_deployment(rec: dict) -> bool:
    """True if inserted, False if duplicate (idempotent on dedup_key)."""
    with db.connect() as c:
        cur = c.execute(
            """INSERT OR IGNORE INTO deployments
               (dedup_key, source, repository, environment, service, commit_sha, status, occurred_at, received_at)
               VALUES (:dedup_key, :source, :repository, :environment, :service, :commit_sha, :status,
                       :occurred_at, :received_at)""", rec)
        return cur.rowcount == 1


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/webhooks/github", status_code=202)
async def github_webhook(request: Request,
                         x_hub_signature_256: str | None = Header(None),
                         x_github_event: str | None = Header(None),
                         x_github_delivery: str | None = Header(None)):
    body = await request.body()
    if not verify_signature(_secret(), body, x_hub_signature_256):
        EVENTS.labels("github", "bad_signature").inc()
        raise HTTPException(401, "bad signature")
    if x_github_event == "ping":
        return {"ok": True}
    if x_github_event != "deployment_status":
        return {"ignored": x_github_event}
    try:
        rec = parse_deployment_status(json.loads(body), x_github_delivery or "", _repo_map())
    except (KeyError, ValueError) as exc:
        EVENTS.labels("github", "invalid").inc()
        raise HTTPException(422, str(exc))
    if len(rec["commit_sha"]) != 40:
        raise HTTPException(422, "commit_sha must be 40 characters")
    inserted = insert_deployment(rec)
    EVENTS.labels("github", "inserted" if inserted else "duplicate").inc()
    return {"inserted": inserted}


@app.post("/events/deployments", status_code=202)
async def simulated_deployment(event: dict):
    if not _allow_simulated():
        raise HTTPException(404)
    missing = [k for k in REQUIRED if k not in event]
    if missing:
        raise HTTPException(422, f"missing {missing}")
    if len(str(event["commit_sha"])) != 40:
        raise HTTPException(422, "commit_sha must be 40 characters")
    clean = {k: str(event[k]) for k in REQUIRED}
    clean["occurred_at"] = ts.norm(clean["occurred_at"])
    key = hashlib.sha256(json.dumps(clean, sort_keys=True).encode()).hexdigest()
    rec = {**clean, "dedup_key": f"sim:{key}", "source": "simulated", "received_at": ts.now()}
    inserted = insert_deployment(rec)
    EVENTS.labels("simulated", "inserted" if inserted else "duplicate").inc()
    return {"inserted": inserted}


@app.post("/alerts")
async def alertmanager_webhook(payload: dict):
    now = ts.now()
    opened, resolved = [], 0
    with db.connect() as c:
        for a in payload.get("alerts", []):
            fp, labels = a["fingerprint"], a.get("labels", {})
            if a.get("status") == "firing":
                row = c.execute("SELECT id FROM incidents WHERE fingerprint=? AND status='firing'", (fp,)).fetchone()
                if row:
                    c.execute("UPDATE incidents SET updated_at=? WHERE id=?", (now, row["id"]))
                    continue
                day = datetime.now(timezone.utc).strftime("%Y%m%d")
                n = c.execute("SELECT count(*) FROM incidents WHERE id LIKE ?", (f"INC-{day}-%",)).fetchone()[0] + 1
                inc_id = f"INC-{day}-{n:04d}"
                c.execute(
                    """INSERT INTO incidents (id, fingerprint, alertname, service, host, severity, labels_json,
                       annotations_json, status, starts_at, ends_at, updated_at)
                       VALUES (?,?,?,?,?,?,?,?, 'firing', ?, NULL, ?)""",
                    (inc_id, fp, labels.get("alertname", "unknown"), labels.get("service"), labels.get("host"),
                     labels.get("severity"), json.dumps(labels), json.dumps(a.get("annotations", {})),
                     ts.norm(a["startsAt"]), now))
                opened.append(inc_id)
            else:
                ends = a.get("endsAt")
                cur = c.execute("""UPDATE incidents SET status='resolved', ends_at=?, updated_at=?
                                   WHERE fingerprint=? AND status='firing'""",
                                (ts.norm(ends) if ends else now, now, fp))
                resolved += cur.rowcount
    EVENTS.labels("alert", "processed").inc()
    return {"opened": opened, "resolved": resolved}


@app.get("/incidents")
def list_incidents(status: str | None = None, limit: int = 50):
    with db.connect() as c:
        q, args = "SELECT * FROM incidents", []
        if status:
            q, args = q + " WHERE status=?", [status]
        rows = c.execute(q + " ORDER BY starts_at DESC LIMIT ?", (*args, limit)).fetchall()
    return [dict(r) for r in rows]


@app.get("/incidents/{inc_id}")
def get_incident(inc_id: str):
    with db.connect() as c:
        row = c.execute("SELECT * FROM incidents WHERE id=?", (inc_id,)).fetchone()
    if not row:
        raise HTTPException(404)
    return dict(row)


@app.get("/deployments")
def list_deployments(service: str | None = None, limit: int = 50):
    with db.connect() as c:
        q, args = "SELECT * FROM deployments", []
        if service:
            q, args = q + " WHERE service=?", [service]
        rows = c.execute(q + " ORDER BY occurred_at DESC LIMIT ?", (*args, limit)).fetchall()
    return [dict(r) for r in rows]


@app.get("/incidents/{inc_id}/context")
def incident_context(inc_id: str):
    with db.connect() as c:
        inc = c.execute("SELECT * FROM incidents WHERE id=?", (inc_id,)).fetchone()
        if not inc:
            raise HTTPException(404)
        return correlate.build_context(dict(inc), c)
