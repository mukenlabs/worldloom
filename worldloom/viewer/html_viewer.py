"""Domain-agnostic 3D Orbital & 2D Fallback HTML Viewer for WorldTrace v1."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence

from .schema import validate_world_trace


_HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>WorldLoom Orbital Viewer</title>
<style>
  :root {
    --bg:#0b1020; --panel:#11182c; --border:#1f2a44; --text:#e2e8f0; --muted:#94a3b8;
    --info:#38bdf8; --success:#10b981; --warning:#f59e0b; --danger:#f43f5e;
  }
  * { box-sizing:border-box; margin:0; padding:0; }
  body { background:var(--bg); color:var(--text); font:13px/1.45 -apple-system,BlinkMacSystemFont,Inter,sans-serif; height:100vh; display:flex; flex-direction:column; overflow:hidden; }
  header { height:46px; display:flex; align-items:center; justify-content:space-between; padding:0 14px; background:var(--panel); border-bottom:1px solid var(--border); gap:12px; }
  header .title { font-weight:700; letter-spacing:.02em; }
  header .meta { color:var(--muted); font-size:12px; }
  main { flex:1; display:grid; grid-template-columns:280px 1fr 300px; min-height:0; }
  .rail { background:var(--panel); border-right:1px solid var(--border); display:flex; flex-direction:column; min-height:0; }
  .rail.right { border-right:none; border-left:1px solid var(--border); }
  .rail-head { padding:10px 12px; border-bottom:1px solid var(--border); font-weight:600; font-size:12px; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); }
  .feed { flex:1; overflow-y:auto; padding:8px; display:flex; flex-direction:column; gap:6px; }
  .ev { padding:8px 10px; border:1px solid var(--border); border-radius:6px; cursor:pointer; background:#0f172a; transition:border-color .15s; }
  .ev.active { border-color:var(--info); background:#13213d; }
  .ev.future { opacity:.45; }
  .ev .top { display:flex; justify-content:space-between; font-size:11px; color:var(--muted); margin-bottom:2px; }
  .ev .lbl { font-weight:600; font-size:12px; }
  .stage { position:relative; min-width:0; min-height:0; display:flex; flex-direction:column; }
  #canvasWrap { flex:1; position:relative; overflow:hidden; }
  .fallback { padding:16px; display:grid; grid-template-columns:repeat(auto-fill,minmax(170px,1fr)); gap:10px; overflow-y:auto; height:100%; }
  .node-card { background:#11182c; border:1px solid var(--border); border-radius:8px; padding:10px; cursor:pointer; }
  .node-card.selected { border-color:var(--info); }
  .pill { display:inline-block; padding:2px 7px; border-radius:999px; font-size:11px; font-weight:600; background:#1e293b; color:var(--text); }
  .pill.success,.pill.hardened,.pill.healthy { background:rgba(16,185,129,.18); color:var(--success); }
  .pill.warning,.pill.degraded { background:rgba(245,158,11,.18); color:var(--warning); }
  .pill.danger,.pill.compromised { background:rgba(244,63,94,.2); color:var(--danger); }
  footer { height:50px; background:var(--panel); border-top:1px solid var(--border); display:flex; align-items:center; gap:10px; padding:0 14px; }
  button { background:#1e293b; color:var(--text); border:1px solid var(--border); border-radius:6px; padding:5px 10px; cursor:pointer; font-size:12px; }
  button:hover { border-color:var(--info); }
  input[type=range] { flex:1; accent-color:var(--info); }
  #inspector { padding:12px; overflow-y:auto; font-size:12px; }
  pre { background:#0b1020; border:1px solid var(--border); padding:8px; border-radius:6px; overflow:auto; font-size:11px; margin-top:8px; }
</style>
</head>
<body>
<header>
  <div><span class="title" id="traceTitle">WorldLoom Orbital Viewer</span> <span class="meta" id="traceOrder"></span></div>
  <div class="meta" id="cursorReadout">Event 0 / 0</div>
</header>
<main>
  <aside class="rail">
    <div class="rail-head">Event Timeline</div>
    <div class="feed" id="feed"></div>
  </aside>
  <section class="stage">
    <div id="canvasWrap"></div>
  </section>
  <aside class="rail right">
    <div class="rail-head">Entity Inspector</div>
    <div id="inspector"><span class="meta">Select a node or click an event.</span></div>
  </aside>
</main>
<footer>
  <button id="prevBtn">◀ Prev</button>
  <button id="playBtn">▶ Play</button>
  <button id="nextBtn">Next ▶</button>
  <input id="scrubber" type="range" min="0" max="0" value="0">
  <button id="resetBtn">Reset</button>
</footer>
<script>
const TRACE = __WORLD_TRACE_JSON__;

function reduceTrace(trace, cursor) {
  const n = Math.max(0, Math.min(trace.events.length, cursor));
  const nodes = {};
  for (const nd of trace.nodes) nodes[nd.id] = Object.assign({}, nd.initialState || {});
  for (let i = 0; i < n; i++) {
    const ev = trace.events[i];
    for (const upd of (ev.updates || [])) {
      if ((upd.entityType || "node") !== "node") continue;
      if (!nodes[upd.entityId]) continue;
      if (upd.set) Object.assign(nodes[upd.entityId], upd.set);
      if (upd.unset) for (const k of upd.unset) delete nodes[upd.entityId][k];
    }
  }
  return { cursor: n, nodes, lastEvent: n > 0 ? trace.events[n - 1] : null };
}

function createOrbitalViewer(container, trace) {
  let cursor = 0;
  let selectedId = null;
  let playing = false;
  let timer = null;

  document.getElementById("traceTitle").textContent = trace.title || trace.traceId;
  document.getElementById("traceOrder").textContent = `· ordering: ${trace.ordering} · schema v${trace.schemaVersion}`;
  const scrubber = document.getElementById("scrubber");
  scrubber.max = String(trace.events.length);

  function render() {
    const snap = reduceTrace(trace, cursor);
    scrubber.value = String(snap.cursor);
    document.getElementById("cursorReadout").textContent = `Event ${snap.cursor} / ${trace.events.length}`;

    // Render feed
    const feed = document.getElementById("feed");
    feed.innerHTML = "";
    trace.events.forEach((ev, idx) => {
      const div = document.createElement("div");
      div.className = "ev" + (idx + 1 === snap.cursor ? " active" : "") + (idx + 1 > snap.cursor ? " future" : "");
      div.innerHTML = `<div class="top"><span>${ev.lane || "event"} · ${ev.kind}</span><span>#${ev.seq}</span></div><div class="lbl"></div>`;
      div.querySelector(".lbl").textContent = ev.label;
      div.onclick = () => { stop(); seek(idx + 1); };
      feed.appendChild(div);
    });

    // Render accessible topology cards (works in every browser with or without WebGL)
    container.innerHTML = "";
    const grid = document.createElement("div");
    grid.className = "fallback";
    for (const nd of trace.nodes) {
      const st = snap.nodes[nd.id] || {};
      const status = String(st.status || "unknown");
      const card = document.createElement("div");
      card.className = "node-card" + (selectedId === nd.id ? " selected" : "");
      card.innerHTML = `<div style="font-weight:700;margin-bottom:4px"></div><span class="pill ${status}"></span>`;
      card.children[0].textContent = nd.label || nd.id;
      card.children[1].textContent = status;
      card.onclick = () => { selectedId = nd.id; render(); };
      grid.appendChild(card);
    }
    container.appendChild(grid);

    // Render inspector
    const insp = document.getElementById("inspector");
    const targetId = selectedId || (snap.lastEvent && snap.lastEvent.targetId) || null;
    if (targetId && snap.nodes[targetId]) {
      const nd = trace.nodes.find((x) => x.id === targetId);
      insp.innerHTML = `<strong></strong><pre></pre>`;
      insp.querySelector("strong").textContent = (nd && nd.label) || targetId;
      insp.querySelector("pre").textContent = JSON.stringify({ id: targetId, state: snap.nodes[targetId], lastEvent: snap.lastEvent }, null, 2);
    }
  }

  function seek(n) {
    cursor = Math.max(0, Math.min(trace.events.length, Number(n)));
    render();
  }
  function stop() {
    playing = false;
    document.getElementById("playBtn").textContent = "▶ Play";
    if (timer) { clearInterval(timer); timer = null; }
  }
  function togglePlay() {
    if (playing) { stop(); return; }
    if (cursor >= trace.events.length) cursor = 0;
    playing = true;
    document.getElementById("playBtn").textContent = "❚❚ Pause";
    timer = setInterval(() => {
      if (cursor >= trace.events.length) { stop(); return; }
      seek(cursor + 1);
    }, 600);
  }

  document.getElementById("prevBtn").onclick = () => { stop(); seek(cursor - 1); };
  document.getElementById("nextBtn").onclick = () => { stop(); seek(cursor + 1); };
  document.getElementById("resetBtn").onclick = () => { stop(); seek(0); };
  document.getElementById("playBtn").onclick = togglePlay;
  scrubber.oninput = () => { stop(); seek(Number(scrubber.value)); };

  render();
  return { seek, getCursor: () => cursor, destroy: stop };
}

window.__worldloomViewer = createOrbitalViewer(document.getElementById("canvasWrap"), TRACE);
</script>
</body>
</html>
"""


