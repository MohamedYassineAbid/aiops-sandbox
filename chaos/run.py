#!/usr/bin/env python3
"""Fault catalog runner: inject a real fault from outside, measure detection, diagnosis and recovery.

  python3 chaos/run.py list
  python3 chaos/run.py run <fault> [--no-diagnose] [--dry-run]
  python3 chaos/run.py all [--tag linux] [--no-diagnose]
  python3 chaos/run.py inject <fault>        # manual: inject + arm auto-revert, no measurement
  python3 chaos/run.py revert <fault>        # manual or emergency revert

One `run`:
  1. refuse if an expected alert is already firing (the measurement would be meaningless)
  2. arm a host-side auto-revert (systemd timer / scheduled task / detached sleep), then inject
  3. poll Prometheus ALERTS until an expected alert fires          -> time to detect (TTD)
  4. find the incident in incident-service and run the assistant   -> diagnosis check
  5. revert, cancel the auto-revert, wait until the alerts resolve  -> time to resolve (TTR)
  6. append a row to chaos/results/runs.csv and save the run JSON (+ report in docs/incidents/)

Faults run on hosts through Ansible ad-hoc (ansible/ inventory) or locally (kubectl) for `local`.
Needs `make pf` running (Prometheus :9090, incident-service :8081, assistant :8082).
"""
import argparse
import base64
import csv
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
FAULTS = ROOT / "chaos" / "faults"
STATE = ROOT / "chaos" / ".state"
RESULTS = ROOT / "chaos" / "results"
PROM = os.getenv("PROM_URL", "http://localhost:9090")
INC = os.getenv("INCIDENT_URL", "http://localhost:8081")
ASSIST = os.getenv("ASSISTANT_URL", "http://localhost:8082")
POLL = int(os.getenv("CHAOS_POLL_SECONDS", "15"))
JINJA = re.compile(r"\{\{|\{%|\{#")       # Ansible would template these: refuse instead of surprising


# ---------- helpers ----------
def now() -> float:
    return time.time()


