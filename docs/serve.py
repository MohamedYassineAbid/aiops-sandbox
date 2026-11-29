#!/usr/bin/env python3
"""
Minimal docs server for hybrid-aiops-lab.
Serves the project's markdown files (README, docs/, chaos/) rendered in the browser via marked.js.
Run:  python3 docs/serve.py            (HOST=0.0.0.0 to share it on your network)
Then open: http://localhost:8765
"""

import http.server
import json
import os
import urllib.parse
from pathlib import Path

DOCS_DIR = Path(__file__).parent
ROOT = DOCS_DIR.parent
HOST = os.getenv("HOST", "127.0.0.1")   # docs describe the lab: local only by default
PORT = int(os.getenv("PORT", "8765"))

# Ordered sidebar entries: (label, path relative to the repo root). The first one is the home page.
SIDEBAR = [
    ("Project README",     "README.md"),
    ("Resume at Part 4",   "docs/RESUME_PART4.md"),
    ("Next Steps",         "docs/NEXT_STEPS.md"),
    ("Learning Path",      "docs/LEARNING_PATH.md"),
    ("Learning Resources", "docs/LEARNING_RESOURCES.md"),
    ("Fault Catalog",      "chaos/README.md"),
    ("Runbook",            "docs/runbook.md"),
    ("Alerts",             "docs/alerts.md"),
    ("Targets",            "docs/targets.md"),
    ("Security",           "docs/security.md"),
    ("Decisions",          "docs/decisions.md"),
    ("Limitations",        "docs/limitations.md"),
    ("Versions",           "docs/versions.md"),
    ("Demo Results",       "docs/demo-results.md"),
    ("Assistant Eval",     "docs/assistant-eval.md"),
    ("Sample Incident",    "docs/sample-incident.md"),
]
IMAGE_TYPES = {".png": "image/png", ".svg": "image/svg+xml", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".gif": "image/gif"}

HTML_SHELL = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hybrid AIOps Lab — Docs</title>
<script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
<style>
  *,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
  :root{
    --bg:#0f1117;--sidebar-bg:#161b22;--accent:#58a6ff;
    --text:#c9d1d9;--muted:#8b949e;--border:#30363d;
    --code-bg:#1e2530;--sidebar-w:260px;
  }
  body{display:flex;height:100vh;overflow:hidden;font-family:system-ui,sans-serif;
       background:var(--bg);color:var(--text);font-size:15px}

  /* ── Sidebar ── */
  nav{
    width:var(--sidebar-w);min-width:var(--sidebar-w);
    background:var(--sidebar-bg);border-right:1px solid var(--border);
    display:flex;flex-direction:column;overflow:hidden;
  }
  .nav-header{
    padding:18px 16px 12px;
    font-size:13px;font-weight:700;letter-spacing:.06em;
    color:var(--muted);text-transform:uppercase;border-bottom:1px solid var(--border);
  }
  .nav-links{overflow-y:auto;flex:1;padding:8px 0}
  .nav-links a{
    display:block;padding:8px 18px;color:var(--text);text-decoration:none;
    border-left:3px solid transparent;font-size:14px;white-space:nowrap;overflow:hidden;
    text-overflow:ellipsis;transition:background .15s,color .15s;
  }
  .nav-links a:hover{background:rgba(88,166,255,.08);color:var(--accent)}
  .nav-links a.active{
    color:var(--accent);border-left-color:var(--accent);
    background:rgba(88,166,255,.12);
  }

  /* ── Content ── */
  main{flex:1;overflow-y:auto;padding:40px 48px}
  #content{max-width:820px;margin:0 auto}

  /* ── Markdown styles ── */
  #content h1,#content h2,#content h3,#content h4{
    color:#e6edf3;margin:1.6em 0 .6em;line-height:1.3;
  }
  #content h1{font-size:1.9em;border-bottom:1px solid var(--border);padding-bottom:.4em}
  #content h2{font-size:1.4em;border-bottom:1px solid var(--border);padding-bottom:.3em}
  #content h3{font-size:1.1em}
  #content p{line-height:1.75;margin:.7em 0}
  #content a{color:var(--accent);text-decoration:none}
  #content a:hover{text-decoration:underline}
  #content ul,#content ol{padding-left:1.5em;margin:.6em 0}
  #content li{margin:.3em 0;line-height:1.65}
  #content code{
    background:var(--code-bg);border-radius:4px;
    padding:.15em .4em;font-size:.88em;font-family:"SFMono-Regular",Consolas,monospace;
    color:#e3b77a;
  }
  #content pre{
    background:var(--code-bg);border:1px solid var(--border);
    border-radius:8px;padding:16px 20px;overflow-x:auto;margin:1em 0;
  }
  #content pre code{background:none;padding:0;color:#e3b77a;font-size:.87em}
  #content blockquote{
    border-left:4px solid var(--accent);margin:1em 0;
    padding:.5em 1em;background:rgba(88,166,255,.06);border-radius:0 6px 6px 0;
    color:var(--muted);
  }
  #content table{
    border-collapse:collapse;width:100%;margin:1em 0;font-size:.9em;
  }
  #content th,#content td{
    border:1px solid var(--border);padding:8px 12px;text-align:left;
  }
  #content th{background:var(--sidebar-bg);color:#e6edf3;font-weight:600}
  #content tr:nth-child(even){background:rgba(255,255,255,.025)}
  #content img{max-width:100%;border-radius:6px;margin:1em 0}
  #content hr{border:none;border-top:1px solid var(--border);margin:1.5em 0}

  #loading{color:var(--muted);padding:40px 0}
