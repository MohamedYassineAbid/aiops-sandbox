"""inventory: reserves stock in PostgreSQL (inventory-db on the Linux VM)."""
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone

import psycopg
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.concurrency import run_in_threadpool
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

SERVICE = "inventory"
ENV = os.getenv("ENVIRONMENT", "lab")
VERSION = os.getenv("APP_VERSION", "dev")
COMMIT = os.getenv("GIT_COMMIT", "unknown")
DB_DSN = os.getenv("DB_DSN", "")
# A query that waits longer than this (lock, overload) fails fast instead of hanging the request.
DB_STATEMENT_TIMEOUT_MS = int(os.getenv("DB_STATEMENT_TIMEOUT_MS", "2000"))


class JsonFormatter(logging.Formatter):
    def format(self, record):
        doc = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "service": SERVICE,
            "environment": ENV,
            "version": VERSION,
            "msg": record.getMessage(),
        }
        doc.update(getattr(record, "fields", {}))
        return json.dumps(doc)


_h = logging.StreamHandler(sys.stdout)
_h.setFormatter(JsonFormatter())
log = logging.getLogger(SERVICE)
log.addHandler(_h)
log.setLevel(logging.INFO)
log.propagate = False


def info(msg, **f):
    log.info(msg, extra={"fields": f})


def error(msg, **f):
    log.error(msg, extra={"fields": f})


REQS = Counter("http_requests_total", "HTTP requests", ["route", "method", "status_class"])
LAT = Histogram("http_request_duration_seconds", "Request latency", ["route"],
                buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5))
# Same metric as checkout: the graph discovery (graph/discover.py) builds CALLS edges from it.
DEP = Counter("dependency_requests_total", "Calls to dependencies", ["dependency", "outcome"])
DB_UP = Gauge("inventory_db_up", "1 if the last DB connection succeeded")
Gauge("app_build_info", "Build info", ["version", "commit"]).labels(VERSION, COMMIT).set(1)
DB_UP.set(1)

app = FastAPI()


@app.middleware("http")
async def metrics_mw(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    route = request.scope["route"].path if request.scope.get("route") else "unmatched"
    if route not in ("/metrics", "/health"):
        REQS.labels(route, request.method, f"{response.status_code // 100}xx").inc()
        LAT.labels(route).observe(time.perf_counter() - start)
    return response


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def _reserve_db(sku: str, qty: int) -> None:
    with psycopg.connect(DB_DSN, connect_timeout=2,
                         options=f"-c statement_timeout={DB_STATEMENT_TIMEOUT_MS}") as conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE stock SET qty = qty - %s WHERE sku = %s AND qty >= %s RETURNING qty",
            (qty, sku, qty),
        )
        if cur.fetchone() is None:  # restock so synthetic load never empties the table
            cur.execute("UPDATE stock SET qty = 1000 WHERE sku = %s", (sku,))


@app.post("/reserve")
async def reserve(request: Request):
    body = await request.json()
    rid = request.headers.get("x-request-id", "none")
    sku, qty = body.get("sku", "SKU-1"), int(body.get("qty", 1))

    try:
        await run_in_threadpool(_reserve_db, sku, qty)
        DB_UP.set(1)
        DEP.labels("inventory-db", "ok").inc()
        info("reserved", request_id=rid, sku=sku, qty=qty)
        return {"sku": sku, "reserved": qty}
    except psycopg.errors.QueryCanceled as exc:   # statement_timeout: DB reachable but slow or locked
        DB_UP.set(1)
        DEP.labels("inventory-db", "timeout").inc()
        error("database query timed out", request_id=rid, sku=sku,
              timeout_ms=DB_STATEMENT_TIMEOUT_MS, error=str(exc)[:200])
        return JSONResponse({"error": "db_timeout"}, status_code=503)
    except psycopg.OperationalError as exc:       # cannot connect: down, refused, too many clients
        DB_UP.set(0)
        DEP.labels("inventory-db", "error").inc()
        error("database unavailable", request_id=rid, sku=sku,
              error_type=type(exc).__name__, error=str(exc)[:200])
        return JSONResponse({"error": "db_unavailable"}, status_code=503)
