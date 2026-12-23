"""Self-contained Interactive Neuro-Link Brain X-Ray Web Scanner (index.html).

Generates vault/index.html + vault/.nojekyll + vault/README.md so the Obsidian Vault
doubles as a live GitHub Pages Brain X-Ray Scanner AND works offline via file://.
Zero external CDN dependencies (safe for restricted corporate/government networks).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from .models import write_text_atomic

_SCANNER_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="th">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>🧠 Neuro-Link Brain X-Ray Scanner — กฎหมายจัดซื้อจัดจ้างภาครัฐ</title>
<style>
:root {
  --bg: #0b1120;
  --panel: #111827;
  --card: #1e293b;
  --border: #2b384e;
  --text: #e2e8f0;
  --muted: #94a3b8;
  --accent: #3b82f6;
  --green: #22c55e;
  --amber: #eab308;
  --orange: #f97316;
  --red: #ef4444;
  --purple: #a855f7;
  --canvas-bg: #070c17;
}
body.light {
  --bg: #f8fafc;
  --panel: #ffffff;
  --card: #f1f5f9;
  --border: #cbd5e1;
  --text: #0f172a;
  --muted: #475569;
  --canvas-bg: #f1f5f9;
}
* { box-sizing: border-box; }
html, body {
  margin: 0; padding: 0; width: 100%; height: 100%;
  background: var(--bg); color: var(--text);
  font-family: "Sarabun", "Noto Sans Thai", "Tahoma", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  font-size: 14px; overflow: hidden;
}
.app { display: flex; flex-direction: column; height: 100vh; width: 100vw; }
.topbar {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 8px 14px; background: var(--panel); border-bottom: 1px solid var(--border);
  flex-shrink: 0; flex-wrap: wrap;
}
.brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 15px; }
.brand small { color: var(--muted); font-weight: 400; font-size: 12px; }
.tabs { display: flex; gap: 6px; flex-wrap: wrap; }
.tab-btn {
  background: transparent; color: var(--muted); border: 1px solid var(--border);
  padding: 5px 11px; border-radius: 7px; cursor: pointer; font-size: 12.5px; font-weight: 600;
}
.tab-btn:hover { color: var(--text); border-color: var(--accent); }
.tab-btn.active { background: var(--accent); color: #fff; border-color: var(--accent); }
.stats-strip { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 12px; }
.pill {
  display: inline-flex; align-items: center; gap: 5px; padding: 3px 8px;
  border-radius: 999px; background: var(--card); border: 1px solid var(--border);
  white-space: nowrap;
}
.dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
.main { display: flex; flex: 1; min-height: 0; overflow: hidden; }
.sidebar {
  width: 300px; min-width: 260px; max-width: 340px;
  background: var(--panel); border-right: 1px solid var(--border);
  display: flex; flex-direction: column; overflow: hidden; flex-shrink: 0;
}
.sidebar-section { padding: 10px 12px; border-bottom: 1px solid var(--border); }
.search-input {
  width: 100%; padding: 8px 10px; border-radius: 8px; border: 1px solid var(--border);
  background: var(--card); color: var(--text); font-size: 13px; outline: none;
}
.search-input:focus { border-color: var(--accent); }
.filter-row { display: flex; gap: 5px; flex-wrap: wrap; margin-top: 8px; }
.chip {
  font-size: 11.5px; padding: 3px 8px; border-radius: 6px; border: 1px solid var(--border);
  background: var(--card); color: var(--muted); cursor: pointer; user-select: none;
}
.chip.active { background: rgba(59,130,246,0.2); border-color: var(--accent); color: var(--text); font-weight: 600; }
select.ctrl {
  width: 100%; margin-top: 6px; padding: 6px 8px; border-radius: 7px;
  border: 1px solid var(--border); background: var(--card); color: var(--text); font-size: 12.5px;
}
.doc-list { flex: 1; overflow-y: auto; padding: 6px 8px; }
.doc-item {
  padding: 8px 9px; border-radius: 8px; cursor: pointer; margin-bottom: 5px;
  border: 1px solid transparent; background: transparent;
}
.doc-item:hover { background: var(--card); border-color: var(--border); }
.doc-item.selected { background: rgba(59,130,246,0.16); border-color: var(--accent); }
.doc-item-title { font-size: 12.5px; font-weight: 600; line-height: 1.35; }
.doc-item-meta { font-size: 11px; color: var(--muted); margin-top: 3px; display: flex; gap: 6px; flex-wrap: wrap; }
.workspace { flex: 1; position: relative; min-width: 0; overflow: hidden; background: var(--canvas-bg); }
canvas#brainCanvas { width: 100%; height: 100%; display: block; cursor: grab; }
canvas#brainCanvas:active { cursor: grabbing; }
.canvas-hud {
  position: absolute; top: 10px; left: 10px; display: flex; gap: 6px; flex-wrap: wrap; z-index: 5;
}
.hud-btn {
  background: rgba(17,24,39,0.88); color: #e2e8f0; border: 1px solid var(--border);
  padding: 5px 10px; border-radius: 7px; cursor: pointer; font-size: 12px; backdrop-filter: blur(6px);
}
body.light .hud-btn { background: rgba(255,255,255,0.92); color: #0f172a; }
.hud-btn.active { background: var(--accent); color: #fff; border-color: var(--accent); }
.legend {
  position: absolute; bottom: 10px; left: 10px; display: flex; gap: 10px; flex-wrap: wrap;
  padding: 6px 10px; border-radius: 8px; background: rgba(17,24,39,0.85); color: #e2e8f0;
  border: 1px solid var(--border); font-size: 11.5px; z-index: 5; backdrop-filter: blur(6px);
}
body.light .legend { background: rgba(255,255,255,0.92); color: #0f172a; }
.inspector {
  width: 390px; min-width: 300px; max-width: 440px;
  background: var(--panel); border-left: 1px solid var(--border);
  overflow-y: auto; padding: 14px; flex-shrink: 0;
}
.inspector h2 { margin: 0 0 8px 0; font-size: 16px; line-height: 1.4; }
.badge {
  display: inline-block; padding: 2px 8px; border-radius: 6px; font-size: 11.5px; font-weight: 700;
}
.b-active { background: rgba(34,197,94,0.18); color: var(--green); border: 1px solid rgba(34,197,94,0.4); }
.b-amended { background: rgba(234,179,8,0.18); color: var(--amber); border: 1px solid rgba(234,179,8,0.4); }
.b-superseded, .b-cancelled { background: rgba(239,68,68,0.18); color: var(--red); border: 1px solid rgba(239,68,68,0.4); }
.b-warn { background: rgba(249,115,22,0.18); color: var(--orange); border: 1px solid rgba(249,115,22,0.4); }
.b-hub { background: rgba(59,130,246,0.18); color: var(--accent); border: 1px solid rgba(59,130,246,0.4); }
.alert-box {
  padding: 9px 11px; border-radius: 8px; margin: 10px 0; font-size: 12.5px; line-height: 1.5;
}
.alert-danger { background: rgba(239,68,68,0.13); border-left: 4px solid var(--red); }
.alert-caution { background: rgba(249,115,22,0.13); border-left: 4px solid var(--orange); }
.alert-warning { background: rgba(234,179,8,0.13); border-left: 4px solid var(--amber); }
.sec-title {
  font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.03em;
  color: var(--muted); margin: 14px 0 6px 0; padding-bottom: 4px; border-bottom: 1px solid var(--border);
}
.link-chip {
  display: inline-block; padding: 3px 8px; margin: 2px 4px 2px 0; border-radius: 6px;
  background: var(--card); border: 1px solid var(--border); color: var(--text);
  font-size: 12px; cursor: pointer; text-decoration: none;
}
.link-chip:hover { border-color: var(--accent); color: var(--accent); }
.btn-row { display: flex; gap: 6px; flex-wrap: wrap; margin: 10px 0; }
.action-btn {
  padding: 6px 10px; border-radius: 7px; border: 1px solid var(--border);
  background: var(--card); color: var(--text); cursor: pointer; font-size: 12px;
  font-weight: 600; text-decoration: none; display: inline-flex; align-items: center; gap: 5px;
}
.action-btn.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
.action-btn:hover { opacity: 0.9; }
.alt-view {
  position: absolute; inset: 0; overflow-y: auto; padding: 18px 22px; background: var(--bg);
  display: none;
}
.alt-view.active { display: block; }
.chain-card {
  background: var(--panel); border: 1px solid var(--border); border-radius: 10px;
  padding: 12px 14px; margin-bottom: 10px;
}
table.catalog { width: 100%; border-collapse: collapse; font-size: 12.5px; }
table.catalog th, table.catalog td {
  padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; vertical-align: top;
}
table.catalog th { background: var(--panel); position: sticky; top: 0; }
table.catalog tr:hover { background: var(--card); cursor: pointer; }
.modal-backdrop {
  position: fixed; inset: 0; background: rgba(0,0,0,0.65); z-index: 50;
  display: none; align-items: center; justify-content: center; padding: 18px;
}
.modal-backdrop.open { display: flex; }
.modal {
  background: var(--panel); border: 1px solid var(--border); border-radius: 12px;
  max-width: 900px; width: 100%; max-height: 88vh; display: flex; flex-direction: column; overflow: hidden;
}
.modal-header {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 12px 16px; border-bottom: 1px solid var(--border); font-weight: 700;
}
.modal-body {
  padding: 16px; overflow-y: auto; white-space: pre-wrap; line-height: 1.7; font-size: 13.5px;
}
ul.clean { margin: 4px 0; padding-left: 18px; line-height: 1.55; font-size: 13px; }
@media (max-width: 900px) {
  .main { flex-direction: column; }
  .sidebar { width: 100%; max-width: none; height: 190px; border-right: none; border-bottom: 1px solid var(--border); }
  .inspector { width: 100%; max-width: none; height: 260px; border-left: none; border-top: 1px solid var(--border); }
}
</style>
</head>
<body>
<div class="app">
  <div class="topbar">
    <div class="brand">
      <span>🧠 Neuro-Link Brain X-Ray</span>
      <small id="metaTimestamp">กำลังโหลดสมอง...</small>
    </div>
    <div class="tabs">
      <button class="tab-btn active" data-tab="graph">🔬 Graph X-Ray</button>
      <button class="tab-btn" data-tab="chains">⛓️ สายแก้ไข/ยกเลิก</button>
      <button class="tab-btn" data-tab="changelog">📜 Changelog</button>
      <button class="tab-btn" data-tab="catalog">📋 รายการทั้งหมด</button>
      <button class="tab-btn" id="themeToggle" title="สลับโหมดสว่าง/มืด">🌓 ธีม</button>
    </div>
    <div class="stats-strip" id="statsStrip"></div>
  </div>

  <div class="main">
    <aside class="sidebar">
      <div class="sidebar-section">
        <input id="searchBox" class="search-input" placeholder="🔍 ค้นหาชื่อเรื่อง, มาตรา 56, ข้อ 27, ว 123..." />
        <div class="filter-row" id="statusFilters">
          <span class="chip active" data-status="all">ทั้งหมด</span>
          <span class="chip" data-status="active">🟢 Active</span>
          <span class="chip" data-status="amended">🟡 Amended</span>
          <span class="chip" data-status="needs_review">🟠 เตือนตรวจ</span>
          <span class="chip" data-status="inactive">🔴 ยกเลิก</span>
        </div>
        <select id="typeFilter" class="ctrl"><option value="all">ประเภทเอกสาร: ทั้งหมด</option></select>
        <select id="topicFilter" class="ctrl"><option value="all">หัวข้อ (Topic Hub): ทั้งหมด</option></select>
        <select id="yearFilter" class="ctrl"><option value="all">ปี พ.ศ.: ทั้งหมด</option></select>
      </div>
      <div class="doc-list" id="docList"></div>
    </aside>

    <section class="workspace">
      <canvas id="brainCanvas"></canvas>
      <div class="canvas-hud">
        <button class="hud-btn active" id="toggleHubs">🔵 แสดง Topic Hubs</button>
        <button class="hud-btn" id="toggleLocal">🎯 Local Graph (2 Hops)</button>
        <button class="hud-btn" id="resetCam">🔄 รีเซ็ตมุมมอง</button>
      </div>
      <div class="legend">
        <span><i class="dot" style="background:var(--accent)"></i> Topic Hub</span>
        <span><i class="dot" style="background:var(--green)"></i> Active</span>
        <span><i class="dot" style="background:var(--amber)"></i> Amended</span>
        <span><i class="dot" style="background:var(--orange)"></i> Needs Review</span>
        <span><i class="dot" style="background:var(--red)"></i> Cancelled/Superseded</span>
      </div>

      <div id="view-chains" class="alt-view"></div>
      <div id="view-changelog" class="alt-view"></div>
      <div id="view-catalog" class="alt-view"></div>
    </section>

    <aside class="inspector" id="inspector">
      <div style="color:var(--muted); line-height:1.6;">
        <h3>🔬 เครื่องสแกนสมอง Neuro-Link</h3>
        <p>คลิกจุดประสาทใดก็ได้ในกราฟ หรือเลือกจากรายการด้านซ้ายเพื่อดู:</p>
        <ul class="clean">
          <li>สถานะกฎหมายปัจจุบัน &amp; ป้ายเตือนผลกระทบลูกโซ่</li>
          <li><b>Amendment Timeline</b> ประวัติการแก้ไขเพิ่มเติมเรียงตามปี</li>
          <li>สรุปสาระสำคัญ 1 บรรทัด + ประเด็นหลัก + ข้อควรระวัง</li>
          <li>ไซแนปส์คลิกข้ามไปยังฉบับที่แก้ไข/ยกเลิก/เกี่ยวข้อง</li>
          <li>เปิดอ่านเนื้อหา OCR ฉบับเต็ม หรือเปิด PDF ต้นฉบับได้ทันที</li>
        </ul>
      </div>
    </aside>
  </div>
</div>

<div class="modal-backdrop" id="readerModal">
  <div class="modal">
    <div class="modal-header">
      <span id="modalTitle">เนื้อหาเอกสาร</span>
      <button class="tab-btn" id="closeModal">✕ ปิด</button>
    </div>
    <div class="modal-body" id="modalBody">กำลังโหลด...</div>
  </div>
</div>

<script>
window.__NEURO_GRAPH__ = __EMBEDDED_GRAPH_JSON__;
window.__LEGAL_CHANGELOG__ = __EMBEDDED_CHANGELOG_JSON__;
</script>
<script>
(async function() {
  let graphData = window.__NEURO_GRAPH__;
  let changelog = window.__LEGAL_CHANGELOG__ || [];
  try {
    const resp = await fetch("99_System/neuro_graph.json", { cache: "no-store" });
    if (resp.ok) graphData = await resp.json();
  } catch (_) {}

  const nodesMap = graphData.nodes || {};
  const allDocs = Object.values(nodesMap);
  const meta = graphData.meta || {};
  const sc = meta.status_counts || {};

  document.getElementById("metaTimestamp").textContent =
    `อัปเดต ${String(graphData.built_at || "").slice(0, 16).replace("T", " ")} · ${meta.total_neurons || allDocs.length} นิวรอน · ${meta.total_synapses || 0} ไซแนปส์`;

  document.getElementById("statsStrip").innerHTML = [
    `<span class="pill"><i class="dot" style="background:var(--green)"></i> Active ${sc.active || 0}</span>`,
    `<span class="pill"><i class="dot" style="background:var(--amber)"></i> Amended ${sc.amended || 0}</span>`,
    `<span class="pill"><i class="dot" style="background:var(--orange)"></i> เตือน ${meta.needs_review_count || 0}</span>`,
    `<span class="pill"><i class="dot" style="background:var(--red)"></i> ยกเลิก ${(sc.cancelled || 0) + (sc.superseded || 0)}</span>`,
  ].join("");

  // Populate filter dropdowns
  const typeSel = document.getElementById("typeFilter");
  const types = [...new Set(allDocs.map(d => d.doc_type).filter(Boolean))].sort();
  types.forEach(t => { const o = document.createElement("option"); o.value = t; o.textContent = `ประเภท: ${t}`; typeSel.appendChild(o); });

  const topicSel = document.getElementById("topicFilter");
  Object.keys((graphData.hubs || {}).topics || {}).forEach(t => {
    const o = document.createElement("option"); o.value = t; o.textContent = `หัวข้อ: ${t}`; topicSel.appendChild(o);
  });

  const yearSel = document.getElementById("yearFilter");
  Object.keys((graphData.hubs || {}).years || {}).forEach(y => {
    const o = document.createElement("option"); o.value = y; o.textContent = `ปี พ.ศ. ${y}`; yearSel.appendChild(o);
  });

  // State
  let filterStatus = "all", filterType = "all", filterTopic = "all", filterYear = "all", searchQuery = "";
  let showHubs = true, localOnly = false, selectedId = null;

  function docColor(d) {
    if (d._isHub) return "#3b82f6";
    if (d.status === "cancelled" || d.status === "superseded") return "#ef4444";
    if ((d.stale_warnings || []).length > 0) return "#f97316";
    if (d.status === "amended") return "#eab308";
    return "#22c55e";
  }

  function statusBadgeHtml(st) {
    const labels = {
      active: "🟢 Active (มีผลบังคับใช้)",
      amended: "🟡 Amended (มีการแก้ไขเพิ่มเติม)",
      superseded: "🔴 Superseded (ถูกแทนที่แล้ว)",
      cancelled: "🔴 Cancelled (ยกเลิกแล้ว)",
    };
    return `<span class="badge b-${st}">${labels[st] || st}</span>`;
  }

  function matchesFilter(d) {
    if (filterStatus === "active" && d.status !== "active") return false;
    if (filterStatus === "amended" && d.status !== "amended") return false;
    if (filterStatus === "needs_review" && !(d.stale_warnings && d.stale_warnings.length)) return false;
    if (filterStatus === "inactive" && d.status !== "cancelled" && d.status !== "superseded") return false;
    if (filterType !== "all" && d.doc_type !== filterType) return false;
    if (filterTopic !== "all" && !(d.topics || []).includes(filterTopic)) return false;
    if (filterYear !== "all" && String(d.year_be || "") !== filterYear) return false;
    if (searchQuery) {
      const hay = [
        d.id, d.title, d.doc_no, d.summary_1line, d.doc_type,
        ...(d.topics || []), ...(d.cites_sections || []), ...(d.cites_clauses || []),
        ...(d.key_points || []), ...(d.amendment_details || [])
      ].join(" ").toLowerCase();
      if (!hay.includes(searchQuery)) return false;
    }
    return true;
  }

  // Build physics graph nodes & edges
  let gNodes = [], gEdges = [], gNodeById = {};
  function buildGraphModel() {
    gNodes = []; gEdges = []; gNodeById = {};
    const hubNames = Object.keys((graphData.hubs || {}).topics || {});
    const cx = 0, cy = 0;

    hubNames.forEach((topic, idx) => {
      const angle = (idx / Math.max(1, hubNames.length)) * Math.PI * 2;
      const r = 180;
      const hn = {
        id: `HUB::${topic}`,
        _isHub: true,
        title: topic,
        doc_type: "Topic Hub",
        x: cx + Math.cos(angle) * r,
        y: cy + Math.sin(angle) * r,
        vx: 0, vy: 0,
        radius: 13,
        degree: 0,
      };
      gNodes.push(hn);
      gNodeById[hn.id] = hn;
    });

    allDocs.forEach((d, idx) => {
      const firstTopic = (d.topics || [])[0];
      const hub = firstTopic ? gNodeById[`HUB::${firstTopic}`] : null;
      const angle = (idx * 2.39996) % (Math.PI * 2);
      const spread = 85 + (idx % 7) * 28;
      const node = {
        ...d,
        _isHub: false,
        x: (hub ? hub.x : 0) + Math.cos(angle) * spread,
        y: (hub ? hub.y : 0) + Math.sin(angle) * spread,
        vx: 0, vy: 0,
        radius: d.doc_type === "พ.ร.บ." ? 14 : (d.doc_type === "ระเบียบ" || d.doc_type === "กฎกระทรวง" ? 9.5 : 6.5),
        degree: 0,
      };
      gNodes.push(node);
      gNodeById[node.id] = node;
    });

    const seenEdge = new Set();
    function addEdge(src, tgt, kind) {
      if (!gNodeById[src] || !gNodeById[tgt] || src === tgt) return;
      const key = `${src}->${tgt}:${kind}`;
      if (seenEdge.has(key)) return;
      seenEdge.add(key);
      gEdges.push({ source: src, target: tgt, kind });
      gNodeById[src].degree++;
      gNodeById[tgt].degree++;
    }

    allDocs.forEach(d => {
      (d.amends || []).forEach(t => addEdge(d.id, t, "amends"));
      (d.supersedes || []).forEach(t => addEdge(d.id, t, "supersedes"));
      (d.related || []).forEach(t => { if (d.id < t) addEdge(d.id, t, "related"); });
      (d.topics || []).forEach(t => addEdge(d.id, `HUB::${t}`, "topic"));
    });
  }
  buildGraphModel();

  // Compute local neighborhood (2 hops)
  function getNeighborhood(centerId, maxHops = 2) {
    const visited = new Set([centerId]);
    let frontier = [centerId];
    for (let h = 0; h < maxHops; h++) {
      const next = [];
      gEdges.forEach(e => {
        if (!showHubs && e.kind === "topic") return;
        if (frontier.includes(e.source) && !visited.has(e.target)) { visited.add(e.target); next.push(e.target); }
        if (frontier.includes(e.target) && !visited.has(e.source)) { visited.add(e.source); next.push(e.source); }
      });
      frontier = next;
    }
    return visited;
  }

  // Canvas & Camera
  const canvas = document.getElementById("brainCanvas");
  const ctx = canvas.getContext("2d");
  let cam = { x: 0, y: 0, zoom: 0.78 };
  let draggingNode = null, panning = false, lastMouse = { x: 0, y: 0 }, hoveredId = null;
  let simEnergy = 1.0;

  function resizeCanvas() {
    const rect = canvas.parentElement.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.max(1, Math.floor(rect.width * dpr));
    canvas.height = Math.max(1, Math.floor(rect.height * dpr));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  window.addEventListener("resize", resizeCanvas);
  resizeCanvas();

  function screenToWorld(sx, sy) {
    const rect = canvas.getBoundingClientRect();
    return {
      x: (sx - rect.width / 2) / cam.zoom + cam.x,
      y: (sy - rect.height / 2) / cam.zoom + cam.y,
    };
  }

  function stepPhysics() {
    if (simEnergy < 0.008 && !draggingNode) return;
    const activeNodes = gNodes.filter(n => showHubs || !n._isHub);
    // Repulsion
    for (let i = 0; i < activeNodes.length; i++) {
      const a = activeNodes[i];
      for (let j = i + 1; j < activeNodes.length; j++) {
        const b = activeNodes[j];
        let dx = b.x - a.x, dy = b.y - a.y;
        let dist2 = dx * dx + dy * dy + 0.1;
        if (dist2 > 180000) continue;
        let dist = Math.sqrt(dist2);
        let force = (a._isHub || b._isHub ? 2800 : 1200) / dist2;
        let fx = (dx / dist) * force, fy = (dy / dist) * force;
        a.vx -= fx; a.vy -= fy;
        b.vx += fx; b.vy += fy;
      }
      // Gentle gravity toward center
      a.vx -= a.x * 0.0018;
      a.vy -= a.y * 0.0018;
    }
    // Spring attraction on edges
    gEdges.forEach(e => {
      if (!showHubs && e.kind === "topic") return;
      const a = gNodeById[e.source], b = gNodeById[e.target];
      const dx = b.x - a.x, dy = b.y - a.y;
      const dist = Math.sqrt(dx * dx + dy * dy) || 1;
      const targetLen = e.kind === "topic" ? 115 : (e.kind === "related" ? 95 : 70);
      const k = e.kind === "topic" ? 0.012 : 0.032;
      const f = (dist - targetLen) * k;
      const fx = (dx / dist) * f, fy = (dy / dist) * f;
      a.vx += fx; a.vy += fy;
      b.vx -= fx; b.vy -= fy;
    });
    activeNodes.forEach(n => {
      if (n === draggingNode) { n.vx = 0; n.vy = 0; return; }
      n.vx *= 0.84; n.vy *= 0.84;
      n.x += Math.max(-18, Math.min(18, n.vx)) * simEnergy;
      n.y += Math.max(-18, Math.min(18, n.vy)) * simEnergy;
    });
    simEnergy *= 0.992;
  }

  function draw() {
    stepPhysics();
    const rect = canvas.getBoundingClientRect();
    const w = rect.width, h = rect.height;
    const isLight = document.body.classList.contains("light");
    ctx.clearRect(0, 0, w, h);

    const matchedIds = new Set(allDocs.filter(matchesFilter).map(d => d.id));
    const localSet = (localOnly && selectedId) ? getNeighborhood(selectedId, 2) : null;

    ctx.save();
    ctx.translate(w / 2, h / 2);
    ctx.scale(cam.zoom, cam.zoom);
    ctx.translate(-cam.x, -cam.y);

    // Draw edges
    gEdges.forEach(e => {
      if (!showHubs && e.kind === "topic") return;
      const a = gNodeById[e.source], b = gNodeById[e.target];
      const inLocal = !localSet || (localSet.has(a.id) && localSet.has(b.id));
      const touchesSel = selectedId && (a.id === selectedId || b.id === selectedId);
      let alpha = inLocal ? (e.kind === "topic" ? 0.14 : 0.52) : 0.03;
      if (touchesSel) alpha = 0.92;

      ctx.beginPath();
      ctx.moveTo(a.x, a.y);
      ctx.lineTo(b.x, b.y);
      if (e.kind === "supersedes") {
        ctx.strokeStyle = `rgba(239,68,68,${alpha})`;
        ctx.lineWidth = touchesSel ? 2.6 : 1.7;
        ctx.setLineDash([]);
      } else if (e.kind === "amends") {
        ctx.strokeStyle = `rgba(234,179,8,${alpha})`;
        ctx.lineWidth = touchesSel ? 2.4 : 1.6;
        ctx.setLineDash([]);
      } else if (e.kind === "related") {
        ctx.strokeStyle = `rgba(56,189,248,${alpha})`;
        ctx.lineWidth = touchesSel ? 1.8 : 1.1;
        ctx.setLineDash([4, 3]);
      } else {
        ctx.strokeStyle = isLight ? `rgba(100,116,139,${alpha})` : `rgba(148,163,184,${alpha})`;
        ctx.lineWidth = 0.9;
        ctx.setLineDash([]);
      }
      ctx.stroke();

      // Arrowhead for directed legal actions
      if ((e.kind === "amends" || e.kind === "supersedes") && alpha > 0.1) {
        const ang = Math.atan2(b.y - a.y, b.x - a.x);
        const ax = b.x - Math.cos(ang) * (b.radius + 4);
        const ay = b.y - Math.sin(ang) * (b.radius + 4);
        ctx.beginPath();
        ctx.moveTo(ax, ay);
        ctx.lineTo(ax - 7 * Math.cos(ang - 0.4), ay - 7 * Math.sin(ang - 0.4));
        ctx.lineTo(ax - 7 * Math.cos(ang + 0.4), ay - 7 * Math.sin(ang + 0.4));
        ctx.closePath();
        ctx.fillStyle = e.kind === "supersedes" ? `rgba(239,68,68,${alpha})` : `rgba(234,179,8,${alpha})`;
        ctx.fill();
      }
    });
    ctx.setLineDash([]);

    // Draw nodes
    gNodes.forEach(n => {
      if (!showHubs && n._isHub) return;
      const isMatch = n._isHub || matchedIds.has(n.id);
      const inLocal = !localSet || localSet.has(n.id);
      const alpha = (isMatch && inLocal) ? 1.0 : 0.14;
      const isSel = n.id === selectedId;
      const isHov = n.id === hoveredId;

      ctx.globalAlpha = alpha;
      // Pulsing halo for cascade needs_review
      if (!n._isHub && (n.stale_warnings || []).length > 0) {
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.radius + 5, 0, Math.PI * 2);
        ctx.strokeStyle = "rgba(249,115,22,0.75)";
        ctx.lineWidth = 2;
        ctx.stroke();
      }

      ctx.beginPath();
      ctx.arc(n.x, n.y, n.radius + (isSel ? 3 : isHov ? 1.5 : 0), 0, Math.PI * 2);
      ctx.fillStyle = docColor(n);
      ctx.fill();
      if (isSel || isHov) {
        ctx.strokeStyle = isLight ? "#0f172a" : "#ffffff";
        ctx.lineWidth = isSel ? 2.5 : 1.5;
        ctx.stroke();
      }

      // Labels for hubs, selected, hovered, or zoomed-in docs
      if (n._isHub || isSel || isHov || cam.zoom > 1.15 || (localSet && inLocal)) {
        const label = n._isHub ? n.title : (n.title.length > 34 ? n.title.slice(0, 32) + "…" : n.title);
        ctx.font = n._isHub ? "700 11.5px Sarabun, sans-serif" : "600 10.5px Sarabun, sans-serif";
        ctx.fillStyle = isLight ? "#0f172a" : "#e2e8f0";
        ctx.textAlign = "center";
        ctx.fillText(label, n.x, n.y + n.radius + 13);
      }
      ctx.globalAlpha = 1.0;
    });

    ctx.restore();
    requestAnimationFrame(draw);
  }
  requestAnimationFrame(draw);

  // Mouse interactions on Canvas
  function hitTest(sx, sy) {
    const pt = screenToWorld(sx, sy);
    for (let i = gNodes.length - 1; i >= 0; i--) {
      const n = gNodes[i];
      if (!showHubs && n._isHub) continue;
      const dx = pt.x - n.x, dy = pt.y - n.y;
      if (dx * dx + dy * dy <= (n.radius + 6) * (n.radius + 6)) return n;
    }
    return null;
  }

  canvas.addEventListener("mousedown", e => {
    const rect = canvas.getBoundingClientRect();
    const hit = hitTest(e.clientX - rect.left, e.clientY - rect.top);
    lastMouse = { x: e.clientX, y: e.clientY };
    if (hit) {
      draggingNode = hit;
      selectNode(hit.id, false);
    } else {
      panning = true;
    }
  });
  window.addEventListener("mousemove", e => {
    const rect = canvas.getBoundingClientRect();
    if (draggingNode) {
      const pt = screenToWorld(e.clientX - rect.left, e.clientY - rect.top);
      draggingNode.x = pt.x; draggingNode.y = pt.y;
      simEnergy = Math.max(simEnergy, 0.25);
    } else if (panning) {
      cam.x -= (e.clientX - lastMouse.x) / cam.zoom;
      cam.y -= (e.clientY - lastMouse.y) / cam.zoom;
      lastMouse = { x: e.clientX, y: e.clientY };
    } else if (e.target === canvas) {
      const hit = hitTest(e.clientX - rect.left, e.clientY - rect.top);
      hoveredId = hit ? hit.id : null;
      canvas.style.cursor = hit ? "pointer" : "grab";
    }
  });
  window.addEventListener("mouseup", () => { draggingNode = null; panning = false; });
  canvas.addEventListener("wheel", e => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.12 : 0.89;
    cam.zoom = Math.max(0.25, Math.min(3.2, cam.zoom * factor));
  }, { passive: false });

  // Sidebar document list
  function renderDocList() {
    const listEl = document.getElementById("docList");
    const filtered = allDocs.filter(matchesFilter);
    listEl.innerHTML = `<div style="font-size:11.5px;color:var(--muted);padding:4px 6px;">พบ ${filtered.length} / ${allDocs.length} ฉบับ</div>` +
      filtered.map(d => {
        const dotCol = docColor(d);
        const warn = (d.stale_warnings || []).length ? " ⚠️" : "";
        return `<div class="doc-item ${d.id === selectedId ? 'selected' : ''}" data-id="${d.id}">
          <div class="doc-item-title"><span class="dot" style="background:${dotCol};margin-right:5px;"></span>${escapeHtml(d.title)}${warn}</div>
          <div class="doc-item-meta"><span>${d.doc_type}</span><span>พ.ศ. ${d.year_be || '-'}</span><span>${d.id}</span></div>
        </div>`;
      }).join("");
    listEl.querySelectorAll(".doc-item").forEach(el => {
      el.addEventListener("click", () => selectNode(el.dataset.id, true));
    });
  }

  function escapeHtml(s) {
    return String(s || "").replace(/[&<>"']/g, m => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[m]));
  }

  function focusCameraOn(id) {
    const n = gNodeById[id];
    if (!n) return;
    cam.x = n.x; cam.y = n.y;
    if (cam.zoom < 1.15) cam.zoom = 1.25;
  }

  function selectNode(id, panTo = true) {
    selectedId = id;
    if (panTo) focusCameraOn(id);
    renderDocList();
    renderInspector(id);
  }

  function linkChips(ids) {
    if (!ids || !ids.length) return "<span style='color:var(--muted)'>-</span>";
    return ids.map(tid => {
      const t = nodesMap[tid];
      const lbl = t ? `${t.title.slice(0, 48)}${t.title.length > 48 ? "…" : ""}` : tid;
      return `<span class="link-chip" data-jump="${tid}">${escapeHtml(lbl)}</span>`;
    }).join("");
  }

  function renderInspector(id) {
    const panel = document.getElementById("inspector");
    const node = gNodeById[id];
    if (!node) return;

    if (node._isHub) {
      const topic = node.title;
      const bucket = ((graphData.hubs || {}).topics || {})[topic] || { active: [], inactive: [] };
      panel.innerHTML = `
        <span class="badge b-hub">🔵 Topic Hub</span>
        <h2 style="margin-top:8px;">${escapeHtml(topic)}</h2>
        <div class="btn-row">
          <button class="action-btn primary" id="btnFilterThisTopic">🔍 กรองเฉพาะหัวข้อนี้</button>
          <button class="action-btn" id="btnFocusLocal">🎯 โฟกัส Local Graph</button>
        </div>
        <div class="sec-title">🟢 มีผลบังคับใช้ (${bucket.active.length})</div>
        <div>${linkChips(bucket.active)}</div>
        <div class="sec-title">🔴 ยกเลิก / ถูกแทนที่ (${bucket.inactive.length})</div>
        <div>${linkChips(bucket.inactive)}</div>
      `;
      panel.querySelector("#btnFilterThisTopic").onclick = () => {
        filterTopic = topic; topicSel.value = topic; renderDocList();
      };
      panel.querySelector("#btnFocusLocal").onclick = () => {
        localOnly = !localOnly; document.getElementById("toggleLocal").classList.toggle("active", localOnly);
      };
      bindInspectorJumps(panel);
      return;
    }

    const d = nodesMap[id];
    let banners = "";
    if (d.status === "cancelled" || d.status === "superseded") {
      banners += `<div class="alert-box alert-danger"><b>⛔ เอกสารนี้ไม่มีผลบังคับใช้แล้ว</b> (เก็บเนื้อหาเดิมไว้ตรวจสัญญาเก่า)<br>${d.cancelled_reason ? "เหตุผล: " + escapeHtml(d.cancelled_reason) : ""}</div>`;
    } else if (d.status === "amended") {
      banners += `<div class="alert-box alert-warning"><b>🟡 มีผลบังคับใช้ แต่มีการแก้ไขเพิ่มเติม</b> — โปรดอ่านควบคู่กับฉบับแก้ไขใน Timeline ด้านล่าง</div>`;
    }
    if ((d.stale_warnings || []).length) {
      banners += `<div class="alert-box alert-caution"><b>⚠️ แจ้งเตือนผลกระทบจากกฎหมายแก้ไขภายหลัง (Needs Review)</b><ul class="clean">` +
        d.stale_warnings.map(w => `<li>${escapeHtml(w.reason)}: <span class="link-chip" data-jump="${w.changer_id || w.law_id}">${escapeHtml(w.changer_title || w.law_title)}</span></li>`).join("") +
        `</ul></div>`;
    }

    // Chronological Timeline
    let timelineHtml = "";
    if ((d.amended_by || []).length || (d.superseded_by || []).length) {
      const steps = [`<li><b>พ.ศ. ${d.year_be || '-'} (ฉบับตั้งต้น):</b> ${escapeHtml(d.title)}</li>`];
      (d.amended_by || []).forEach(aid => {
        const am = nodesMap[aid]; if (!am) return;
        const dets = (am.amendment_details || []).length ? `<br><small style="color:var(--muted)">${escapeHtml(am.amendment_details.join(" · "))}</small>` : "";
        steps.push(`<li><b>🟡 พ.ศ. ${am.year_be || '-'}:</b> <span class="link-chip" data-jump="${aid}">${escapeHtml(am.title)}</span>${dets}</li>`);
      });
      (d.superseded_by || []).forEach(sid => {
        const sp = nodesMap[sid]; if (!sp) return;
        steps.push(`<li><b>🔴 พ.ศ. ${sp.year_be || '-'} (ยกเลิก/แทนที่):</b> <span class="link-chip" data-jump="${sid}">${escapeHtml(sp.title)}</span></li>`);
      });
      timelineHtml = `<div class="sec-title">📜 ประวัติการแก้ไข/ยกเลิก (Timeline)</div><ol style="padding-left:18px;line-height:1.6;font-size:12.5px;">${steps.join("")}</ol>`;
    }

    panel.innerHTML = `
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px;">
        ${statusBadgeHtml(d.status)}
        <span class="badge" style="background:var(--card);border:1px solid var(--border);">${escapeHtml(d.doc_type)}</span>
        <span class="badge" style="background:var(--card);border:1px solid var(--border);">พ.ศ. ${d.year_be || '-'}</span>
      </div>
      <h2>${escapeHtml(d.title)}</h2>
      <div style="font-size:12px;color:var(--muted);margin-bottom:6px;">
        ID: <code>${d.id}</code> · วันที่: ${d.doc_date || '-'} ${d.effective_date ? `· มีผล: <b>${escapeHtml(d.effective_date)}</b>` : ""} · ${d.pages || 0} หน้า
      </div>
      <div class="btn-row">
        <button class="action-btn primary" id="btnReadMd">📖 อ่านเนื้อหาฉบับเต็ม</button>
        <button class="action-btn" id="btnFocusLocal">🎯 Local Graph</button>
        ${d.source_url ? `<a class="action-btn" href="${escapeHtml(d.source_url)}" target="_blank" rel="noopener">📄 PDF ต้นฉบับ</a>` : ""}
      </div>
      ${banners}
      ${timelineHtml}
      <div class="sec-title">สรุปสาระสำคัญ</div>
      <p style="margin:4px 0;line-height:1.6;">${escapeHtml(d.summary_1line || "รอคิววิเคราะห์เชิงลึกในรอบ 07:00 น.")}</p>
      ${(d.key_points || []).length ? `<ul class="clean">${d.key_points.map(k => `<li>${escapeHtml(k)}</li>`).join("")}</ul>` : ""}
      ${(d.amendment_details || []).length ? `<div class="sec-title">✏️ ข้อ/มาตราที่แก้ไข</div><ul class="clean">${d.amendment_details.map(k => `<li>${escapeHtml(k)}</li>`).join("")}</ul>` : ""}
      ${(d.practical_notes || []).length ? `<div class="sec-title">💡 ข้อควรระวังหน้างาน</div><ul class="clean">${d.practical_notes.map(k => `<li>${escapeHtml(k)}</li>`).join("")}</ul>` : ""}
      <div class="sec-title">ความเชื่อมโยง (Neuro Synapses)</div>
      <div style="font-size:12px;line-height:1.8;">
        <div><b>หัวข้อ:</b> ${(d.topics || []).map(t => `<span class="link-chip" data-jump="HUB::${escapeHtml(t)}">🔵 ${escapeHtml(t)}</span>`).join("") || "-"}</div>
        <div><b>อ้างถึง พ.ร.บ. 2560:</b> ${(d.cites_sections || []).slice(0, 14).map(s => `<span class="chip">${escapeHtml(s)}</span>`).join(" ") || "-"}</div>
        ${(d.amends || []).length ? `<div><b>แก้ไขเพิ่มเติมฉบับเดิม:</b> ${linkChips(d.amends)}</div>` : ""}
        ${(d.amended_by || []).length ? `<div><b>ถูกแก้ไขโดย:</b> ${linkChips(d.amended_by)}</div>` : ""}
        ${(d.supersedes || []).length ? `<div><b>ยกเลิก/แทนที่:</b> ${linkChips(d.supersedes)}</div>` : ""}
        ${(d.superseded_by || []).length ? `<div><b>ถูกแทนที่โดย:</b> ${linkChips(d.superseded_by)}</div>` : ""}
        ${(d.related || []).length ? `<div><b>เกี่ยวข้อง:</b> ${linkChips(d.related)}</div>` : ""}
      </div>
    `;

    panel.querySelector("#btnFocusLocal").onclick = () => {
      localOnly = !localOnly; document.getElementById("toggleLocal").classList.toggle("active", localOnly);
    };
    panel.querySelector("#btnReadMd").onclick = () => openMarkdownReader(d);
    bindInspectorJumps(panel);
  }

  function bindInspectorJumps(container) {
    container.querySelectorAll("[data-jump]").forEach(el => {
      el.addEventListener("click", () => {
        switchTab("graph");
        selectNode(el.dataset.jump, true);
      });
    });
  }

  async function openMarkdownReader(d) {
    const modal = document.getElementById("readerModal");
    document.getElementById("modalTitle").textContent = d.title;
    const body = document.getElementById("modalBody");
    body.textContent = "กำลังโหลดเนื้อหาฉบับเต็มจาก Vault...";
    modal.classList.add("open");
    try {
      const resp = await fetch(encodeURI(d.vault_path), { cache: "no-store" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      body.textContent = await resp.text();
    } catch (err) {
      body.textContent = `ไม่สามารถโหลดไฟล์ Markdown ผ่านเบราว์เซอร์ได้ (${err.message})\n\nเส้นทางไฟล์ใน Vault: ${d.vault_path}\n(หากเปิดผ่าน GitHub Pages จะโหลดได้ทันที หรือเปิดอ่านได้เต็มรูปแบบในแอป Obsidian)`;
    }
  }
  document.getElementById("closeModal").onclick = () => document.getElementById("readerModal").classList.remove("open");
  document.getElementById("readerModal").onclick = e => { if (e.target.id === "readerModal") e.target.classList.remove("open"); };

  // Render alternative tabs
  function renderChainsTab() {
    const el = document.getElementById("view-chains");
    const chains = graphData.chains || {};
    const ams = chains.amendments || [];
    const sups = chains.supersessions || [];
    const warns = allDocs.filter(d => (d.stale_warnings || []).length > 0);
    el.innerHTML = `
      <h2>⛓️ สายโซ่การแก้ไขและยกเลิกกฎหมาย (${ams.length} สายแก้ไข · ${sups.length} สายยกเลิก · ${warns.length} เตือนลูกโซ่)</h2>
      <h3>⚠️ เอกสารที่ควรตรวจทานความทันสมัย (Cascade Warnings)</h3>
      ${warns.length ? warns.map(d => `<div class="chain-card">
        <div><span class="badge b-warn">⚠️ Needs Review</span> <span class="link-chip" data-jump="${d.id}">${escapeHtml(d.title)}</span></div>
        <ul class="clean">${d.stale_warnings.map(w => `<li>${escapeHtml(w.reason)} → <span class="link-chip" data-jump="${w.changer_id || w.law_id}">${escapeHtml(w.changer_title || w.law_title)}</span></li>`).join("")}</ul>
      </div>`).join("") : "<p style='color:var(--muted)'>ไม่มีเอกสารค้างตรวจทาน</p>"}
      <h3>🟡 สายโซ่การแก้ไขเพิ่มเติม (Amendment Chains)</h3>
      ${ams.map(c => `<div class="chain-card">
        <div><b>ฉบับหลัก:</b> <span class="link-chip" data-jump="${c.base_id}">${escapeHtml(c.base_title)}</span></div>
        <div style="margin-top:6px;">↳ <b>แก้ไขโดย:</b> ${c.amended_by.map(a => `<span class="link-chip" data-jump="${a.id}">พ.ศ. ${a.year_be || '-'} · ${escapeHtml(a.title)}</span>`).join(" → ")}</div>
      </div>`).join("")}
      <h3>🔴 สายโซ่การยกเลิก/แทนที่ (Supersession Chains)</h3>
      ${sups.map(c => `<div class="chain-card">
        <div><s><span class="link-chip" data-jump="${c.old_id}">${escapeHtml(c.old_title)}</span></s></div>
        <div style="margin-top:6px;">↳ <b>แทนที่โดย:</b> ${c.replaced_by.map(r => `<span class="link-chip" data-jump="${r.id}">${escapeHtml(r.title)}</span>`).join(", ")}</div>
      </div>`).join("")}
    `;
    bindInspectorJumps(el);
  }

  function renderChangelogTab() {
    const el = document.getElementById("view-changelog");
    el.innerHTML = `<h2>📜 บันทึกการเปลี่ยนแปลงสถานะกฎหมาย (LEGAL_CHANGELOG)</h2>` + (
      changelog.length
        ? `<table class="catalog"><thead><tr><th>วันที่</th><th>เหตุการณ์</th><th>เอกสาร</th><th>รายละเอียด</th></tr></thead><tbody>` +
          changelog.map(ev => `<tr data-jump="${ev.neuron_id}"><td><code>${escapeHtml(ev.date)}</code></td><td>${escapeHtml(ev.event_type)}</td><td><b>${escapeHtml(ev.title || ev.neuron_id)}</b></td><td>${escapeHtml(ev.detail)}</td></tr>`).join("") +
          `</tbody></table>`
        : `<p style="color:var(--muted)">ยังไม่มีการเปลี่ยนแปลงสถานะกฎหมายเพิ่มเติม</p>`
    );
    bindInspectorJumps(el);
  }

  function renderCatalogTab() {
    const el = document.getElementById("view-catalog");
    const docs = allDocs.filter(matchesFilter);
    el.innerHTML = `<h2>📋 สารบัญเอกสารทั้งหมด (${docs.length} ฉบับ)</h2>
      <table class="catalog"><thead><tr><th>สถานะ</th><th>พ.ศ.</th><th>ประเภท</th><th>ชื่อเรื่อง</th><th>สรุป 1 บรรทัด</th></tr></thead><tbody>` +
      docs.map(d => `<tr data-jump="${d.id}"><td>${statusBadgeHtml(d.status)}</td><td>${d.year_be || '-'}</td><td>${escapeHtml(d.doc_type)}</td><td><b>${escapeHtml(d.title)}</b></td><td>${escapeHtml(d.summary_1line || "-")}</td></tr>`).join("") +
      `</tbody></table>`;
    bindInspectorJumps(el);
  }

  function switchTab(tab) {
    document.querySelectorAll(".tab-btn[data-tab]").forEach(b => b.classList.toggle("active", b.dataset.tab === tab));
    document.querySelectorAll(".alt-view").forEach(v => v.classList.remove("active"));
    if (tab !== "graph") {
      const target = document.getElementById(`view-${tab}`);
      if (target) target.classList.add("active");
      if (tab === "chains") renderChainsTab();
      if (tab === "changelog") renderChangelogTab();
      if (tab === "catalog") renderCatalogTab();
    }
  }
  document.querySelectorAll(".tab-btn[data-tab]").forEach(b => b.addEventListener("click", () => switchTab(b.dataset.tab)));

  // Controls & filters
  document.getElementById("searchBox").addEventListener("input", e => {
    searchQuery = e.target.value.trim().toLowerCase();
    renderDocList();
    if (document.getElementById("view-catalog").classList.contains("active")) renderCatalogTab();
  });
  document.querySelectorAll("#statusFilters .chip").forEach(ch => {
    ch.addEventListener("click", () => {
      document.querySelectorAll("#statusFilters .chip").forEach(c => c.classList.remove("active"));
      ch.classList.add("active");
      filterStatus = ch.dataset.status;
      renderDocList();
    });
  });
  typeSel.onchange = () => { filterType = typeSel.value; renderDocList(); };
  topicSel.onchange = () => { filterTopic = topicSel.value; renderDocList(); };
  yearSel.onchange = () => { filterYear = yearSel.value; renderDocList(); };
  document.getElementById("toggleHubs").onclick = e => {
    showHubs = !showHubs; e.target.classList.toggle("active", showHubs); simEnergy = 0.5;
  };
  document.getElementById("toggleLocal").onclick = e => {
    localOnly = !localOnly; e.target.classList.toggle("active", localOnly);
  };
  document.getElementById("resetCam").onclick = () => { cam = { x: 0, y: 0, zoom: 0.78 }; simEnergy = 0.4; };
  document.getElementById("themeToggle").onclick = () => document.body.classList.toggle("light");

  renderDocList();
  // Auto-select core Act or first active doc on boot
  const initialDoc = allDocs.find(d => d.doc_type === "พ.ร.บ.") || allDocs[0];
  if (initialDoc) selectNode(initialDoc.id, false);
})();
</script>
</body>
</html>
"""


