#!/usr/bin/env python3
"""Generate the Excalidraw scene for the Hybrid AIOps lab (full project overview)."""
import json
import random
import sys

random.seed(7)
FONT = 5  # Excalifont (Excalidraw >= 0.18)
CW = 0.56  # average char width factor for width estimates
els = []
_id = [0]


def nid(p="e"):
    _id[0] += 1
    return f"{p}{_id[0]}"


def base(t, x, y, w, h, **kw):
    e = {
        "id": nid(t[0]), "type": t, "x": x, "y": y, "width": w, "height": h, "angle": 0,
        "strokeColor": kw.get("stroke", "#1e1e1e"), "backgroundColor": kw.get("bg", "transparent"),
        "fillStyle": kw.get("fill", "solid"), "strokeWidth": kw.get("sw", 2),
        "strokeStyle": kw.get("style", "solid"), "roughness": kw.get("rough", 1), "opacity": kw.get("opacity", 100),
        "groupIds": [], "frameId": None, "roundness": kw.get("roundness", {"type": 3}),
        "seed": random.randint(1, 2**31), "version": 1, "versionNonce": random.randint(1, 2**31),
        "isDeleted": False, "boundElements": [], "updated": 1, "link": None, "locked": False,
    }
    els.append(e)
    return e


def text(x, y, s, fs=16, color="#1e1e1e", align="left", valign="top", container=None, w=None):
    lines = s.split("\n")
    tw = w or max(len(l) for l in lines) * fs * CW
    th = len(lines) * fs * 1.25
    e = base("text", x, y, tw, th, stroke=color, roundness=None)
    e.update({"text": s, "originalText": s, "fontSize": fs, "fontFamily": FONT, "textAlign": align,
              "verticalAlign": valign, "containerId": container, "autoResize": True, "lineHeight": 1.25})
    return e


def box(x, y, w, h, label, stroke, bg, fs=16, style="solid", sw=2, fill="solid"):
    r = base("rectangle", x, y, w, h, stroke=stroke, bg=bg, style=style, sw=sw, fill=fill)
    if label:
        lines = label.split("\n")
        th = len(lines) * fs * 1.25
        t = text(x + 6, y + (h - th) / 2, label, fs=fs, align="center", valign="middle",
                 container=r["id"], w=w - 12)
        r["boundElements"].append({"type": "text", "id": t["id"]})
    return r


def frame(x, y, w, h, label, stroke, bg="transparent", fs=18, style="dashed", sw=2):
    base("rectangle", x, y, w, h, stroke=stroke, bg=bg, style=style, sw=sw, fill="solid",
         roundness={"type": 3}, opacity=100)
    text(x + 16, y + 10, label, fs=fs, color=stroke)


def arrow(pts, color="#1e1e1e", style="solid", sw=2, head="arrow", start_head=None):
    x0, y0 = pts[0]
    rel = [[px - x0, py - y0] for px, py in pts]
    xs = [p[0] for p in rel]
    ys = [p[1] for p in rel]
    e = base("arrow", x0, y0, max(xs) - min(xs), max(ys) - min(ys), stroke=color, style=style, sw=sw,
             roundness=None)
    e.update({"points": rel, "lastCommittedPoint": None, "startBinding": None, "endBinding": None,
              "startArrowhead": start_head, "endArrowhead": head, "elbowed": False})
    return e


# ---------------- palette ----------------
BLUE = ("#1971c2", "#a5d8ff")
ORANGE = ("#e8590c", "#ffd8a8")
PURPLE = ("#6741d9", "#d0bfff")
GREEN = ("#2f9e44", "#b2f2bb")
GREY = ("#495057", "#e9ecef")
NOTE = ("#e67700", "#fff3bf")
RED = "#c92a2a"

# ---------------- title ----------------
text(40, 14, "Hybrid AIOps Monitoring & Smart Diagnosis Lab: full project", fs=36)
text(42, 62, "Kubernetes + standalone Linux & Windows · Prometheus · Loki · Alloy · GitHub deployments · "
             "Neo4j · LangGraph · Ansible · Vagrant · fault catalog", fs=16, color="#495057")

# ---------------- kind cluster ----------------
frame(40, 95, 1500, 725, 'Workstation 192.168.56.1 · kind cluster "aiops-lab" (Docker)', "#1e1e1e",
      bg="#f8f9fa", style="solid", fs=20)

# ns aiops-demo
frame(80, 150, 460, 610, "ns: aiops-demo", BLUE[0], bg="#e7f5ff")
box(110, 210, 190, 60, "loadgen\n(curl loop)", *BLUE)
box(110, 330, 190, 80, "checkout\nFastAPI :8000", *BLUE, fs=17)
box(110, 480, 190, 80, "inventory\nFastAPI :8000", *BLUE, fs=17)
box(330, 470, 190, 110, "no fault switch\nfaults injected\nfrom outside\n(chaos/faults)", *NOTE, fs=14)
box(330, 610, 190, 110, "JSON logs\n/health · /metrics\nimages\naiops-<name>:dev", *NOTE, fs=14)
arrow([(205, 270), (205, 330)])
text(215, 285, "POST /checkout", fs=14)
arrow([(205, 410), (205, 480)])
text(215, 432, "POST /reserve", fs=14)

