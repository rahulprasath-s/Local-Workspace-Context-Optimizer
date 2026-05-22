from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse
import errno
import json
import os
import socket

from .anthropic_api import AnthropicGateway
from .capsule import build_local_capsule, validate_capsule_shape
from .config import OptimizerConfig, ensure_sync_dir, env_source, load_config
from .io import read_json, write_json
from .metrics import append_usage_event, load_usage_events, summarize_usage
from .scanner import scan_workspace
from .sources import (
    add_context_source,
    list_context_sources,
    remove_context_source,
    resolve_source_path,
    slugify_name,
)


def run_ui(root: str | os.PathLike[str], host: str = "127.0.0.1", port: int = 8765) -> None:
    server = LwcoUiServer((host, port), LwcoUiHandler, Path(root).expanduser().resolve())
    print(f"LWCO UI running at http://{host}:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()


def pick_port(host: str, preferred_port: int) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, preferred_port))
        except OSError as exc:
            if exc.errno == errno.EADDRINUSE:
                return 0
            raise
    return preferred_port


class LwcoUiServer(ThreadingHTTPServer):
    def __init__(self, server_address: tuple[str, int], handler: type[BaseHTTPRequestHandler], root: Path) -> None:
        host, port = server_address
        super().__init__((host, pick_port(host, port)), handler)
        self.root = root


