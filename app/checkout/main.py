"""checkout: customer entry point of the order-placement flow."""
import json
import logging
import os
import sys
import time
import uuid
from datetime import datetime, timezone

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

SERVICE = "checkout"
ENV = os.getenv("ENVIRONMENT", "lab")
VERSION = os.getenv("APP_VERSION", "dev")
COMMIT = os.getenv("GIT_COMMIT", "unknown")
INVENTORY_URL = os.getenv("INVENTORY_URL", "http://inventory.aiops-demo.svc.cluster.local")
INVENTORY_TIMEOUT = float(os.getenv("INVENTORY_TIMEOUT_SECONDS", "1.0"))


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


# No 'service' label: the ServiceMonitor adds service/namespace/pod as target labels.
REQS = Counter("http_requests_total", "HTTP requests", ["route", "method", "status_class"])
LAT = Histogram("http_request_duration_seconds", "Request latency", ["route"],
                buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5))
DEP = Counter("dependency_requests_total", "Calls to dependencies", ["dependency", "outcome"])
Gauge("app_build_info", "Build info", ["version", "commit"]).labels(VERSION, COMMIT).set(1)

app = FastAPI()
client = httpx.AsyncClient(timeout=INVENTORY_TIMEOUT)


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
    # Deliberately does NOT check inventory: a dependency outage must not make
    # Kubernetes restart or unroute checkout (avoids cascading restarts).
    return {"status": "ok"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/checkout")
async def checkout(request: Request):
    rid = request.headers.get("x-request-id") or str(uuid.uuid4())
    order_id = f"ORD-{uuid.uuid4().hex[:8]}"
    try:
        r = await client.post(f"{INVENTORY_URL}/reserve", json={"sku": "SKU-1", "qty": 1},
                              headers={"x-request-id": rid})
        if r.status_code >= 500:
            DEP.labels("inventory", "error").inc()
            error("inventory returned error", request_id=rid, order_id=order_id,
                  dependency="inventory", upstream_status=r.status_code)
            return JSONResponse({"error": "inventory_unavailable"}, status_code=502)
        DEP.labels("inventory", "ok").inc()
        info("order placed", request_id=rid, order_id=order_id)
        return {"order_id": order_id}
    except httpx.TimeoutException:
        DEP.labels("inventory", "timeout").inc()
        error("inventory timeout", request_id=rid, order_id=order_id,
              dependency="inventory", timeout_s=INVENTORY_TIMEOUT)
        return JSONResponse({"error": "inventory_timeout"}, status_code=504)
    except httpx.HTTPError as exc:
        DEP.labels("inventory", "error").inc()
        error("inventory connection error", request_id=rid, dependency="inventory",
              error=str(exc)[:200])
        return JSONResponse({"error": "inventory_unreachable"}, status_code=502)