def write_web_scanner(
    vault_dir: Path,
    graph_data: Dict[str, Any],
    changelog_history: List[Dict[str, Any]] | None = None,
) -> Path:
    """Generate vault/index.html, vault/.nojekyll, and vault/README.md for GitHub Pages + offline use."""
    graph_json = json.dumps(graph_data, ensure_ascii=False).replace("</", "<\\/")
    changelog_json = json.dumps(changelog_history or [], ensure_ascii=False).replace("</", "<\\/")
    html = (
        _SCANNER_HTML_TEMPLATE
        .replace("__EMBEDDED_GRAPH_JSON__", graph_json)
        .replace("__EMBEDDED_CHANGELOG_JSON__", changelog_json)
    )
    index_path = vault_dir / "index.html"
    write_text_atomic(index_path, html)
    write_text_atomic(vault_dir / ".nojekyll", "")

    meta = graph_data.get("meta", {})
    sc = meta.get("status_counts", {})
    readme = f"""# 🧠 gprocurement-brain — Neuro-Link Legal Brain & Obsidian Vault

คลังสมองกฎหมายจัดซื้อจัดจ้างภาครัฐของไทย (พ.ร.บ. พ.ศ. 2560 · กฎกระทรวง · ระเบียบกระทรวงการคลัง · หนังสือเวียน กวจ.) สร้างและอัปเดตอัตโนมัติทุกเช้า 07:00 น. (`Asia/Bangkok`)

## 🔬 เปิดเครื่องสแกนสมองทันที (ไม่ต้องติดตั้งโปรแกรม)
- **Web Brain X-Ray Scanner:** https://toonsmith1.github.io/gprocurement-brain/

## 🗂️ เปิดเป็น Obsidian Vault (ไม่ต้องใช้ Google Drive for Desktop)
1. โคลนด้วย Git (`git clone https://github.com/toonsmith1/gprocurement-brain.git`) หรือกด **Code → Download ZIP**
2. เปิดแอป **Obsidian** → **Open folder as vault** → เลือกโฟลเดอร์ `gprocurement-brain`
3. เริ่มจากบุ๊กมาร์ก `00_MOC/BRAIN_MAP.md` หรือกด `Ctrl+G` / `Cmd+G` ดู Graph View (ตั้งค่าสี 6 กลุ่มและ Bookmarks ไว้ให้แล้ว)

## สถานะสมองล่าสุด
- อัปเดต: `{graph_data.get('built_at', '')}`
- นิวรอนทั้งหมด: **{meta.get('total_neurons', 0)}** ฉบับ (🟢 Active: **{sc.get('active', 0)}** · 🟡 Amended: **{sc.get('amended', 0)}** · 🔴 Superseded: **{sc.get('superseded', 0)}** · 🔴 Cancelled: **{sc.get('cancelled', 0)}**)
- ไซแนปส์รวม: **{meta.get('total_synapses', 0)}** เส้น · แจ้งเตือนผลกระทบลูกโซ่: **{meta.get('needs_review_count', 0)}** ฉบับ
"""
    write_text_atomic(vault_dir / "README.md", readme)
    return index_path