# ns monitoring
frame(580, 150, 480, 610, "ns: monitoring", ORANGE[0], bg="#fff4e6")
box(610, 210, 190, 80, "Prometheus\nrules · 15s scrape", *ORANGE)
box(850, 210, 190, 80, "Grafana\ndashboards\n(Prom + Loki)", *ORANGE, fs=15)
box(610, 380, 190, 80, "Loki\nsingle binary", *ORANGE)
box(850, 380, 190, 80, "Alertmanager", *ORANGE)
box(850, 540, 190, 80, "Alloy\npod logs (K8s API)", *ORANGE, fs=15)
box(850, 650, 190, 95, "Loki NodePort 31000\n→ 192.168.56.1:3100\n(private IF only)", *NOTE, fs=13)
arrow([(850, 250), (800, 250)])                    # Grafana -> Prometheus
arrow([(800, 290), (860, 380)])                    # Prometheus -> Alertmanager
text(838, 318, "alerts", fs=14)
arrow([(850, 580), (800, 440)])                    # Alloy pods -> Loki
arrow([(610, 250), (300, 370)], color=ORANGE[0])  # scrape apps
text(345, 232, "scrape /metrics\n(ServiceMonitor)", fs=14, color=ORANGE[0])
text(730, 640, "Alloy push\n:3100 (hosts)", fs=14, color=GREEN[0])

# ns aiops-platform
frame(1100, 150, 420, 610, "ns: aiops-platform", PURPLE[0], bg="#f3f0ff")
box(1140, 210, 330, 100, "incident-service\nFastAPI + SQLite\n/alerts · /webhooks/github · /context", *PURPLE, fs=15)
box(1140, 390, 200, 80, "Neo4j graph\nService · Host\nBusinessFlow", *PURPLE, fs=15)
box(1360, 390, 120, 80, "graph-\ndiscovery\nCronJob 10m", *PURPLE, fs=13)
arrow([(1360, 430), (1340, 430)], color=PURPLE[0])
text(1352, 476, "reads Prometheus", fs=12, color=PURPLE[0])
box(1140, 550, 330, 120, "LangGraph assistant\nvalidate → gather evidence\n→ impact → draft report\n→ verify citations + safety",
    *PURPLE, fs=15)
arrow([(1040, 410), (1140, 280)], color=PURPLE[0])  # Alertmanager -> incident
text(1044, 290, "webhook\n/alerts", fs=13, color=PURPLE[0])
arrow([(1250, 310), (1250, 390)], color=PURPLE[0])
text(1260, 335, "impact query (READ)", fs=14, color=PURPLE[0])
arrow([(1470, 585), (1495, 585), (1495, 290), (1470, 290)], color=PURPLE[0])
text(1548, 420, "GET\n/context", fs=14, color=PURPLE[0])
arrow([(1140, 640), (1062, 640)], color=PURPLE[0])
text(1140, 698, "← read-only PromQL / LogQL (bounded)", fs=14, color=PURPLE[0])

# ---------------- VMs ----------------
base("rectangle", 40, 900, 1500, 345, stroke=GREEN[0], bg="#f4fce3")
text(935, 1180, "VirtualBox host-only 192.168.56.0/24 · Vagrant VMs", fs=16, color=GREEN[0])
base("rectangle", 80, 940, 680, 230, stroke=GREEN[0], bg="#ebfbee")
text(240, 948, "linux-inventory-01\n192.168.56.20 · Ubuntu 24.04", fs=16, color=GREEN[0])
box(110, 1020, 190, 80, "PostgreSQL\ninventory-db :5432", *GREEN, fs=15)
box(330, 1020, 190, 80, "node_exporter\n:9100 + systemd", *GREEN, fs=15)
box(560, 1020, 190, 80, "Alloy :12345\njournal + pg logs", *GREEN, fs=15)
arrow([(300, 1060), (330, 1060)], color=GREEN[0])
arrow([(205, 1100), (205, 1130), (655, 1130), (655, 1100)], color=GREEN[0])
text(370, 1136, "PostgreSQL log files", fs=13, color=GREEN[0])

base("rectangle", 820, 940, 680, 230, stroke=GREEN[0], bg="#ebfbee")
text(840, 950, "win-integration-01 · 192.168.56.30 · Windows Server 2022", fs=16, color=GREEN[0])
box(840, 1020, 190, 80, "windows_exporter\n:9182 + textfile", *GREEN, fs=15)
box(1070, 1020, 190, 80, "OrderSync task\nevery 5 min", *GREEN, fs=15)
box(1300, 1020, 190, 80, "Alloy :12345\nEvent Logs", *GREEN, fs=15)
arrow([(1070, 1060), (1030, 1060)], color=GREEN[0])
text(1033, 1003, ".prom", fs=13, color=GREEN[0])
arrow([(1165, 1100), (1165, 1130), (1395, 1130), (1395, 1100)], color=GREEN[0])
text(1190, 1136, "Event Log IDs 1000 / 1001", fs=13, color=GREEN[0])