</style>
</head>
<body>
<nav>
  <div class="nav-header">📋 Hybrid AIOps Lab</div>
  <div class="nav-links" id="nav"></div>
</nav>
<main>
  <div id="content"><p id="loading">Loading…</p></div>
</main>

<script>
const SIDEBAR = __SIDEBAR_JSON__;

function buildNav(active) {
  const nav = document.getElementById('nav');
  nav.innerHTML = SIDEBAR.map(([label, file]) =>
    `<a href="#${file}" class="${file===active?'active':''}">${label}</a>`
  ).join('');
}

async function loadDoc(file) {
  document.getElementById('content').innerHTML = '<p id="loading">Loading…</p>';
  buildNav(file);
  try {
    const res = await fetch('/md/' + encodeURIComponent(file));
    if (!res.ok) throw new Error(res.statusText);
    const text = await res.text();
    const content = document.getElementById('content');
    content.innerHTML = marked.parse(text);
    fixRelative(content, file);
    document.querySelector('main').scrollTop = 0;
  } catch(e) {
    document.getElementById('content').innerHTML =
      `<p style="color:#f85149">Could not load ${file}: ${e.message}</p>`;
  }
}

// Links and images in markdown are relative to the file (README uses docs/..., docs use ../chaos/...).
// Resolve them against the file's own path: known docs open in the reader, images go to /asset/.
function resolvePath(file, rel) {
  return new URL(rel, 'http://repo/' + file).pathname.slice(1);
}
function fixRelative(root, file) {
  const known = SIDEBAR.map(x => x[1]);
  root.querySelectorAll('a[href]').forEach(a => {
    const href = a.getAttribute('href');
    if (/^([a-z]+:|#|[/])/i.test(href)) return;            // absolute, external or in-page
    const [path, anchor] = href.split('#');
    const target = resolvePath(file, path);
    if (known.includes(target)) a.setAttribute('href', '#' + target);
    else { a.removeAttribute('href'); a.title = target + ' (not in the docs reader)'; }
  });
  root.querySelectorAll('img[src]').forEach(img => {
    const src = img.getAttribute('src');
    if (!/^([a-z]+:|[/])/i.test(src)) img.src = '/asset/' + resolvePath(file, src);
  });
}

function routeFromHash() {
  const hash = decodeURIComponent(location.hash.slice(1));
  const valid = SIDEBAR.map(x=>x[1]);
  return valid.includes(hash) ? hash : SIDEBAR[0][1];
}

window.addEventListener('hashchange', () => loadDoc(routeFromHash()));
buildNav(routeFromHash());
loadDoc(routeFromHash());
</script>
</body>
</html>
"""

class Handler(http.server.BaseHTTPRequestHandler):

    def log_message(self, fmt, *args):
        print(f"  {self.address_string()} {fmt % args}")

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(parsed.path)

        if path == "/" or path == "/index.html":
            sidebar_json = json.dumps([[lbl, f] for lbl, f in SIDEBAR])
            html = HTML_SHELL.replace("__SIDEBAR_JSON__", sidebar_json)
            self._respond(200, "text/html; charset=utf-8", html.encode())

        elif path.startswith("/md/"):
            filename = path[4:]  # strip /md/
            # Security: allow only the sidebar files, no path traversal
            allowed = {f for _, f in SIDEBAR}
            if filename not in allowed:
                self._respond(403, "text/plain", b"Forbidden")
                return
            filepath = ROOT / filename
            if not filepath.exists():
                self._respond(404, "text/plain", b"Not found")
                return
            self._respond(200, "text/plain; charset=utf-8", filepath.read_bytes())

        elif path.startswith("/asset/") or path.startswith("/diagrams/"):
            # Images only, and only from docs/diagrams (README links them as docs/diagrams/...)
            rel = path[len("/asset/"):] if path.startswith("/asset/") else "docs" + path
            filepath = (ROOT / rel).resolve()
            try:
                filepath.relative_to((DOCS_DIR / "diagrams").resolve())
            except ValueError:
                self._respond(403, "text/plain", b"Forbidden")
                return
            ctype = IMAGE_TYPES.get(filepath.suffix.lower())
            if not ctype:
                self._respond(403, "text/plain", b"Forbidden")
                return
            if not filepath.exists():
                self._respond(404, "text/plain", b"Not found")
                return
            self._respond(200, ctype, filepath.read_bytes())

        else:
            self._respond(404, "text/plain", b"Not found")

    def _respond(self, code, content_type, body):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    server = http.server.HTTPServer((HOST, PORT), Handler)
    print(f"Docs server running at http://{'localhost' if HOST == '127.0.0.1' else HOST}:{PORT}")
    print("Press Ctrl+C to stop.\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