def render_orbital_html(trace: dict[str, Any]) -> str:
    """Validate a WorldTrace v1 dict and render a self-contained interactive HTML viewer."""
    validate_world_trace(trace)
    safe_json = json.dumps(trace, ensure_ascii=False).replace("</", "<\\/")
    return _HTML_TEMPLATE.replace("__WORLD_TRACE_JSON__", safe_json)


def export_viewer_bundle(traces: Sequence[dict[str, Any]], out_dir: Path | str) -> list[Path]:
    """Export one or more validated WorldTrace v1 documents as standalone HTML + JSON files."""
    root = Path(out_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    manifest: list[dict[str, str]] = []
    for trace in traces:
        validate_world_trace(trace)
        slug = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(trace["traceId"]))
        json_path = root / f"{slug}.worldtrace.json"
        html_path = root / f"{slug}.html"
        json_path.write_text(json.dumps(trace, indent=2), encoding="utf-8")
        html_path.write_text(render_orbital_html(trace), encoding="utf-8")
        written.extend([json_path, html_path])
        manifest.append({"traceId": str(trace["traceId"]), "title": str(trace.get("title") or slug), "html": html_path.name, "json": json_path.name})
    manifest_path = root / "manifest.json"
    manifest_path.write_text(json.dumps({"schemaVersion": "1.0", "traces": manifest}, indent=2), encoding="utf-8")
    written.append(manifest_path)
    return written