def iso(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def seconds(v) -> int:
    if isinstance(v, (int, float)):
        return int(v)
    m = re.fullmatch(r"(\d+)\s*([smh]?)", str(v).strip())
    if not m:
        raise ValueError(f"bad duration {v!r}")
    return int(m.group(1)) * {"": 1, "s": 1, "m": 60, "h": 3600}[m.group(2)]


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def http_json(url: str, data: dict | None = None, timeout: int = 15):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def load(fid: str) -> dict:
    p = FAULTS / f"{fid}.yaml"
    if not p.exists():
        sys.exit(f"unknown fault '{fid}' (see: python3 chaos/run.py list)")
    try:
        f = yaml.safe_load(p.read_text())
    except yaml.YAMLError as exc:
        sys.exit(f"{p}: invalid YAML: {exc}")
    f.setdefault("id", fid)
    for s in f["steps"]:
        for k in ("inject", "revert"):
            if s.get(k) and JINJA.search(s[k]):
                sys.exit(f"{fid}: step {k} contains '{{{{', '{{%' or '{{#', which Ansible would template")
    return f


def all_faults() -> list[dict]:
    return [load(p.stem) for p in sorted(FAULTS.glob("*.yaml"))]


# ---------- execution on targets ----------
_windows_hosts: set[str] | None = None


def is_windows(host: str) -> bool:
    global _windows_hosts
    if _windows_hosts is None:
        out = subprocess.run(["ansible-inventory", "--list"], cwd=ROOT / "ansible",
                             capture_output=True, text=True, check=True).stdout
        _windows_hosts = set(json.loads(out).get("windows_hosts", {}).get("hosts", []))
    return host in _windows_hosts


def execute(target: str, cmd: str, dry: bool = False, check: bool = True) -> str:
    if dry:
        log(f"  (dry-run) {target}: {cmd.strip()}")
        return ""
    if target == "local":
        p = subprocess.run(["bash", "-c", cmd], cwd=ROOT, capture_output=True, text=True)
    else:
        module = "ansible.windows.win_shell" if is_windows(target) else "ansible.builtin.shell"
        p = subprocess.run(["ansible", target, "-m", module, "-a", json.dumps({"_raw_params": cmd})],
                           cwd=ROOT / "ansible", capture_output=True, text=True)
    out = (p.stdout + p.stderr).strip()
    if p.returncode != 0 and check:
        raise RuntimeError(f"{target}: command failed (rc={p.returncode}):\n{out}")
    return out


def arm_auto_revert(fid: str, i: int, step: dict, after: int, dry: bool) -> None:
    """Safety net that undoes the fault even if this runner dies."""
    name = f"chaos-revert-{fid}-{i}"
    target, revert = step["target"], step["revert"]
    if target == "local":
        if dry:
            return log(f"  (dry-run) local auto-revert in {after}s")
        STATE.mkdir(parents=True, exist_ok=True)
        p = subprocess.Popen(["bash", "-c", f"sleep {after}; {revert}"], cwd=ROOT, start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        (STATE / f"{name}.pid").write_text(str(p.pid))
    elif is_windows(target):
        enc = base64.b64encode(revert.encode("utf-16-le")).decode()
        execute(target, (
            f"$a = New-ScheduledTaskAction -Execute powershell.exe -Argument '-NoProfile -EncodedCommand {enc}'; "
            f"$t = New-ScheduledTaskTrigger -Once -At (Get-Date).AddSeconds({after}); "
            f"Register-ScheduledTask -TaskName '{name}' -Action $a -Trigger $t -User SYSTEM -RunLevel Highest -Force "
            f"| Out-Null"), dry)
    else:
        enc = base64.b64encode(revert.encode()).decode()   # base64: no quoting or $-expansion surprises
        execute(target, (f"systemctl stop {name}.timer 2>/dev/null; systemctl reset-failed {name}.service "
                         f"2>/dev/null; systemd-run --quiet --unit={name} --on-active={after} "
                         f"/bin/bash -c 'echo {enc} | base64 -d | bash'"), dry)


def cancel_auto_revert(fid: str, i: int, step: dict, dry: bool) -> None:
    name = f"chaos-revert-{fid}-{i}"
    target = step["target"]
    if target == "local":
        pid = STATE / f"{name}.pid"
        if pid.exists() and not dry:
            try:
                os.killpg(int(pid.read_text()), signal.SIGTERM)
            except (ProcessLookupError, ValueError):
                pass
            pid.unlink()
    elif is_windows(target):
        execute(target, f"Unregister-ScheduledTask -TaskName '{name}' -Confirm:$false -ErrorAction SilentlyContinue",
                dry, check=False)
    else:
        execute(target, f"systemctl stop {name}.timer 2>/dev/null; true", dry, check=False)


def inject(f: dict, dry: bool = False) -> None:
    after = seconds(f.get("safety", {}).get("auto_revert_after", "15m"))
    for i, s in enumerate(f["steps"]):
        if s.get("revert"):
            arm_auto_revert(f["id"], i, s, after, dry)
        log(f"inject [{s['target']}] {s.get('name', '')}".rstrip())
        out = execute(s["target"], s["inject"], dry)
        if out:
            log("  " + out.splitlines()[-1][:200])


def revert(f: dict, dry: bool = False) -> list[str]:
    errors = []
    for i, s in reversed(list(enumerate(f["steps"]))):
        if not s.get("revert"):
            continue
        log(f"revert [{s['target']}] {s.get('name', '')}".rstrip())
        try:
            execute(s["target"], s["revert"], dry)
        except RuntimeError as exc:
            errors.append(str(exc))
            log(f"  REVERT FAILED (auto-revert stays armed): {exc}")
            continue
        cancel_auto_revert(f["id"], i, s, dry)
    return errors


# ---------- observation ----------
def firing(alerts: list[str]) -> list[str]:
    q = 'ALERTS{alertstate="firing", alertname=~"%s"}' % "|".join(map(re.escape, alerts))
    data = http_json(f"{PROM}/api/v1/query?" + urllib.parse.urlencode({"query": q}))
    return sorted({r["metric"]["alertname"] for r in data["data"]["result"]})


def wait_for(pred, timeout: int, what: str):
    end = now() + timeout
    while now() < end:
        try:
            v = pred()
            if v:
                return v
        except Exception as exc:     # endpoint hiccup: keep polling, but say so
            log(f"  poll error ({what}): {type(exc).__name__}: {exc}")
        time.sleep(POLL)
    return None


def find_incident(alerts: list[str], since: float) -> dict | None:
    for inc in http_json(f"{INC}/incidents?limit=50"):
        started = datetime.fromisoformat(inc["starts_at"].replace("Z", "+00:00")).timestamp()
        if inc["alertname"] in alerts and started >= since - 120:
            return inc
    return None


def check_report(f: dict, result: dict) -> list[str]:
    """Returns failed expectations about the diagnosis."""
    exp, rep = f.get("expect", {}), result["report"]
    fails = []
    hyps = [h["text"].lower() for h in rep.get("hypotheses", [])]
    keys = [k.lower() for k in exp.get("root_cause", [])]
    result["top1"] = bool(hyps[:1] and any(k in hyps[0] for k in keys)) if keys else None
    result["top3"] = bool(any(k in h for h in hyps[:3] for k in keys)) if keys else None
    if keys and not result["top3"]:
        fails.append(f"root cause {keys} not in top-3 hypotheses")
    if exp.get("report_status") and rep.get("status") != exp["report_status"]:
        fails.append(f"report status {rep.get('status')} != {exp['report_status']}")
    text = json.dumps(rep).lower()
    for bad in exp.get("report_must_not_contain", []):
        if bad.lower() in text:
            fails.append(f"report contains forbidden text {bad!r}")
    return fails


def diagnose(inc_id: str) -> dict:
    res = http_json(f"{ASSIST}/diagnose", {"incident_id": inc_id}, timeout=180)
    out = ROOT / "docs" / "incidents"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{inc_id}.json").write_text(json.dumps(res, indent=2))
    (out / f"{inc_id}.md").write_text(res["markdown"])
    return res


# ---------- run ----------
def run(f: dict, do_diag: bool = True, dry: bool = False) -> dict:
    exp = f["expect"]
    alerts = exp["alerts"]
    within, resolve_within = seconds(exp.get("within", "5m")), seconds(exp.get("resolve_within", "10m"))
    row = {"run_at": iso(now()), "fault": f["id"], "expected_alerts": "|".join(alerts),
           "detected_alert": "", "ttd_s": "", "incident_id": "", "signal": "", "report_status": "",
           "top1": "", "top3": "", "ttr_s": "", "result": "", "notes": ""}
    log(f"=== {f['id']}: {f.get('description', '')}")
    if dry:
        inject(f, dry=True)
        revert(f, dry=True)
        return row
    already = firing(alerts)
    if already:
        row.update(result="skipped", notes=f"already firing before inject: {already}")
        log(f"skip: {already} already firing")
        return record(row, f, {})
    fails, detail = [], {}
    t0 = now()
    try:
        inject(f)
        row["injected_at"] = iso(t0)
        for d in f.get("record_deploy", []) or []:
            record_deploy(d)
        log(f"waiting up to {within}s for {alerts}")
        got = wait_for(lambda: firing(alerts), within, "alerts")
        if not got:
            fails.append(f"no expected alert within {within}s")
        else:
            row.update(detected_alert="|".join(got), ttd_s=round(now() - t0))
            log(f"DETECTED {got} after {row['ttd_s']}s")
            inc = wait_for(lambda: find_incident(alerts, t0), 180, "incident")
            if not inc:
                fails.append("alert fired but no incident in incident-service within 180s")
            else:
                row["incident_id"] = inc["id"]
                if do_diag:
                    log(f"diagnosing {inc['id']}")
                    detail = diagnose(inc["id"])
                    row.update(signal=detail.get("signal") or "", report_status=detail["report"]["status"])
                    view = {"report": detail["report"]}
                    fails += check_report(f, view)
                    row.update(top1=view["top1"], top3=view["top3"])
                    log(f"report status={row['report_status']} top1={row['top1']} top3={row['top3']}")
    except KeyboardInterrupt:
        fails.append("interrupted")
        log("interrupted: reverting")
    except Exception as exc:          # inject failed, endpoint down...: still revert and record
        fails.append(f"error: {type(exc).__name__}: {str(exc).splitlines()[0][:200]}")
        log(f"error: {exc}")
    finally:
        t_rev = now()
        rev_errors = revert(f)
        fails += [f"revert failed: {e.splitlines()[0]}" for e in rev_errors]
    if row["detected_alert"] and not rev_errors:
        log(f"waiting up to {resolve_within}s for alerts to resolve")
        if wait_for(lambda: not firing(alerts), resolve_within, "resolve"):
            row["ttr_s"] = round(now() - t_rev)
            log(f"RESOLVED after {row['ttr_s']}s")
        else:
            fails.append(f"alerts still firing {resolve_within}s after revert")
    row.update(result="pass" if not fails else "fail", notes="; ".join(fails))
    log(f"RESULT {row['result'].upper()} {row['notes']}")
    return record(row, f, detail)


def record_deploy(service: str) -> None:
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if len(sha) != 40:
        sha = "0" * 40     # no commits yet; the deploy is still recorded and correlated by time
        log("  note: no git commit, recording deployment with a zero SHA")
    res = http_json(f"{INC}/events/deployments", {
        "repository": "local/hybrid-aiops-lab", "service": service, "environment": "lab",
        "commit_sha": sha, "status": "success", "occurred_at": iso(now())})
    log(f"  recorded deployment of {service}: {res}")


def record(row: dict, f: dict, detail: dict) -> dict:
    RESULTS.mkdir(parents=True, exist_ok=True)
    csv_path = RESULTS / "runs.csv"
    fields = list(row.keys())
    new = not csv_path.exists()
    with csv_path.open("a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(row)
    stamp = row["run_at"].replace(":", "")
    (RESULTS / f"{stamp}-{f['id']}.json").write_text(json.dumps(
        {"row": row, "fault": f, "report": detail.get("report"), "evidence_ids":
         [e["id"] for e in detail.get("evidence", [])]}, indent=2))
    return row


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["list", "run", "all", "inject", "revert"])
    ap.add_argument("fault", nargs="?")
    ap.add_argument("--tag", help="with 'all': only faults carrying this tag")
    ap.add_argument("--no-diagnose", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="print the commands, run nothing")
    a = ap.parse_args()

    if a.action == "list":
        for f in all_faults():
            targets = ",".join(sorted({s["target"] for s in f["steps"]}))
            print(f"{f['id']:<28} {targets:<34} -> {', '.join(f['expect']['alerts']):<40} {f.get('description', '')}")
        return 0
    if a.action == "all":
        rows = [run(f, not a.no_diagnose, a.dry_run) for f in all_faults()
                if not a.tag or a.tag in f.get("tags", [])]
        print("\nfault                        result  ttd_s  ttr_s  top3   notes")
        for r in rows:
            print(f"{r['fault']:<28} {r['result']:<7} {str(r['ttd_s']):<6} {str(r['ttr_s']):<6} "
                  f"{str(r['top3']):<6} {r['notes']}")
        return 0 if all(r["result"] in ("pass", "skipped", "") for r in rows) else 1
    if not a.fault:
        ap.error(f"{a.action} needs a fault id")
    f = load(a.fault)
    if a.action == "inject":
        inject(f, a.dry_run)
        log(f"injected. Undo with: python3 chaos/run.py revert {f['id']}  "
            f"(auto-revert in {f.get('safety', {}).get('auto_revert_after', '15m')})")
        return 0
    if a.action == "revert":
        return 1 if revert(f, a.dry_run) else 0
    return 0 if run(f, not a.no_diagnose, a.dry_run)["result"] in ("pass", "") else 1


if __name__ == "__main__":
    sys.exit(main())