# cross-boundary flows
arrow([(205, 560), (205, 1020)], color=BLUE[0])  # inventory -> PostgreSQL
text(215, 830, "SQL :5432\n(via Docker NAT)", fs=14, color=BLUE[0])
arrow([(610, 275), (565, 275), (565, 995), (425, 995), (425, 1020)], color=ORANGE[0])  # scrape linux
arrow([(565, 995), (935, 995), (935, 1020)], color=ORANGE[0])                          # scrape windows
text(400, 836, "pull :9100 / :9182\n(+ Alloy :12345)", fs=14, color=ORANGE[0])
arrow([(655, 1020), (655, 460)], color=GREEN[0])                                       # linux logs
arrow([(1395, 1020), (1395, 860), (720, 860), (720, 460)], color=GREEN[0])             # windows logs

# ---------------- external ----------------
box(1620, 200, 330, 100, "GitHub deployment_status\nwebhook (commit SHA)\nor scripts/simulate-deploy.sh", *GREY, fs=15)
arrow([(1620, 245), (1470, 245)], color=GREY[0])
text(1550, 255, "signed\nwebhook\n(HMAC)", fs=13, color=GREY[0])
box(1620, 560, 330, 80, "LLM provider\n(pluggable, e.g. Claude)", *GREY, fs=15)
arrow([(1470, 640), (1620, 610)], color=GREY[0])
text(1548, 648, "bounded\nevidence\npacket only", fs=13, color=GREY[0])
box(1620, 740, 330, 110, "On-call engineer\nreads report + Grafana\ndecides (no auto-remediation)", *GREY, fs=15)
arrow([(1440, 670), (1440, 790), (1620, 790)], color=PURPLE[0])
text(1452, 828, "evidence-cited\ndiagnosis report", fs=13, color=PURPLE[0])
box(1620, 960, 370, 170,
    "Ansible (workstation): make ansible-site\nhosts: PostgreSQL · node/windows_exporter\nAlloy · OrderSync task\nplatform: kind · Helm · secrets\nimages · manifests\nSSH · WinRM HTTPS · kubectl/helm",
    *GREY, fs=14)
arrow([(1620, 1050), (1500, 1050)], color=GREY[0], style="dashed")
arrow([(1785, 1130), (1785, 1222), (880, 1222), (880, 1170)], color=GREY[0], style="dashed")
arrow([(1960, 960), (1960, 875), (1500, 875), (1500, 822)], color=GREY[0], style="dashed")
text(1560, 880, "deploys the platform", fs=13, color=GREY[0])
arrow([(880, 1222), (420, 1222), (420, 1170)], color=GREY[0], style="dashed")
text(1560, 1228, "configures both hosts (DB, agents, OrderSync)", fs=13, color=GREY[0])

# ---------------- legend ----------------
frame(2010, 95, 520, 380, "Legend", "#1e1e1e", style="solid", fs=22)
rows = [(BLUE, "Kubernetes demo workload"), (ORANGE, "Observability (metrics, logs, alerts)"),
        (PURPLE, "Correlation & AI diagnosis"), (GREEN, "Standalone hosts (VirtualBox VMs)"),
        (GREY, "External: GitHub, LLM, people, Ansible"), (NOTE, "Notes / design details")]
for i, (c, label) in enumerate(rows):
    y = 145 + i * 45
    base("rectangle", 2035, y, 50, 30, stroke=c[0], bg=c[1])
    text(2100, y + 4, label, fs=17)
arrow([(2035, 420), (2085, 420)])
text(2100, 408, "data / request flow", fs=17)
arrow([(2035, 452), (2085, 452)], style="dashed", color=GREY[0])
text(2100, 440, "configuration / control", fs=17)

# ---------------- incident flow ----------------
frame(2010, 505, 520, 730, "Incident flow (what the demo proves)", RED, style="solid", fs=20)
steps = [
    "1. Failure injected: inventory fault, PostgreSQL\n    stopped, bad deploy, OrderSync failing",
    "2. Symptoms: metrics + logs with the same\n    service / host labels on every target",
    "3. Alert rule fires (e.g. 5xx > 5% for 2m)\n    → Alertmanager → incident-service",
    "4. Correlate: deployment events ±2h\n    + Neo4j impact path → business flow",
    "5. LangGraph gathers bounded evidence\n    M# metrics · L# logs · D# deploys · G1 · C1",
    "6. LLM drafts report → citations verified,\n    unsafe actions filtered, fallback if LLM down",
    "7. Human reads facts vs hypotheses\n    and decides; nothing is auto-remediated",
]
for i, s in enumerate(steps):
    y = 555 + i * 95
    box(2030, y, 480, 70, s, "#c92a2a", "#ffe3e3", fs=15)
    if i < len(steps) - 1:
        arrow([(2270, y + 70), (2270, y + 95)], color=RED)

scene = {"type": "excalidraw", "version": 2, "source": "https://excalidraw.com", "elements": els,
         "appState": {"viewBackgroundColor": "#ffffff", "gridSize": None}, "files": {}}
json.dump(scene, open(sys.argv[1], "w"), indent=1)
print(f"{len(els)} elements → {sys.argv[1]}")