class LwcoUiHandler(BaseHTTPRequestHandler):
    server: LwcoUiServer

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/":
            self.send_html(UI_HTML)
            return
        if path == "/api/state":
            self.send_json({"ok": True, "state": build_state(self.server.root)})
            return
        self.send_error(404)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            if path == "/api/sources/path":
                payload = self.read_json_body()
                source = add_context_source(
                    self.server.root,
                    str(payload.get("path", "")),
                    name=_optional_str(payload.get("name")),
                    kind=str(payload.get("kind", "auto")),
                )
                self.send_json(
                    {
                        "ok": True,
                        "message": f"Added source {source.name}",
                        "state": build_state(self.server.root),
                    }
                )
                return
            if path == "/api/sources/upload":
                payload = self.read_json_body()
                source = add_uploaded_markdown(
                    self.server.root,
                    filename=str(payload.get("filename", "source.md")),
                    content=str(payload.get("content", "")),
                    name=_optional_str(payload.get("name")),
                )
                self.send_json(
                    {
                        "ok": True,
                        "message": f"Uploaded {source.name}",
                        "state": build_state(self.server.root),
                    }
                )
                return
            if path == "/api/actions/scan":
                self.send_json(run_scan_action(self.server.root))
                return
            if path == "/api/actions/capsule":
                self.send_json(run_capsule_action(self.server.root, use_claude=False))
                return
            if path == "/api/actions/warm":
                self.send_json(run_capsule_action(self.server.root, use_claude=True))
                return
        except Exception as exc:
            self.send_json({"ok": False, "error": str(exc)}, status=400)
            return
        self.send_error(404)

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        prefix = "/api/sources/"
        if not path.startswith(prefix):
            self.send_error(404)
            return
        name = unquote(path[len(prefix) :])
        removed = remove_context_source(self.server.root, name)
        if not removed:
            self.send_json({"ok": False, "error": f"No source named {name}"}, status=404)
            return
        self.send_json(
            {
                "ok": True,
                "message": f"Removed source {name}",
                "state": build_state(self.server.root),
            }
        )

    def log_message(self, format: str, *args: Any) -> None:
        return

    def read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(length)
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    def send_json(self, payload: dict[str, Any], status: int = 200) -> None:
        data = json.dumps(payload, indent=2, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_html(self, html: str) -> None:
        data = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def build_state(root: Path) -> dict[str, Any]:
    config = load_config(root)
    sources = []
    for source in list_context_sources(root):
        resolved = resolve_source_path(config.resolved_root, source)
        sources.append(
            {
                "name": source.name,
                "kind": source.kind,
                "enabled": source.enabled,
                "path": str(resolved),
                "status": "ok" if resolved.exists() else "missing",
            }
        )

    snapshot = _read_optional(config.snapshot_path)
    capsule = _read_optional(config.capsule_path)
    events = load_usage_events(config.usage_ledger_path)
    metrics = summarize_usage(events) if events else None
    return {
        "workspace": str(config.resolved_root),
        "sync_dir": str(config.resolved_sync_dir),
        "api_key": _env_health("ANTHROPIC_API_KEY", secret=True),
        "model": config.anthropic_model,
        "sources": sources,
        "snapshot": _snapshot_summary(snapshot),
        "capsule": _capsule_summary(capsule),
        "metrics": metrics,
    }


def add_uploaded_markdown(
    root: Path,
    *,
    filename: str,
    content: str,
    name: str | None,
) -> Any:
    if not content.strip():
        raise ValueError("Uploaded Markdown file is empty.")
    original = Path(filename).name or "source.md"
    if Path(original).suffix.lower() not in {".md", ".markdown", ".mdx"}:
        raise ValueError("Only Markdown uploads are supported here.")

    source_name = slugify_name(name or Path(original).stem)
    if not source_name:
        raise ValueError("Source name cannot be empty.")
    config = load_config(root)
    if any(source.name == source_name for source in config.context_sources):
        raise ValueError(f"Context source already exists: {source_name}")

    upload_dir = ensure_sync_dir(config) / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    target = upload_dir / f"{source_name}{Path(original).suffix.lower()}"
    target.write_text(content, encoding="utf-8")
    return add_context_source(root, target, name=source_name, kind="markdown")


def run_scan_action(root: Path) -> dict[str, Any]:
    config = load_config(root)
    ensure_sync_dir(config)
    snapshot = scan_workspace(config)
    write_json(config.snapshot_path, snapshot)
    stats = snapshot["stats"]
    return {
        "ok": True,
        "message": f"Scanned {stats['file_count']} files across {stats['source_count']} source(s)",
        "state": build_state(root),
    }


def run_capsule_action(root: Path, *, use_claude: bool) -> dict[str, Any]:
    config = load_config(root)
    ensure_sync_dir(config)
    snapshot = scan_workspace(config)
    write_json(config.snapshot_path, snapshot)

    if use_claude:
        gateway = AnthropicGateway(model=config.anthropic_model)
        capsule, usage = gateway.create_context_capsule(snapshot)
        write_json(config.usage_path, usage)
        append_usage_event(
            config.usage_ledger_path,
            command="ui-warm",
            model=config.anthropic_model,
            usage=usage,
        )
        message = "Warmed Claude cache and wrote capsule"
    else:
        capsule = build_local_capsule(snapshot)
        message = "Built local capsule"

    validate_capsule_shape(capsule)
    write_json(config.capsule_path, capsule)
    return {"ok": True, "message": message, "state": build_state(root)}


def _read_optional(path: Path) -> Any:
    if not path.exists():
        return None
    return read_json(path)


def _snapshot_summary(snapshot: Any) -> dict[str, Any] | None:
    if not isinstance(snapshot, dict):
        return None
    stats = dict(snapshot.get("stats", {}))
    return {
        "generated_at": snapshot.get("generated_at"),
        "file_count": stats.get("file_count", 0),
        "source_count": stats.get("source_count", 0),
        "total_bytes": stats.get("total_bytes", 0),
        "skipped": stats.get("skipped", {}),
        "sources": snapshot.get("sources", []),
    }


def _capsule_summary(capsule: Any) -> dict[str, Any] | None:
    if not isinstance(capsule, dict):
        return None
    return {
        "generated_at": capsule.get("generated_at"),
        "summary": capsule.get("summary", ""),
        "sources": capsule.get("sources", []),
        "architecture": capsule.get("architecture", [])[:12],
        "hotspots": capsule.get("hotspots", [])[:8],
        "risks": capsule.get("risks", []),
    }


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _env_health(key: str, *, secret: bool = False) -> str:
    value = os.getenv(key)
    if not value:
        return "missing"
    details = [f"set from {env_source(key)}"]
    if secret:
        details.append(f"{len(value)} chars")
        if value != value.strip():
            details.append("has surrounding whitespace")
        if key == "ANTHROPIC_API_KEY" and not value.strip().startswith("sk-ant-"):
            details.append("does not start with sk-ant-")
    return ", ".join(details)


UI_HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>LWCO</title>
  <style>
    :root {
      color-scheme: light;
      --bg: #f7f8fa;
      --text: #1d232b;
      --muted: #657181;
      --line: #d8dee7;
      --surface: #ffffff;
      --surface-2: #eef2f6;
      --accent: #0f766e;
      --accent-dark: #0b5f59;
      --danger: #b42318;
      --warning: #9a6700;
      --ok: #067647;
      --code: #162033;
      --code-bg: #edf1f7;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font: 14px/1.45 ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      letter-spacing: 0;
    }
    button, input, select {
      font: inherit;
      letter-spacing: 0;
    }
    button {
      min-height: 34px;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: var(--surface);
      color: var(--text);
      padding: 7px 10px;
      cursor: pointer;
    }
    button.primary {
      background: var(--accent);
      border-color: var(--accent);
      color: #fff;
    }
    button.primary:hover { background: var(--accent-dark); }
    button.danger { color: var(--danger); }
    button:disabled { opacity: .55; cursor: wait; }
    input, select {
      width: 100%;
      min-height: 34px;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: var(--surface);
      color: var(--text);
      padding: 7px 9px;
    }
    label {
      display: grid;
      gap: 5px;
      color: var(--muted);
      font-size: 12px;
      font-weight: 600;
    }
    .app {
      min-height: 100vh;
      display: grid;
      grid-template-rows: auto 1fr;
    }
    header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      padding: 14px 20px;
      border-bottom: 1px solid var(--line);
      background: var(--surface);
    }
    h1, h2, h3, p { margin: 0; }
    h1 { font-size: 18px; font-weight: 700; }
    h2 { font-size: 15px; font-weight: 700; }
    h3 { font-size: 13px; font-weight: 700; }
    .meta {
      display: flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 8px;
      color: var(--muted);
      font-size: 12px;
    }
    .status-dot {
      display: inline-block;
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--ok);
    }
    main {
      display: grid;
      grid-template-columns: minmax(280px, 360px) 1fr;
      min-height: 0;
    }
    aside {
      border-right: 1px solid var(--line);
      background: var(--surface);
      padding: 16px;
      overflow: auto;
    }
    .workspace {
      min-width: 0;
      padding: 16px;
      display: grid;
      gap: 14px;
      align-content: start;
      overflow: auto;
    }
    .tool {
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--surface);
      padding: 14px;
      display: grid;
      gap: 12px;
    }
    .tool-actions {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 8px;
    }
    .row {
      display: grid;
      grid-template-columns: 1fr 110px;
      gap: 8px;
    }
    .stack { display: grid; gap: 10px; }
    .source-list { display: grid; gap: 8px; }
    .source-item {
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 10px;
      display: grid;
      gap: 8px;
      background: #fbfcfe;
    }
    .source-top {
      display: flex;
      justify-content: space-between;
      gap: 8px;
      align-items: center;
    }
    .path {
      color: var(--muted);
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 11px;
      overflow-wrap: anywhere;
    }
    .pill {
      display: inline-flex;
      align-items: center;
      min-height: 22px;
      border: 1px solid var(--line);
      border-radius: 999px;
      padding: 2px 8px;
      background: var(--surface-2);
      color: var(--muted);
      font-size: 12px;
      white-space: nowrap;
    }
    .pill.ok { color: var(--ok); }
    .pill.warn { color: var(--warning); }
    .grid {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 10px;
    }
    .metric {
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--surface);
      padding: 12px;
      min-height: 76px;
      display: grid;
      align-content: space-between;
    }
    .metric span {
      color: var(--muted);
      font-size: 12px;
    }
    .metric strong {
      font-size: 20px;
      font-weight: 700;
      overflow-wrap: anywhere;
    }
    .panel {
      border: 1px solid var(--line);
      border-radius: 8px;
      background: var(--surface);
      padding: 14px;
      display: grid;
      gap: 12px;
    }
    .summary {
      color: var(--text);
      font-size: 14px;
    }
    .table {
      display: grid;
      border: 1px solid var(--line);
      border-radius: 8px;
      overflow: hidden;
    }
    .table-row {
      display: grid;
      grid-template-columns: 1.4fr .8fr 2fr;
      gap: 10px;
      padding: 9px 10px;
      border-top: 1px solid var(--line);
      min-width: 0;
    }
    .table-row:first-child {
      border-top: 0;
      background: var(--surface-2);
      color: var(--muted);
      font-size: 12px;
      font-weight: 700;
    }
    .table-row div { min-width: 0; overflow-wrap: anywhere; }
    pre {
      margin: 0;
      max-height: 240px;
      overflow: auto;
      border-radius: 8px;
      background: var(--code-bg);
      color: var(--code);
      padding: 12px;
      font-size: 12px;
      line-height: 1.4;
    }
    .notice {
      min-height: 32px;
      color: var(--muted);
      font-size: 13px;
    }
    .notice.error { color: var(--danger); }
    @media (max-width: 900px) {
      main { grid-template-columns: 1fr; }
      aside { border-right: 0; border-bottom: 1px solid var(--line); }
      .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .tool-actions { grid-template-columns: 1fr; }
    }
    @media (max-width: 560px) {
      header { align-items: flex-start; flex-direction: column; }
      .grid { grid-template-columns: 1fr; }
      .row, .table-row { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="app">
    <header>
      <div>
        <h1>Local Workspace Context Optimizer</h1>
        <div class="meta">
          <span class="status-dot"></span>
          <span id="workspaceLabel">Loading</span>
        </div>
      </div>
      <div class="meta">
        <span id="modelLabel"></span>
        <span id="apiKeyLabel"></span>
      </div>
    </header>
    <main>
      <aside class="stack">
        <section class="tool">
          <h2>Actions</h2>
          <div class="tool-actions">
            <button id="scanBtn">Scan</button>
            <button id="capsuleBtn">Capsule</button>
            <button id="warmBtn" class="primary">Warm</button>
          </div>
          <div id="notice" class="notice"></div>
        </section>
        <section class="tool">
          <h2>Markdown Upload</h2>
          <label>Name <input id="uploadName" placeholder="product-spec"></label>
          <label>File <input id="mdFile" type="file" accept=".md,.markdown,.mdx,text/markdown"></label>
          <button id="uploadBtn" class="primary">Upload</button>
        </section>
        <section class="tool">
          <h2>Local Path</h2>
          <label>Name <input id="pathName" placeholder="backend"></label>
          <label>Path <input id="sourcePath" placeholder="/Users/me/project-or-file.md"></label>
          <div class="row">
            <label>Kind
              <select id="sourceKind">
                <option value="auto">auto</option>
                <option value="repo">repo</option>
                <option value="markdown">markdown</option>
                <option value="file">file</option>
              </select>
            </label>
            <button id="pathBtn" class="primary">Add</button>
          </div>
        </section>
        <section class="tool">
          <h2>Sources</h2>
          <div id="sourceList" class="source-list"></div>
        </section>
      </aside>
      <section class="workspace">
        <div class="grid">
          <div class="metric"><span>Files</span><strong id="filesMetric">0</strong></div>
          <div class="metric"><span>Sources</span><strong id="sourcesMetric">0</strong></div>
          <div class="metric"><span>Cache Reads</span><strong id="cacheReadsMetric">0</strong></div>
          <div class="metric"><span>Cost Delta</span><strong id="savingsMetric">$0.00</strong></div>
        </div>
        <section class="panel">
          <h2>Capsule</h2>
          <p id="capsuleSummary" class="summary">No capsule yet.</p>
        </section>
        <section class="panel">
          <h2>Architecture</h2>
          <div id="architectureTable" class="table"></div>
        </section>
        <section class="panel">
          <h2>Metrics</h2>
          <pre id="metricsJson">{}</pre>
        </section>
      </section>
    </main>
  </div>
  <script>
    let state = null;

    const $ = (id) => document.getElementById(id);
    const fmt = new Intl.NumberFormat();

    async function api(path, options = {}) {
      setBusy(true);
      try {
        const res = await fetch(path, {
          headers: { "Content-Type": "application/json" },
          ...options
        });
        const data = await res.json();
        if (!res.ok || data.ok === false) throw new Error(data.error || "Request failed");
        if (data.state) {
          state = data.state;
          render();
        }
        if (data.message) notice(data.message);
        return data;
      } catch (error) {
        notice(error.message, true);
      } finally {
        setBusy(false);
      }
    }

    function setBusy(busy) {
      for (const button of document.querySelectorAll("button")) button.disabled = busy;
    }

    function notice(text, isError = false) {
      $("notice").textContent = text;
      $("notice").className = isError ? "notice error" : "notice";
    }

    function render() {
      if (!state) return;
      $("workspaceLabel").textContent = state.workspace;
      $("modelLabel").textContent = state.model || "";
      $("apiKeyLabel").textContent = state.api_key || "";

      const snapshot = state.snapshot || {};
      const metrics = state.metrics || {};
      const pricing = metrics.pricing || {};
      $("filesMetric").textContent = fmt.format(snapshot.file_count || 0);
      $("sourcesMetric").textContent = fmt.format(snapshot.source_count || 1);
      $("cacheReadsMetric").textContent = fmt.format(metrics.cache_read_input_tokens || 0);
      $("savingsMetric").textContent = pricing.available
        ? `$${Number(pricing.estimated_savings_usd || 0).toFixed(4)}`
        : "$0.00";

      renderSources();
      renderCapsule();
      $("metricsJson").textContent = JSON.stringify(metrics || {}, null, 2);
    }

    function renderSources() {
      const list = $("sourceList");
      list.innerHTML = "";
      const primary = sourceNode({
        name: "workspace",
        kind: "repo",
        path: state.workspace,
        status: "ok",
        enabled: true
      }, true);
      list.appendChild(primary);
      for (const source of state.sources || []) list.appendChild(sourceNode(source, false));
    }

    function sourceNode(source, primary) {
      const node = document.createElement("div");
      node.className = "source-item";
      const statusClass = source.status === "ok" ? "ok" : "warn";
      node.innerHTML = `
        <div class="source-top">
          <h3>${escapeHtml(source.name)}</h3>
          <span class="pill ${statusClass}">${escapeHtml(source.status)}</span>
        </div>
        <div class="meta"><span class="pill">${escapeHtml(source.kind)}</span></div>
        <div class="path">${escapeHtml(source.path)}</div>
      `;
      if (!primary) {
        const btn = document.createElement("button");
        btn.className = "danger";
        btn.textContent = "Remove";
        btn.addEventListener("click", () => api(`/api/sources/${encodeURIComponent(source.name)}`, { method: "DELETE" }));
        node.appendChild(btn);
      }
      return node;
    }

    function renderCapsule() {
      const capsule = state.capsule;
      $("capsuleSummary").textContent = capsule ? capsule.summary : "No capsule yet.";
      const rows = [["Path", "Kind", "Notes"]];
      if (capsule) {
        for (const item of capsule.architecture || []) {
          rows.push([item.path, item.kind, item.notes]);
        }
      }
      $("architectureTable").innerHTML = rows.map((row) => `
        <div class="table-row">
          <div>${escapeHtml(row[0])}</div>
          <div>${escapeHtml(row[1])}</div>
          <div>${escapeHtml(row[2])}</div>
        </div>
      `).join("");
    }

    function escapeHtml(value) {
      return String(value ?? "").replace(/[&<>"']/g, (char) => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        "\"": "&quot;",
        "'": "&#039;"
      }[char]));
    }

    $("scanBtn").addEventListener("click", () => api("/api/actions/scan", { method: "POST", body: "{}" }));
    $("capsuleBtn").addEventListener("click", () => api("/api/actions/capsule", { method: "POST", body: "{}" }));
    $("warmBtn").addEventListener("click", () => api("/api/actions/warm", { method: "POST", body: "{}" }));
    $("pathBtn").addEventListener("click", () => api("/api/sources/path", {
      method: "POST",
      body: JSON.stringify({
        name: $("pathName").value,
        path: $("sourcePath").value,
        kind: $("sourceKind").value
      })
    }));
    $("uploadBtn").addEventListener("click", async () => {
      const file = $("mdFile").files[0];
      if (!file) return notice("Choose a Markdown file.", true);
      const content = await file.text();
      await api("/api/sources/upload", {
        method: "POST",
        body: JSON.stringify({
          name: $("uploadName").value,
          filename: file.name,
          content
        })
      });
      $("mdFile").value = "";
    });

    api("/api/state", { method: "GET" });
  </script>
</body>
</html>
"""
