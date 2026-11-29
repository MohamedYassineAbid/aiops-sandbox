import hashlib
import hmac
import json

from . import ts


def verify_signature(secret: bytes, body: bytes, header: str | None) -> bool:
    """GitHub sends X-Hub-Signature-256: sha256=<hex HMAC of the raw body>."""
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header)


def parse_deployment_status(payload: dict, delivery_id: str, repo_service_map: dict) -> dict:
    dep, st = payload["deployment"], payload["deployment_status"]
    repo = payload["repository"]["full_name"]
    extra = dep.get("payload") or {}
    if isinstance(extra, str):  # GitHub may send the payload as a JSON string
        extra = json.loads(extra or "{}")
    service = extra.get("service") or repo_service_map.get(repo)
    if not service:
        raise ValueError(f"cannot map repository {repo} to a service")
    return {
        "dedup_key": f"github:{delivery_id}",
        "source": "github",
        "repository": repo,
        "environment": dep["environment"],
        "service": service,
        "commit_sha": dep["sha"],
        "status": st["state"],
        "occurred_at": ts.norm(st["created_at"]),
        "received_at": ts.now(),
    }
