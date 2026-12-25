"""Self-contained Interactive 3D/2D Neuro-Link Brain X-Ray Web Scanner (index.html).

Generates vault/index.html + vault/.nojekyll + vault/README.md so the Obsidian Vault
doubles as a live GitHub Pages 3D Brain X-Ray Scanner AND works offline via file://.
Zero external CDN / WebGL dependencies (60 FPS pure Canvas 3D projection, safe for
restricted corporate/government networks and mobile touchscreens).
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
<title>🧠 3D Neuro-Link Brain X-Ray Scanner — กฎหมายจัดซื้อจัดจ้างภาครัฐ</title>
<style>
:root {
  --bg: #050a14;
  --panel: rgba(13, 20, 36, 0.90);
  --panel-solid: #0d1424;
  --card: rgba(26, 38, 62, 0.78);
  --border: rgba(100, 130, 180, 0.24);
  --text: #e2e8f0;
  --muted: #94a3b8;
  --accent: #38bdf8;
  --blue: #3b82f6;
  --green: #22c55e;
  --amber: #eab308;
  --orange: #f97316;
  --red: #ef4444;
  --purple: #a855f7;
}
body.light {
  --bg: #f1f5f9;
  --panel: rgba(255, 255, 255, 0.93);
  --panel-solid: #ffffff;
  --card: #f8fafc;
  --border: #cbd5e1;
  --text: #0f172a;
  --muted: #475569;
  --accent: #2563eb;
}
* { box-sizing: border-box; }
html, body {
  margin: 0; padding: 0; width: 100%; height: 100%;
  background: var(--bg); color: var(--text);
  font-family: "Sarabun", "Noto Sans Thai", "Tahoma", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  font-size: 14px; overflow: hidden;
}
.app { display: flex; flex-direction: column; height: 100vh; width: 100vw; position: relative; }

/* Topbar */
.topbar {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  padding: 8px 14px; background: var(--panel); border-bottom: 1px solid var(--border);
  backdrop-filter: blur(12px); flex-shrink: 0; flex-wrap: wrap; z-index: 25;
  transition: transform 0.28s cubic-bezier(0.22, 1, 0.36, 1), margin-top 0.28s ease, opacity 0.22s ease;
}
.app.ui-hidden .topbar {
  margin-top: -58px; transform: translateY(-100%); opacity: 0; pointer-events: none;
}
.brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 15px; }
.brand small { color: var(--muted); font-weight: 400; font-size: 12px; }
.tabs { display: flex; gap: 5px; flex-wrap: wrap; align-items: center; }
.tab-btn {
  background: transparent; color: var(--muted); border: 1px solid var(--border);
  padding: 5px 10px; border-radius: 8px; cursor: pointer; font-size: 12.5px; font-weight: 600;
  transition: all 0.16s ease;
}
.tab-btn:hover { color: var(--text); border-color: var(--accent); background: rgba(56,189,248,0.1); }
.tab-btn.active { background: var(--blue); color: #fff; border-color: var(--blue); box-shadow: 0 0 12px rgba(59,130,246,0.35); }
.stats-strip { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 12px; }
.pill {
  display: inline-flex; align-items: center; gap: 5px; padding: 3px 8px;
  border-radius: 999px; background: var(--card); border: 1px solid var(--border);
  white-space: nowrap;
}
.dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; flex-shrink: 0; }

/* Full-bleed stage with floating slide-in/out side panels */
.stage { position: relative; flex: 1; min-height: 0; overflow: hidden; }
.workspace { position: absolute; inset: 0; overflow: hidden; background: var(--bg); }
canvas#brainCanvas { width: 100%; height: 100%; display: block; cursor: grab; touch-action: none; }
canvas#brainCanvas:active { cursor: grabbing; }

/* Slide-in/out Left Sidebar */
.sidebar {
  position: absolute; top: 12px; bottom: 12px; left: 12px; width: 300px;
  background: var(--panel); border: 1px solid var(--border); border-radius: 14px;
  backdrop-filter: blur(14px); box-shadow: 0 14px 40px rgba(0,0,0,0.45);
  display: flex; flex-direction: column; overflow: hidden; z-index: 15;
  transform: translateX(0); opacity: 1;
  transition: transform 0.3s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.25s ease;
}
.sidebar.collapsed {
  transform: translateX(calc(-100% - 24px)); opacity: 0; pointer-events: none;
}

/* Slide-in/out Right Inspector */
.inspector {
  position: absolute; top: 12px; bottom: 12px; right: 12px; width: 380px;
  background: var(--panel); border: 1px solid var(--border); border-radius: 14px;
  backdrop-filter: blur(14px); box-shadow: 0 14px 40px rgba(0,0,0,0.45);
  display: flex; flex-direction: column; overflow: hidden; z-index: 15;
  transform: translateX(0); opacity: 1;
  transition: transform 0.3s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.25s ease;
}
.inspector.collapsed {
  transform: translateX(calc(100% + 24px)); opacity: 0; pointer-events: none;
}
.panel-head {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  padding: 9px 12px; border-bottom: 1px solid var(--border); flex-shrink: 0;
  font-weight: 700; font-size: 13px;
}
.icon-btn {
  background: var(--card); color: var(--muted); border: 1px solid var(--border);
  border-radius: 7px; padding: 3px 8px; cursor: pointer; font-size: 12px; font-weight: 600;
}
.icon-btn:hover { color: var(--text); border-color: var(--accent); }
.inspector-body { flex: 1; overflow-y: auto; padding: 12px 14px; }

/* Floating Edge Toggle Handles */
.edge-toggle {
  position: absolute; top: 50%; transform: translateY(-50%); z-index: 18;
  background: var(--panel); color: var(--text); border: 1px solid var(--border);
  backdrop-filter: blur(10px); box-shadow: 0 8px 24px rgba(0,0,0,0.35);
  cursor: pointer; padding: 10px 8px; font-size: 12px; font-weight: 700;
  display: flex; align-items: center; gap: 5px; transition: all 0.22s ease;
}
.edge-toggle:hover { border-color: var(--accent); color: var(--accent); }
.edge-left { left: 0; border-left: none; border-radius: 0 10px 10px 0; }
.edge-right { right: 0; border-right: none; border-radius: 10px 0 0 10px; }
.edge-toggle.hidden, .app.ui-hidden .edge-toggle { opacity: 0; pointer-events: none; }

/* Floating Top-Center Canvas HUD */
.canvas-hud {
  position: absolute; top: 12px; left: 50%; transform: translateX(-50%);
  display: flex; gap: 5px; flex-wrap: wrap; justify-content: center; z-index: 12;
  padding: 5px 8px; border-radius: 12px; background: var(--panel);
  border: 1px solid var(--border); backdrop-filter: blur(12px);
  box-shadow: 0 8px 24px rgba(0,0,0,0.32); max-width: calc(100vw - 24px);
  transition: transform 0.28s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.22s ease;
}
.app.ui-hidden .canvas-hud {
  transform: translate(-50%, -80px); opacity: 0; pointer-events: none;
}
.hud-btn {
  background: transparent; color: var(--text); border: 1px solid var(--border);
  padding: 4px 8px; border-radius: 7px; cursor: pointer; font-size: 12px; font-weight: 600;
  transition: all 0.15s ease; white-space: nowrap;
}
.hud-btn:hover { border-color: var(--accent); color: var(--accent); }
.hud-btn.active { background: var(--blue); color: #fff; border-color: var(--blue); box-shadow: 0 0 10px rgba(59,130,246,0.4); }

/* Floating Bottom-Center Legend */
.legend {
  position: absolute; bottom: 12px; left: 50%; transform: translateX(-50%);
  display: flex; gap: 10px; flex-wrap: wrap; justify-content: center;
  padding: 6px 12px; border-radius: 999px; background: var(--panel); color: var(--text);
  border: 1px solid var(--border); font-size: 11.5px; z-index: 12; backdrop-filter: blur(12px);
  box-shadow: 0 6px 20px rgba(0,0,0,0.3); max-width: calc(100vw - 24px);
  transition: transform 0.28s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.22s ease;
}
.app.ui-hidden .legend {
  transform: translate(-50%, 70px); opacity: 0; pointer-events: none;
}
.legend span { display: inline-flex; align-items: center; gap: 5px; white-space: nowrap; }
.hint-tag { color: var(--muted); font-size: 11px; border-left: 1px solid var(--border); padding-left: 8px; }

/* Whisper-subtle corner button to restore menus when everything is hidden */
.restore-ui-btn {
  position: absolute; bottom: 14px; right: 14px; z-index: 30;
  padding: 6px 12px; border-radius: 999px; border: 1px solid var(--border);
  background: var(--panel); color: var(--text); cursor: pointer; font-size: 12px; font-weight: 600;
  backdrop-filter: blur(10px); opacity: 0; pointer-events: none;
  transition: opacity 0.25s ease, transform 0.25s ease, border-color 0.15s ease;
  transform: translateY(10px);
}
.app.ui-hidden .restore-ui-btn {
  opacity: 0.38; pointer-events: auto; transform: translateY(0);
}
.app.ui-hidden .restore-ui-btn:hover {
  opacity: 1; border-color: var(--accent); color: var(--accent);
}

/* Sidebar Controls */
.sidebar-section { padding: 10px 12px; border-bottom: 1px solid var(--border); flex-shrink: 0; }
.search-input {
  width: 100%; padding: 8px 10px; border-radius: 8px; border: 1px solid var(--border);
  background: var(--card); color: var(--text); font-size: 13px; outline: none;
}
.search-input:focus { border-color: var(--accent); box-shadow: 0 0 0 2px rgba(56,189,248,0.18); }
.filter-row { display: flex; gap: 4px; flex-wrap: wrap; margin-top: 8px; }
.chip {
  font-size: 11.5px; padding: 3px 7px; border-radius: 6px; border: 1px solid var(--border);
  background: var(--card); color: var(--muted); cursor: pointer; user-select: none;
}
.chip.active { background: rgba(56,189,248,0.18); border-color: var(--accent); color: var(--text); font-weight: 600; }
select.ctrl {
  width: 100%; margin-top: 6px; padding: 6px 8px; border-radius: 7px;
  border: 1px solid var(--border); background: var(--card); color: var(--text); font-size: 12.5px;
}
.doc-list { flex: 1; overflow-y: auto; padding: 6px 8px; }
.doc-item {
  padding: 7px 9px; border-radius: 8px; cursor: pointer; margin-bottom: 4px;
  border: 1px solid transparent; transition: all 0.14s ease;
}
.doc-item:hover { background: var(--card); border-color: var(--border); }
.doc-item.selected { background: rgba(56,189,248,0.16); border-color: var(--accent); }
.doc-item-title { font-size: 12.5px; font-weight: 600; line-height: 1.35; }
.doc-item-meta { font-size: 11px; color: var(--muted); margin-top: 3px; display: flex; gap: 6px; flex-wrap: wrap; }

/* Inspector Styling */
.inspector h2 { margin: 0 0 8px 0; font-size: 15.5px; line-height: 1.4; }
.badge { display: inline-block; padding: 2px 8px; border-radius: 6px; font-size: 11.5px; font-weight: 700; }
.b-active { background: rgba(34,197,94,0.18); color: var(--green); border: 1px solid rgba(34,197,94,0.4); }
.b-amended { background: rgba(234,179,8,0.18); color: var(--amber); border: 1px solid rgba(234,179,8,0.4); }
.b-superseded, .b-cancelled { background: rgba(239,68,68,0.18); color: var(--red); border: 1px solid rgba(239,68,68,0.4); }
.b-warn { background: rgba(249,115,22,0.18); color: var(--orange); border: 1px solid rgba(249,115,22,0.4); }
.b-hub { background: rgba(59,130,246,0.18); color: var(--accent); border: 1px solid rgba(59,130,246,0.4); }
.b-sec { background: rgba(45,212,191,0.18); color: #2dd4bf; border: 1px solid rgba(45,212,191,0.45); }
.b-clause { background: rgba(244,114,182,0.18); color: #f472b6; border: 1px solid rgba(244,114,182,0.45); }
.hud-btn.xray-active {
  background: linear-gradient(135deg, rgba(20,184,166,0.34), rgba(56,189,248,0.28));
  border-color: #2dd4bf; color: #ccfbf1;
  box-shadow: 0 0 14px rgba(45,212,191,0.45);
}
body.light .hud-btn.xray-active { color: #0f766e; background: rgba(20,184,166,0.18); }
.xray-only { display: none !important; }
.app.deep-xray .xray-only { display: inline-flex !important; }
.alert-box { padding: 9px 11px; border-radius: 8px; margin: 10px 0; font-size: 12.5px; line-height: 1.5; }
.alert-danger { background: rgba(239,68,68,0.14); border-left: 4px solid var(--red); }
.alert-caution { background: rgba(249,115,22,0.14); border-left: 4px solid var(--orange); }
.alert-warning { background: rgba(234,179,8,0.14); border-left: 4px solid var(--amber); }
.sec-title {
  font-size: 11.5px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em;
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
.action-btn.primary { background: var(--blue); border-color: var(--blue); color: #fff; }
.action-btn:hover { opacity: 0.92; border-color: var(--accent); }
ul.clean { margin: 4px 0; padding-left: 18px; line-height: 1.55; font-size: 13px; }

/* Alt Tabs */
.alt-view {
  position: absolute; inset: 0; overflow-y: auto; padding: 20px 26px; background: var(--bg);
  display: none; z-index: 20;
}
.alt-view.active { display: block; }
.chain-card {
  background: var(--panel-solid); border: 1px solid var(--border); border-radius: 10px;
  padding: 12px 14px; margin-bottom: 10px;
}
table.catalog { width: 100%; border-collapse: collapse; font-size: 12.5px; }
table.catalog th, table.catalog td {
  padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; vertical-align: top;
}
table.catalog th { background: var(--panel-solid); position: sticky; top: 0; }
table.catalog tr:hover { background: var(--card); cursor: pointer; }

/* Reader Modal */
.modal-backdrop {
  position: fixed; inset: 0; background: rgba(0,0,0,0.72); z-index: 60;
  display: none; align-items: center; justify-content: center; padding: 18px;
}
.modal-backdrop.open { display: flex; }
.modal {
  background: var(--panel-solid); border: 1px solid var(--border); border-radius: 14px;
  max-width: 900px; width: 100%; max-height: 88vh; display: flex; flex-direction: column; overflow: hidden;
}
.modal-header {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 12px 16px; border-bottom: 1px solid var(--border); font-weight: 700;
}
.modal-body {
  padding: 16px; overflow-y: auto; white-space: pre-wrap; line-height: 1.75; font-size: 13.5px;
}

@media (max-width: 900px) {
  .sidebar { width: calc(100vw - 24px); max-width: 340px; }
  .inspector { width: calc(100vw - 24px); max-width: 390px; }
  .legend { font-size: 10.5px; gap: 7px; padding: 5px 10px; }
  .hint-tag { display: none; }
}
</style>
</head>
<body>
<div class="app" id="appRoot">
  <div class="topbar">
    <div class="brand">
      <span>🧠 3D Neuro-Link Brain X-Ray</span>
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

  <div class="stage">
    <section class="workspace">
      <canvas id="brainCanvas"></canvas>

      <div class="canvas-hud">
        <button class="hud-btn" id="hudToggleLeft" title="ซ่อน/แสดงแถบค้นหาซ้าย">🔍 ค้นหา</button>
        <button class="hud-btn active" id="toggle3D" title="สลับโหมดหมุน 3D Hologram / 2D แบน">🧊 โหมด 3D</button>
        <button class="hud-btn active" id="toggleOrbit" title="หมุนทรงกลมสมองอัตโนมัติ">🌀 หมุนอัตโนมัติ</button>
        <button class="hud-btn active" id="toggleHubs">🔵 Hubs</button>
        <button class="hud-btn" id="toggleDeepXray" title="สแกนสมองย่อย: แตกนิวรอนรายมาตราและรายข้อครบทุกไซแนปส์ (กด X)">🧬 Deep X-Ray</button>
        <button class="hud-btn" id="toggleInactive" title="แสดง/ซ่อนเอกสารที่ยกเลิกหรือถูกแทนที่แล้ว (ซ่อนเป็นค่าเริ่มต้น)">🔴 แสดงยกเลิก</button>
        <button class="hud-btn active" id="togglePulses" title="แสงสัญญาณประสาทวิ่งตามไซแนปส์">✨ สัญญาณ</button>
        <button class="hud-btn active" id="toggleLabels" title="แสดง/ซ่อนตัวหนังสือชื่อนิวรอนบนกราฟ (กด L)">🏷️ ตัวหนังสือ</button>
        <button class="hud-btn" id="toggleLocal">🎯 Local</button>
        <button class="hud-btn" id="zoomIn" title="ซูมเข้า">＋</button>
        <button class="hud-btn" id="zoomOut" title="ซูมออก">－</button>
        <button class="hud-btn" id="resetCam" title="จัดกลางใหม่">🔄</button>
        <button class="hud-btn" id="toggleZen" title="ซ่อนเมนูและแถบทั้งหมดเพื่อชมสมองเต็มจอ (กด H, F หรือดับเบิลคลิกพื้นที่ว่าง)">👁️ ซ่อนเมนูทั้งหมด</button>
        <button class="hud-btn" id="hudToggleRight" title="ซ่อน/แสดงแถบรายละเอียดขวา">📋 รายละเอียด</button>
      </div>

      <button class="restore-ui-btn" id="restoreUiBtn" title="แสดงแถบเมนูและเครื่องมือ (กด H หรือ Esc)">👁️ แสดงเมนู</button>

      <div class="legend">
        <span><i class="dot" style="background:var(--blue);box-shadow:0 0 6px var(--blue)"></i> Topic Hub</span>
        <span class="xray-only"><i class="dot" style="background:#2dd4bf;box-shadow:0 0 6px #2dd4bf"></i> มาตรา (Section)</span>
        <span class="xray-only"><i class="dot" style="background:#f472b6;box-shadow:0 0 6px #f472b6"></i> ข้อระเบียบ (Clause)</span>
        <span><i class="dot" style="background:var(--purple);box-shadow:0 0 6px var(--purple)"></i> บทวิเคราะห์และคู่มือ</span>
        <span><i class="dot" style="background:var(--green);box-shadow:0 0 6px var(--green)"></i> Active</span>
        <span><i class="dot" style="background:#06b6d4;box-shadow:0 0 6px #06b6d4"></i> กฎหมายที่เกี่ยวข้อง</span>
        <span><i class="dot" style="background:var(--amber);box-shadow:0 0 6px var(--amber)"></i> Amended</span>
        <span><i class="dot" style="background:var(--orange);box-shadow:0 0 6px var(--orange)"></i> Needs Review</span>
        <span><i class="dot" style="background:var(--red);box-shadow:0 0 6px var(--red)"></i> Cancelled/Superseded</span>
        <span class="hint-tag" id="modeHint">🖱️ ลากเมาส์หมุน 3D 360° · กด X เปิด Deep X-Ray · กด H ซ่อนเมนู</span>
      </div>
    </section>

    <button class="edge-toggle edge-left hidden" id="openLeftEdge" title="เปิดแถบค้นหาและสารบัญ">▶ 🔍</button>
    <button class="edge-toggle edge-right hidden" id="openRightEdge" title="เปิดแถบรายละเอียดนิวรอน">📋 ◀</button>

    <aside class="sidebar" id="leftSidebar">
      <div class="panel-head">
        <span>🔍 ค้นหา &amp; กรองนิวรอน</span>
        <button class="icon-btn" id="closeLeftBtn" title="ซ่อนแถบซ้าย">◀ ซ่อน</button>
      </div>
      <div class="sidebar-section">
        <input id="searchBox" class="search-input" placeholder="ค้นหาชื่อเรื่อง, มาตรา 56, ข้อ 27, ว 123..." />
        <div class="filter-row" id="statusFilters">
          <span class="chip active" data-status="all">ทั้งหมด</span>
          <span class="chip" data-status="active">🟢 Active</span>
          <span class="chip" data-status="amended">🟡 Amended</span>
          <span class="chip" data-status="needs_review">🟠 เตือน</span>
          <span class="chip" data-status="inactive">🔴 ยกเลิก</span>
        </div>
        <select id="typeFilter" class="ctrl"><option value="all">ประเภทเอกสาร: ทั้งหมด</option></select>
        <select id="topicFilter" class="ctrl"><option value="all">หัวข้อ (Topic Hub): ทั้งหมด</option></select>
        <select id="yearFilter" class="ctrl"><option value="all">ปี พ.ศ.: ทั้งหมด</option></select>
      </div>
      <div class="doc-list" id="docList"></div>
    </aside>

    <aside class="inspector collapsed" id="rightInspector">
      <div class="panel-head">
        <span>📋 รายละเอียดเซลล์ประสาท</span>
        <button class="icon-btn" id="closeRightBtn" title="ซ่อนแถบขวา">ซ่อน ▶</button>
      </div>
      <div class="inspector-body" id="inspectorBody"></div>
    </aside>

    <div id="view-chains" class="alt-view"></div>
    <div id="view-changelog" class="alt-view"></div>
    <div id="view-catalog" class="alt-view"></div>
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

  // Collapsible Panel & Hide-All-Menus State
  const appRoot = document.getElementById("appRoot");
  const leftSidebar = document.getElementById("leftSidebar");
  const rightInspector = document.getElementById("rightInspector");
  const openLeftEdge = document.getElementById("openLeftEdge");
  const openRightEdge = document.getElementById("openRightEdge");
  const hudToggleLeft = document.getElementById("hudToggleLeft");
  const hudToggleRight = document.getElementById("hudToggleRight");
  const toggleZenBtn = document.getElementById("toggleZen");
  const restoreUiBtn = document.getElementById("restoreUiBtn");

  let leftOpen = false;
  let rightOpen = false;
  let uiHidden = false;

  function syncPanelClasses() {
    leftSidebar.classList.toggle("collapsed", !leftOpen || uiHidden);
    rightInspector.classList.toggle("collapsed", !rightOpen || uiHidden);
    openLeftEdge.classList.toggle("hidden", leftOpen || uiHidden);
    openRightEdge.classList.toggle("hidden", rightOpen || uiHidden);
    hudToggleLeft.classList.toggle("active", leftOpen);
    hudToggleRight.classList.toggle("active", rightOpen);
    hudToggleLeft.textContent = leftOpen ? "◀ ซ่อนค้นหา" : "🔍 ค้นหา";
    hudToggleRight.textContent = rightOpen ? "ซ่อนรายละเอียด ▶" : "📋 รายละเอียด";
    appRoot.classList.toggle("ui-hidden", uiHidden);
    toggleZenBtn.classList.toggle("active", uiHidden);
  }

  function setLeft(open) { leftOpen = open; if (open) uiHidden = false; syncPanelClasses(); }
  function setRight(open) { rightOpen = open; if (open) uiHidden = false; syncPanelClasses(); }
  function toggleUiHidden() {
    uiHidden = !uiHidden;
    if (uiHidden) { leftOpen = false; rightOpen = false; }
    syncPanelClasses();
  }

  document.getElementById("closeLeftBtn").onclick = () => setLeft(false);
  document.getElementById("closeRightBtn").onclick = () => setRight(false);
  openLeftEdge.onclick = () => setLeft(true);
  openRightEdge.onclick = () => setRight(true);
  hudToggleLeft.onclick = () => setLeft(!leftOpen);
  hudToggleRight.onclick = () => setRight(!rightOpen);
  toggleZenBtn.onclick = toggleUiHidden;
  restoreUiBtn.onclick = toggleUiHidden;

  window.addEventListener("keydown", e => {
    if (document.activeElement && (document.activeElement.tagName === "INPUT" || document.activeElement.tagName === "SELECT")) return;
    if (e.key === "h" || e.key === "H" || e.key === "f" || e.key === "F") toggleUiHidden();
    if (e.key === "x" || e.key === "X") setDeepXray(!deepXray);
    if (e.key === "l" || e.key === "L") setShowLabels(!showLabels);
    if (e.key === "Escape") {
      if (document.getElementById("readerModal").classList.contains("open")) {
        document.getElementById("readerModal").classList.remove("open");
      } else if (uiHidden) {
        toggleUiHidden();
      } else if (rightOpen || leftOpen) {
        leftOpen = false; rightOpen = false; syncPanelClasses();
      }
    }
  });
  syncPanelClasses();

  // Populate filter dropdowns
  const typeSel = document.getElementById("typeFilter");
  [...new Set(allDocs.map(d => d.doc_type).filter(Boolean))].sort().forEach(t => {
    const o = document.createElement("option"); o.value = t; o.textContent = `ประเภท: ${t}`; typeSel.appendChild(o);
  });
  const topicSel = document.getElementById("topicFilter");
  Object.keys((graphData.hubs || {}).topics || {}).forEach(t => {
    const o = document.createElement("option"); o.value = t; o.textContent = `หัวข้อ: ${t}`; topicSel.appendChild(o);
  });
  const yearSel = document.getElementById("yearFilter");
  Object.keys((graphData.hubs || {}).years || {}).forEach(y => {
    const o = document.createElement("option"); o.value = y; o.textContent = `ปี พ.ศ. ${y}`; yearSel.appendChild(o);
  });

  // View State
  let filterStatus = "all", filterType = "all", filterTopic = "all", filterYear = "all", searchQuery = "";
  let is3D = true, autoOrbit = true, showHubs = true, deepXray = false, showInactive = false, showPulses = true, showLabels = true, localOnly = false, selectedId = null;

  function isDocVisible(n) {
    if (!n || n._isHub) return false;
    if (!showInactive && (n.status === "cancelled" || n.status === "superseded")) return false;
    return true;
  }

  function isNodeVisible(n) {
    if (!n) return false;
    if (n._isMicro) {
      if (!deepXray) return false;
      if (!showInactive && n._activeDocCount === 0) return false;
      return true;
    }
    if (!showHubs && n._isHub) return false;
    if (!showInactive && !n._isHub && (n.status === "cancelled" || n.status === "superseded")) return false;
    return true;
  }

  function docColor(d) {
    if (d._hubKind === "section") return "#2dd4bf";
    if (d._hubKind === "clause") return "#f472b6";
    if (d._isHub) return "#3b82f6";
    if (d.doc_type === "บทวิเคราะห์และคู่มือ") return "#a855f7";
    if (d.status === "cancelled" || d.status === "superseded") return "#ef4444";
    if ((d.stale_warnings || []).length > 0) return "#f97316";
    if (d.doc_type === "กฎหมายที่เกี่ยวข้อง") return "#06b6d4";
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

  // Build 3D Spherical Neural Network Model (Topic Hubs + Docs + Deep X-Ray Section/Clause Micro-Cortex)
  let gNodes = [], gEdges = [], gNodeById = {}, pulses = [], microPulses = [], clauseBuckets = {};
  function buildGraphModel() {
    gNodes = []; gEdges = []; gNodeById = {}; pulses = []; microPulses = []; clauseBuckets = {};
    const hubNames = Object.keys((graphData.hubs || {}).topics || {});
    const goldenAngle = Math.PI * (3 - Math.sqrt(5));

    hubNames.forEach((topic, idx) => {
      const yNorm = 1 - (idx / Math.max(1, hubNames.length - 1)) * 2;
      const rSlice = Math.sqrt(Math.max(0, 1 - yNorm * yNorm));
      const theta = goldenAngle * idx;
      const R = 215;
      const hn = {
        id: `HUB::${topic}`,
        _isHub: true,
        _isMicro: false,
        _hubKind: "topic",
        title: topic,
        doc_type: "Topic Hub",
        x: Math.cos(theta) * rSlice * R,
        y: yNorm * R * 0.88,
        z: Math.sin(theta) * rSlice * R,
        vx: 0, vy: 0, vz: 0,
        radius: 13,
        degree: 0,
        _p: { sx: 0, sy: 0, z: 0, s: 1 },
      };
      gNodes.push(hn);
      gNodeById[hn.id] = hn;
    });

    allDocs.forEach((d, idx) => {
      const firstTopic = (d.topics || [])[0];
      const hub = firstTopic ? gNodeById[`HUB::${firstTopic}`] : null;
      const phi = goldenAngle * (idx + 7);
      const cosT = 1 - ((idx % 13) / 12) * 2;
      const sinT = Math.sqrt(Math.max(0, 1 - cosT * cosT));
      const spread = d.doc_type === "พ.ร.บ." ? 18 : (85 + (idx % 6) * 24);
      const bx = d.doc_type === "พ.ร.บ." ? 0 : (hub ? hub.x : 0);
      const by = d.doc_type === "พ.ร.บ." ? 0 : (hub ? hub.y : 0);
      const bz = d.doc_type === "พ.ร.บ." ? 0 : (hub ? hub.z : 0);
      const node = {
        ...d,
        _isHub: false,
        _isMicro: false,
        _hubKind: null,
        x: bx + Math.cos(phi) * sinT * spread,
        y: by + cosT * spread,
        z: bz + Math.sin(phi) * sinT * spread,
        vx: 0, vy: 0, vz: 0,
        radius: d.doc_type === "พ.ร.บ." ? 15 : (d.doc_type === "บทวิเคราะห์และคู่มือ" ? 13 : (d.doc_type === "กฎหมายที่เกี่ยวข้อง" ? 10.5 : (d.doc_type === "ระเบียบ" || d.doc_type === "กฎกระทรวง" ? 9.5 : 6.5))),
        degree: 0,
        _p: { sx: 0, sy: 0, z: 0, s: 1 },
      };
      gNodes.push(node);
      gNodeById[node.id] = node;
    });

    // Helper: position micro-node near centroid of its connected docs projected onto cortical shell
    function placeMicroOnShell(docIds, idx, total, shellR) {
      let cx = 0, cy = 0, cz = 0, cnt = 0;
      docIds.forEach(did => {
        const dn = gNodeById[did];
        if (dn) { cx += dn.x; cy += dn.y; cz += dn.z; cnt++; }
      });
      const phi = goldenAngle * (idx + 31);
      const yNorm = 1 - (idx / Math.max(1, total - 1)) * 2;
      const rSlice = Math.sqrt(Math.max(0, 1 - yNorm * yNorm));
      const jx = Math.cos(phi) * rSlice;
      const jy = yNorm;
      const jz = Math.sin(phi) * rSlice;
      if (cnt > 0) {
        cx /= cnt; cy /= cnt; cz /= cnt;
        const mag = Math.hypot(cx, cy, cz) || 1;
        // Blend document-lobe direction (70%) + golden-sphere spread (30%) for crisp constellations
        let vx = (cx / mag) * 0.72 + jx * 0.28;
        let vy = (cy / mag) * 0.72 + jy * 0.28;
        let vz = (cz / mag) * 0.72 + jz * 0.28;
        const vm = Math.hypot(vx, vy, vz) || 1;
        return { x: (vx / vm) * shellR, y: (vy / vm) * shellR, z: (vz / vm) * shellR };
      }
      return { x: jx * shellR, y: jy * shellR, z: jz * shellR };
    }

    // Deep X-Ray Layer 1: All Section Micro-Nodes (00_MOC/มาตรา/)
    const secEntries = Object.entries((graphData.hubs || {}).sections || {});
    secEntries.forEach(([secName, bucket], idx) => {
      const activeIds = (bucket.active || []).filter(id => gNodeById[id]);
      const inactiveIds = (bucket.inactive || []).filter(id => gNodeById[id]);
      const allIds = [...activeIds, ...inactiveIds];
      if (!allIds.length) return;
      const shellR = 278 + (idx % 5) * 14;
      const pos = placeMicroOnShell(allIds, idx, secEntries.length, shellR);
      const sn = {
        id: `SEC::${secName}`,
        _isHub: true,
        _isMicro: true,
        _hubKind: "section",
        _shellR: shellR,
        _docIds: allIds,
        _activeDocCount: activeIds.length,
        title: secName,
        doc_type: "มาตรา (Section)",
        x: pos.x, y: pos.y, z: pos.z,
        vx: 0, vy: 0, vz: 0,
        radius: Math.min(8.2, 3.0 + Math.sqrt(allIds.length) * 0.9),
        degree: 0,
        _p: { sx: 0, sy: 0, z: 0, s: 1 },
      };
      gNodes.push(sn);
      gNodeById[sn.id] = sn;
    });

    // Deep X-Ray Layer 2: Shared Regulation Clause Micro-Nodes (ข้อ >= 4 cited by >= 2 docs)
    const rawClauses = {};
    allDocs.forEach(d => {
      (d.cites_clauses || []).forEach(cl => {
        const m = String(cl).match(/ข้อ\s*(\d+)/);
        if (!m || parseInt(m[1], 10) < 4) return;
        if (!rawClauses[cl]) rawClauses[cl] = { active: [], inactive: [] };
        if (d.status === "cancelled" || d.status === "superseded") rawClauses[cl].inactive.push(d.id);
        else rawClauses[cl].active.push(d.id);
      });
    });
    const clauseEntries = Object.entries(rawClauses).filter(([, b]) => (b.active.length + b.inactive.length) >= 2);
    clauseEntries.forEach(([clName, bucket], idx) => {
      clauseBuckets[clName] = bucket;
      const allIds = [...bucket.active, ...bucket.inactive];
      const shellR = 316 + (idx % 4) * 12;
      const pos = placeMicroOnShell(allIds, idx, clauseEntries.length, shellR);
      const cn = {
        id: `CL::${clName}`,
        _isHub: true,
        _isMicro: true,
        _hubKind: "clause",
        _shellR: shellR,
        _docIds: allIds,
        _activeDocCount: bucket.active.length,
        title: clName,
        doc_type: "ข้อระเบียบ (Clause)",
        x: pos.x, y: pos.y, z: pos.z,
        vx: 0, vy: 0, vz: 0,
        radius: Math.min(7.5, 2.8 + Math.sqrt(allIds.length) * 0.85),
        degree: 0,
        _p: { sx: 0, sy: 0, z: 0, s: 1 },
      };
      gNodes.push(cn);
      gNodeById[cn.id] = cn;
    });

    const seenEdge = new Set();
    let microEdgeIdx = 0;
    function addEdge(src, tgt, kind) {
      if (!gNodeById[src] || !gNodeById[tgt] || src === tgt) return;
      const key = `${src}->${tgt}:${kind}`;
      if (seenEdge.has(key)) return;
      seenEdge.add(key);
      const curveSign = ((src.charCodeAt(0) + tgt.charCodeAt(tgt.length - 1)) % 2 === 0) ? 1 : -1;
      const isMicroEdge = (kind === "section" || kind === "clause");
      const edge = { source: src, target: tgt, kind, curveSign, _isMicro: isMicroEdge };
      gEdges.push(edge);
      gNodeById[src].degree++;
      gNodeById[tgt].degree++;
      if (!isMicroEdge && kind !== "topic") {
        pulses.push({
          edge,
          t: Math.random(),
          speed: kind === "supersedes" ? 0.0068 : (kind === "amends" ? 0.0054 : 0.0038),
        });
      } else if (isMicroEdge) {
        microEdgeIdx++;
        // Sample ambient micro-pulses (~140) for silky 60 FPS cortex sparkle
        if (microEdgeIdx % 11 === 0) {
          microPulses.push({
            edge,
            t: Math.random(),
            speed: kind === "section" ? 0.0046 : 0.0052,
          });
        }
      }
    }

    allDocs.forEach(d => {
      (d.amends || []).forEach(t => addEdge(d.id, t, "amends"));
      (d.supersedes || []).forEach(t => addEdge(d.id, t, "supersedes"));
      (d.related || []).forEach(t => { if (d.id < t) addEdge(d.id, t, "related"); });
      (d.topics || []).forEach(t => addEdge(d.id, `HUB::${t}`, "topic"));
    });

    secEntries.forEach(([secName, bucket]) => {
      const sid = `SEC::${secName}`;
      if (!gNodeById[sid]) return;
      [...(bucket.active || []), ...(bucket.inactive || [])].forEach(did => addEdge(did, sid, "section"));
    });

    clauseEntries.forEach(([clName, bucket]) => {
      const cid = `CL::${clName}`;
      if (!gNodeById[cid]) return;
      [...bucket.active, ...bucket.inactive].forEach(did => addEdge(did, cid, "clause"));
    });

    gNodes.forEach(n => {
      if (n._isMicro) return;
      if (n._isHub) n.radius = Math.min(19, 10 + Math.sqrt(n.degree) * 2.0);
      else if (n.degree > 4) n.radius = Math.min(16, n.radius + Math.sqrt(n.degree - 4) * 0.55);
    });
  }
  buildGraphModel();

  function getNeighborhood(centerId, maxHops = 2) {
    const visited = new Set([centerId]);
    let frontier = [centerId];
    for (let h = 0; h < maxHops; h++) {
      const next = [];
      gEdges.forEach(e => {
        const a = gNodeById[e.source], b = gNodeById[e.target];
        if (!isNodeVisible(a) || !isNodeVisible(b)) return;
        if (frontier.includes(e.source) && !visited.has(e.target)) { visited.add(e.target); next.push(e.target); }
        if (frontier.includes(e.target) && !visited.has(e.source)) { visited.add(e.source); next.push(e.source); }
      });
      frontier = next;
    }
    return visited;
  }

  // Canvas & 3D Camera
  const canvas = document.getElementById("brainCanvas");
  const ctx = canvas.getContext("2d");
  const FOV = 780;

  let cam = { x: 0, y: 0, zoom: 0.96, rotY: 0.35, rotX: 0.18 };
  let targetCam = { x: 0, y: 0, zoom: 0.96, rotY: 0.35, rotX: 0.18 };
  let velRotY = 0, velRotX = 0;
  let draggingNode = null, orbiting = false, panning = false;
  let lastMouse = { x: 0, y: 0 }, hoveredId = null;
  let simEnergy = 1.0, clock = 0;

  function resizeCanvas() {
    const rect = canvas.parentElement.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.max(1, Math.floor(rect.width * dpr));
    canvas.height = Math.max(1, Math.floor(rect.height * dpr));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  window.addEventListener("resize", resizeCanvas);
  resizeCanvas();

  function projectNode(n, w, h) {
    if (!is3D) {
      return {
        sx: w / 2 + (n.x - cam.x) * cam.zoom,
        sy: h / 2 + (n.y - cam.y) * cam.zoom,
        z: 0,
        s: cam.zoom,
      };
    }
    const cy = Math.cos(cam.rotY), sy = Math.sin(cam.rotY);
    const cx = Math.cos(cam.rotX), sx = Math.sin(cam.rotX);
    const x1 = n.x * cy - n.z * sy;
    const z1 = n.x * sy + n.z * cy;
    const y2 = n.y * cx - z1 * sx;
    const z2 = n.y * sx + z1 * cx;
    const persp = FOV / Math.max(140, FOV + z2);
    const s = persp * cam.zoom;
    return {
      sx: w / 2 + (x1 - cam.x) * s,
      sy: h / 2 + (y2 - cam.y) * s,
      z: z2,
      s,
    };
  }

  function stepPhysics() {
    if (simEnergy < 0.008 && !draggingNode) return;
    const activeNodes = gNodes.filter(isNodeVisible);
    const coreNodes = activeNodes.filter(n => !n._isMicro);
    const microNodes = activeNodes.filter(n => n._isMicro);

    for (let i = 0; i < coreNodes.length; i++) {
      const a = coreNodes[i];
      for (let j = i + 1; j < coreNodes.length; j++) {
        const b = coreNodes[j];
        const dx = b.x - a.x, dy = b.y - a.y, dz = is3D ? (b.z - a.z) : 0;
        const dist2 = dx * dx + dy * dy + dz * dz + 0.1;
        if (dist2 > 260000) continue;
        const dist = Math.sqrt(dist2);
        const force = (a._isHub || b._isHub ? 3600 : 1550) / dist2;
        const fx = (dx / dist) * force, fy = (dy / dist) * force, fz = (dz / dist) * force;
        a.vx -= fx; a.vy -= fy; a.vz -= fz;
        b.vx += fx; b.vy += fy; b.vz += fz;
      }
      a.vx -= a.x * 0.0018;
      a.vy -= a.y * 0.0018;
      if (is3D) a.vz -= a.z * 0.0018;
      else a.vz = 0;
    }
    gEdges.forEach(e => {
      if (e._isMicro) return;
      const a = gNodeById[e.source], b = gNodeById[e.target];
      if (!isNodeVisible(a) || !isNodeVisible(b)) return;
      const dx = b.x - a.x, dy = b.y - a.y, dz = is3D ? (b.z - a.z) : 0;
      const dist = Math.sqrt(dx * dx + dy * dy + dz * dz) || 1;
      const targetLen = e.kind === "topic" ? 135 : (e.kind === "related" ? 115 : 85);
      const k = e.kind === "topic" ? 0.012 : 0.028;
      const f = (dist - targetLen) * k;
      const fx = (dx / dist) * f, fy = (dy / dist) * f, fz = (dz / dist) * f;
      a.vx += fx; a.vy += fy; a.vz += fz;
      b.vx -= fx; b.vy -= fy; b.vz -= fz;
    });
    coreNodes.forEach(n => {
      if (n === draggingNode) { n.vx = 0; n.vy = 0; n.vz = 0; return; }
      n.vx *= 0.84; n.vy *= 0.84; n.vz *= 0.84;
      n.x += Math.max(-18, Math.min(18, n.vx)) * simEnergy;
      n.y += Math.max(-18, Math.min(18, n.vy)) * simEnergy;
      if (is3D) n.z += Math.max(-18, Math.min(18, n.vz)) * simEnergy;
      else n.z *= 0.85;
    });
    // Lightweight O(E_micro) cortical shell anchoring for Deep X-Ray micro-nodes
    if (microNodes.length) {
      microNodes.forEach(m => {
        if (m === draggingNode) return;
        let cx = 0, cy = 0, cz = 0, cnt = 0;
        (m._docIds || []).forEach(did => {
          const dn = gNodeById[did];
          if (dn && isNodeVisible(dn)) { cx += dn.x; cy += dn.y; cz += dn.z; cnt++; }
        });
        if (!cnt) return;
        cx /= cnt; cy /= cnt; cz /= cnt;
        const mag = Math.hypot(cx, cy, is3D ? cz : 0) || 1;
        const R = m._shellR || 290;
        const tx = (cx / mag) * R;
        const ty = (cy / mag) * R;
        const tz = is3D ? (cz / mag) * R : 0;
        const pull = 0.045 * simEnergy;
        m.x += (tx - m.x) * pull;
        m.y += (ty - m.y) * pull;
        m.z = is3D ? (m.z + (tz - m.z) * pull) : (m.z * 0.85);
      });
    }
    simEnergy *= 0.992;
  }

  function screenQuadCP(pa, pb, sign) {
    const mx = (pa.sx + pb.sx) / 2, my = (pa.sy + pb.sy) / 2;
    const dx = pb.sx - pa.sx, dy = pb.sy - pa.sy;
    const dist = Math.sqrt(dx * dx + dy * dy) || 1;
    const bend = Math.min(30, dist * 0.13) * sign;
    return { cx: mx - (dy / dist) * bend, cy: my + (dx / dist) * bend };
  }

  function quadAt(pa, cp, pb, t) {
    const u = 1 - t;
    return {
      x: u * u * pa.sx + 2 * u * t * cp.cx + t * t * pb.sx,
      y: u * u * pa.sy + 2 * u * t * cp.cy + t * t * pb.sy,
    };
  }

  function draw() {
    clock += 0.025;
    stepPhysics();

    // Gentle auto-orbit & inertia in 3D mode
    if (is3D && !orbiting && !draggingNode) {
      if (autoOrbit) targetCam.rotY += 0.0028;
      if (Math.abs(velRotY) > 0.0001 || Math.abs(velRotX) > 0.0001) {
        targetCam.rotY += velRotY;
        targetCam.rotX = Math.max(-1.42, Math.min(1.42, targetCam.rotX + velRotX));
        velRotY *= 0.93;
        velRotX *= 0.93;
      }
    }

    cam.x += (targetCam.x - cam.x) * 0.14;
    cam.y += (targetCam.y - cam.y) * 0.14;
    cam.zoom += (targetCam.zoom - cam.zoom) * 0.14;
    cam.rotY += (targetCam.rotY - cam.rotY) * 0.14;
    cam.rotX += (targetCam.rotX - cam.rotX) * 0.14;

    const rect = canvas.getBoundingClientRect();
    const w = rect.width, h = rect.height;
    const isLight = document.body.classList.contains("light");

    // Cosmic neural gradient backdrop (bioluminescent teal X-Ray glow when Deep X-Ray is ON)
    const bgGrad = ctx.createRadialGradient(w / 2, h / 2, 30, w / 2, h / 2, Math.max(w, h) * 0.78);
    if (isLight) {
      bgGrad.addColorStop(0, deepXray ? "#f0fdfa" : "#ffffff");
      bgGrad.addColorStop(1, "#e2e8f0");
    } else if (deepXray) {
      bgGrad.addColorStop(0, "#082f49");
      bgGrad.addColorStop(0.42, "#06182c");
      bgGrad.addColorStop(0.75, "#030b18");
      bgGrad.addColorStop(1, "#01040a");
    } else {
      bgGrad.addColorStop(0, "#0d1b36");
      bgGrad.addColorStop(0.55, "#060d1c");
      bgGrad.addColorStop(1, "#02050d");
    }
    ctx.fillStyle = bgGrad;
    ctx.fillRect(0, 0, w, h);

    // Subtle 3D hologram scanner rings
    if (is3D) {
      ctx.save();
      const cx0 = w / 2 - cam.x * cam.zoom;
      const cy0 = h / 2 - cam.y * cam.zoom;
      const tilt = Math.abs(Math.sin(cam.rotX)) * 0.85 + 0.15;
      ctx.beginPath();
      const ringR = (deepXray ? 320 : 260) * cam.zoom;
      ctx.ellipse(cx0, cy0, ringR, ringR * tilt, 0, 0, Math.PI * 2);
      ctx.strokeStyle = deepXray
        ? (isLight ? "rgba(13,148,136,0.16)" : "rgba(45,212,191,0.16)")
        : (isLight ? "rgba(37,99,235,0.08)" : "rgba(56,189,248,0.08)");
      ctx.lineWidth = 1;
      ctx.setLineDash([5, 7]);
      ctx.stroke();
      if (deepXray) {
        // Secondary meridian X-Ray scanner ring
        ctx.beginPath();
        const merTilt = Math.abs(Math.cos(cam.rotY)) * 0.75 + 0.18;
        ctx.ellipse(cx0, cy0, ringR * merTilt, ringR * 0.94, 0, 0, Math.PI * 2);
        ctx.strokeStyle = isLight ? "rgba(219,39,119,0.10)" : "rgba(244,114,182,0.10)";
        ctx.setLineDash([3, 9]);
        ctx.stroke();
      }
      ctx.restore();
    }

    // Project every node to 2D screen space with 3D perspective depth
    const visibleNodes = [];
    gNodes.forEach(n => {
      n._p = projectNode(n, w, h);
      if (isNodeVisible(n)) visibleNodes.push(n);
    });

    const matchedIds = new Set(allDocs.filter(matchesFilter).map(d => d.id));
    const localSet = (localOnly && selectedId) ? getNeighborhood(selectedId, 2) : null;
    const focusNeighbors = new Set();

    // Partition visible edges into: (1) core/doc edges, (2) background micro-edges (batched 60 FPS), (3) highlighted micro-edges
    const coreEdges = [];
    const bgSecEdges = [];
    const bgClauseEdges = [];
    const hiMicroEdges = [];

    gEdges.forEach(e => {
      const a = gNodeById[e.source], b = gNodeById[e.target];
      if (!isNodeVisible(a) || !isNodeVisible(b)) return;
      const touchesSel = selectedId && (a.id === selectedId || b.id === selectedId);
      const touchesHov = hoveredId && (a.id === hoveredId || b.id === hoveredId);
      if (touchesSel || touchesHov) {
        focusNeighbors.add(a.id);
        focusNeighbors.add(b.id);
      }
      if (!e._isMicro) {
        coreEdges.push(e);
      } else {
        const inLocal = localSet && localSet.has(a.id) && localSet.has(b.id);
        if (touchesSel || touchesHov || inLocal) hiMicroEdges.push(e);
        else if (!localSet) {
          if (e.kind === "section") bgSecEdges.push(e);
          else bgClauseEdges.push(e);
        }
      }
    });

    // Pass 1 (60 FPS Batched): Faint glowing Deep X-Ray micro-synapse web (2 draw calls for ~2,000 fibers!)
    if (deepXray) {
      ctx.save();
      ctx.setLineDash([]);
      if (bgSecEdges.length) {
        ctx.beginPath();
        for (let i = 0; i < bgSecEdges.length; i++) {
          const e = bgSecEdges[i];
          const pa = gNodeById[e.source]._p, pb = gNodeById[e.target]._p;
          ctx.moveTo(pa.sx, pa.sy);
          ctx.lineTo(pb.sx, pb.sy);
        }
        ctx.strokeStyle = isLight ? "rgba(13,148,136,0.10)" : "rgba(45,212,191,0.095)";
        ctx.lineWidth = Math.max(0.45, 0.65 * cam.zoom);
        ctx.stroke();
      }
      if (bgClauseEdges.length) {
        ctx.beginPath();
        for (let i = 0; i < bgClauseEdges.length; i++) {
          const e = bgClauseEdges[i];
          const pa = gNodeById[e.source]._p, pb = gNodeById[e.target]._p;
          ctx.moveTo(pa.sx, pa.sy);
          ctx.lineTo(pb.sx, pb.sy);
        }
        ctx.strokeStyle = isLight ? "rgba(219,39,119,0.09)" : "rgba(244,114,182,0.09)";
        ctx.lineWidth = Math.max(0.45, 0.6 * cam.zoom);
        ctx.stroke();
      }
      ctx.restore();
    }

    // Pass 2: Sort & draw core + highlighted micro curved synapses with depth fog
    const drawEdges = hiMicroEdges.length ? coreEdges.concat(hiMicroEdges) : coreEdges;
    if (is3D) {
      drawEdges.sort((e1, e2) => {
        const z1 = (gNodeById[e1.source]._p.z + gNodeById[e1.target]._p.z) * 0.5;
        const z2 = (gNodeById[e2.source]._p.z + gNodeById[e2.target]._p.z) * 0.5;
        return z2 - z1;
      });
    }

    drawEdges.forEach(e => {
      const a = gNodeById[e.source], b = gNodeById[e.target];
      const pa = a._p, pb = b._p;
      const inLocal = !localSet || (localSet.has(a.id) && localSet.has(b.id));
      const touchesSel = selectedId && (a.id === selectedId || b.id === selectedId);
      const touchesHov = hoveredId && (a.id === hoveredId || b.id === hoveredId);
      const avgZ = (pa.z + pb.z) * 0.5;
      const depthFade = is3D ? Math.max(0.28, Math.min(1.0, 1 - (avgZ + 120) / 760)) : 1.0;

      let alpha = (inLocal ? (e.kind === "topic" ? (deepXray ? 0.11 : 0.16) : (e._isMicro ? 0.52 : 0.56)) : 0.025) * depthFade;
      if (touchesSel || touchesHov) alpha = Math.max(alpha, 0.90);

      const cp = screenQuadCP(pa, pb, e.curveSign);
      ctx.beginPath();
      ctx.moveTo(pa.sx, pa.sy);
      ctx.quadraticCurveTo(cp.cx, cp.cy, pb.sx, pb.sy);

      const lwScale = Math.max(0.6, (pa.s + pb.s) * 0.5);
      if (e.kind === "supersedes") {
        ctx.strokeStyle = `rgba(239,68,68,${alpha})`;
        ctx.lineWidth = ((touchesSel || touchesHov) ? 2.5 : 1.6) * lwScale;
        ctx.setLineDash([]);
      } else if (e.kind === "amends") {
        ctx.strokeStyle = `rgba(234,179,8,${alpha})`;
        ctx.lineWidth = ((touchesSel || touchesHov) ? 2.3 : 1.5) * lwScale;
        ctx.setLineDash([]);
      } else if (e.kind === "related") {
        ctx.strokeStyle = `rgba(56,189,248,${alpha})`;
        ctx.lineWidth = ((touchesSel || touchesHov) ? 1.8 : 1.05) * lwScale;
        ctx.setLineDash([4, 4]);
      } else if (e.kind === "section") {
        ctx.strokeStyle = isLight ? `rgba(13,148,136,${alpha})` : `rgba(45,212,191,${alpha})`;
        ctx.lineWidth = ((touchesSel || touchesHov) ? 1.85 : 1.1) * lwScale;
        ctx.setLineDash([]);
      } else if (e.kind === "clause") {
        ctx.strokeStyle = isLight ? `rgba(219,39,119,${alpha})` : `rgba(244,114,182,${alpha})`;
        ctx.lineWidth = ((touchesSel || touchesHov) ? 1.75 : 1.0) * lwScale;
        ctx.setLineDash([3, 3]);
      } else {
        ctx.strokeStyle = isLight ? `rgba(71,85,105,${alpha})` : `rgba(96,165,250,${alpha})`;
        ctx.lineWidth = ((touchesSel || touchesHov) ? 1.4 : 0.8) * lwScale;
        ctx.setLineDash([]);
      }
      ctx.stroke();

      if ((e.kind === "amends" || e.kind === "supersedes") && alpha > 0.12) {
        const ang = Math.atan2(pb.sy - cp.cy, pb.sx - cp.cx);
        const rTgt = b.radius * pb.s + 4;
        const ax = pb.sx - Math.cos(ang) * rTgt;
        const ay = pb.sy - Math.sin(ang) * rTgt;
        const sz = 7.2 * Math.max(0.65, pb.s);
        ctx.beginPath();
        ctx.moveTo(ax, ay);
        ctx.lineTo(ax - sz * Math.cos(ang - 0.38), ay - sz * Math.sin(ang - 0.38));
        ctx.lineTo(ax - sz * Math.cos(ang + 0.38), ay - sz * Math.sin(ang + 0.38));
        ctx.closePath();
        ctx.fillStyle = e.kind === "supersedes" ? `rgba(239,68,68,${alpha})` : `rgba(234,179,8,${alpha})`;
        ctx.fill();
      }
    });
    ctx.setLineDash([]);

    // Draw live glowing neural impulse pulses in 3D perspective
    if (showPulses) {
      const renderPulse = (e, tVal, col, isMicroP) => {
        const a = gNodeById[e.source], b = gNodeById[e.target];
        if (!isNodeVisible(a) || !isNodeVisible(b)) return;
        if (localSet && !(localSet.has(a.id) && localSet.has(b.id))) return;
        const pa = a._p, pb = b._p;
        const cp = screenQuadCP(pa, pb, e.curveSign);
        const pt = isMicroP && !(selectedId && (a.id === selectedId || b.id === selectedId))
          ? { x: pa.sx + (pb.sx - pa.sx) * tVal, y: pa.sy + (pb.sy - pa.sy) * tVal }
          : quadAt(pa, cp, pb, tVal);
        const sLerp = pa.s * (1 - tVal) + pb.s * tVal;
        ctx.beginPath();
        ctx.arc(pt.x, pt.y, Math.max(1.3, (isMicroP ? 1.9 : 2.5) * sLerp), 0, Math.PI * 2);
        ctx.fillStyle = col;
        if (!isMicroP) {
          ctx.shadowColor = col;
          ctx.shadowBlur = 10 * sLerp;
        }
        ctx.fill();
      };
      ctx.save();
      pulses.forEach(p => {
        p.t = (p.t + p.speed) % 1;
        const e = p.edge;
        const col = e.kind === "supersedes" ? "#f87171" : (e.kind === "amends" ? "#facc15" : "#38bdf8");
        renderPulse(e, p.t, col, false);
      });
      ctx.shadowBlur = 0;
      if (deepXray) {
        microPulses.forEach(p => {
          p.t = (p.t + p.speed) % 1;
          const col = p.edge.kind === "section" ? "#5eead4" : "#f9a8d4";
          renderPulse(p.edge, p.t, col, true);
        });
        // Extra bright pulses firing directly along highlighted Deep X-Ray pathways
        for (let i = 0; i < Math.min(36, hiMicroEdges.length); i++) {
          const e = hiMicroEdges[i];
          const tVal = (clock * 0.22 + i * 0.13) % 1;
          const col = e.kind === "section" ? "#5eead4" : "#f9a8d4";
          renderPulse(e, tVal, col, false);
        }
      }
      ctx.restore();
    }

    // Painter's algorithm: sort nodes farthest -> nearest
    if (is3D) visibleNodes.sort((a, b) => b._p.z - a._p.z);

    visibleNodes.forEach(n => {
      const p = n._p;
      const isMatch = n._isHub || matchedIds.has(n.id);
      const inLocal = !localSet || localSet.has(n.id);
      const isSel = n.id === selectedId;
      const isHov = n.id === hoveredId;
      const isFocusNeighbor = focusNeighbors.has(n.id);
      const depthAlpha = is3D ? Math.max(0.32, Math.min(1.0, 1 - (p.z + 100) / 700)) : 1.0;
      const col = docColor(n);

      // Fast bioluminescent pinpoint star path for unfocused Deep X-Ray micro-nodes (keeps 60 FPS!)
      if (n._isMicro && !isSel && !isHov && !isFocusNeighbor && !(localSet && inLocal)) {
        const mr = Math.max(1.8, n.radius * p.s * 0.9);
        ctx.save();
        ctx.globalAlpha = (inLocal ? depthAlpha * 0.72 : 0.08);
        ctx.beginPath();
        ctx.arc(p.sx, p.sy, mr * 1.9, 0, Math.PI * 2);
        ctx.fillStyle = col + "33";
        ctx.fill();
        ctx.beginPath();
        ctx.arc(p.sx, p.sy, mr, 0, Math.PI * 2);
        ctx.fillStyle = col;
        ctx.fill();
        // Show micro-node label only when labels enabled & zoomed close in front hemisphere
        if (showLabels && p.s > 1.45 && (!is3D || p.z < -20)) {
          const fSize = Math.max(9.5, Math.min(11.5, 9.5 * p.s));
          ctx.font = `600 ${fSize.toFixed(1)}px Sarabun, sans-serif`;
          ctx.fillStyle = isLight ? "#0f172a" : "#cbd5e1";
          ctx.textAlign = "center";
          ctx.fillText(n.title, p.sx, p.sy + mr + fSize + 2);
        }
        ctx.restore();
        return;
      }

      const alpha = (isMatch && inLocal) ? (isSel || isHov || isFocusNeighbor ? 1.0 : depthAlpha) : 0.10;
      const r = Math.max(2.5, (n.radius + (isSel ? 3 : isHov ? 1.8 : (n._isMicro && isFocusNeighbor ? 1.4 : 0))) * p.s);

      ctx.save();
      ctx.globalAlpha = alpha;

      // Soft outer neural aura
      const auraR = r * (isSel ? 2.8 : (n._isHub ? 2.2 : 1.85));
      const aura = ctx.createRadialGradient(p.sx, p.sy, r * 0.25, p.sx, p.sy, auraR);
      aura.addColorStop(0, col + (isLight ? "55" : "88"));
      aura.addColorStop(1, col + "00");
      ctx.beginPath();
      ctx.arc(p.sx, p.sy, auraR, 0, Math.PI * 2);
      ctx.fillStyle = aura;
      ctx.fill();

      // Animated pulse ring for cascade needs_review
      if (!n._isHub && (n.stale_warnings || []).length > 0) {
        const pulseR = r + (4 + Math.sin(clock * 2.2) * 3) * p.s;
        ctx.beginPath();
        ctx.arc(p.sx, p.sy, pulseR, 0, Math.PI * 2);
        ctx.strokeStyle = "rgba(249,115,22,0.88)";
        ctx.lineWidth = Math.max(1.2, 1.8 * p.s);
        ctx.stroke();
      }

      // Glowing core neuron sphere
      ctx.beginPath();
      ctx.arc(p.sx, p.sy, r, 0, Math.PI * 2);
      ctx.fillStyle = col;
      ctx.shadowColor = col;
      ctx.shadowBlur = (isSel ? 22 : (n._isHub ? 14 : 8)) * p.s;
      ctx.fill();

      // 3D specular highlight on sphere
      ctx.shadowBlur = 0;
      ctx.beginPath();
      ctx.arc(p.sx - r * 0.28, p.sy - r * 0.28, r * 0.34, 0, Math.PI * 2);
      ctx.fillStyle = "rgba(255,255,255,0.45)";
      ctx.fill();

      if (isSel || isHov) {
        ctx.beginPath();
        ctx.arc(p.sx, p.sy, r + 3.2, 0, Math.PI * 2);
        ctx.strokeStyle = isLight ? "#0f172a" : "#ffffff";
        ctx.lineWidth = isSel ? 2.2 : 1.3;
        ctx.stroke();
      }

      // Labels: show for front-hemisphere topic hubs, selected, hovered, focused micro-neighbors, zoomed-in, or local neighborhood
      const showLabel =
        showLabels && (
          isSel || isHov ||
          (n._isMicro && isFocusNeighbor) ||
          (localSet && inLocal) ||
          (n._isHub && !n._isMicro && (!is3D || p.z < 120)) ||
          (!n._isMicro && p.s > 1.25 && (!is3D || p.z < 40))
        );

      if (showLabel) {
        const label = n._isHub ? n.title : (n.title.length > 34 ? n.title.slice(0, 32) + "…" : n.title);
        const fSize = Math.max(10, Math.min(13.5, (n._isMicro ? 10.5 : (n._isHub ? 11.5 : 10.5)) * Math.max(0.85, p.s)));
        ctx.font = `${n._isHub ? 700 : 600} ${fSize.toFixed(1)}px Sarabun, sans-serif`;
        const tw = ctx.measureText(label).width;
        const lx = p.sx - tw / 2 - 5;
        const ly = p.sy + r + 4;
        if (isSel || isHov) {
          ctx.fillStyle = isLight ? "rgba(255,255,255,0.92)" : "rgba(5,10,20,0.88)";
          ctx.beginPath();
          ctx.roundRect ? ctx.roundRect(lx, ly, tw + 10, fSize + 6, 5) : ctx.rect(lx, ly, tw + 10, fSize + 6);
          ctx.fill();
        }
        ctx.fillStyle = isLight ? "#0f172a" : "#e2e8f0";
        ctx.textAlign = "center";
        ctx.fillText(label, p.sx, ly + fSize + 1);
      }
      ctx.restore();
    });

    requestAnimationFrame(draw);
  }
  requestAnimationFrame(draw);

  // Hit testing in projected screen space (front-most node first!)
  function hitTest(sx, sy) {
    const candidates = gNodes
      .filter(isNodeVisible)
      .sort((a, b) => a._p.z - b._p.z); // nearest first
    for (const n of candidates) {
      const p = n._p;
      const r = Math.max(7, n.radius * p.s + 6);
      const dx = sx - p.sx, dy = sy - p.sy;
      if (dx * dx + dy * dy <= r * r) return n;
    }
    return null;
  }

  let dragMoved = false;
  canvas.addEventListener("contextmenu", e => e.preventDefault());
  canvas.addEventListener("mousedown", e => {
    const rect = canvas.getBoundingClientRect();
    const hit = hitTest(e.clientX - rect.left, e.clientY - rect.top);
    lastMouse = { x: e.clientX, y: e.clientY };
    dragMoved = false;
    if (hit && e.button === 0 && !e.shiftKey) {
      draggingNode = hit;
    } else if (is3D && e.button === 0 && !e.shiftKey) {
      orbiting = true;
      velRotY = 0; velRotX = 0;
    } else {
      panning = true;
    }
  });
  window.addEventListener("mousemove", e => {
    const rect = canvas.getBoundingClientRect();
    const dx = e.clientX - lastMouse.x, dy = e.clientY - lastMouse.y;
    if (draggingNode) {
      if (Math.hypot(dx, dy) > 3) dragMoved = true;
      const s = Math.max(0.25, draggingNode._p.s);
      if (!is3D) {
        draggingNode.x += dx / s;
        draggingNode.y += dy / s;
      } else {
        // Inverse-rotate screen drag back into 3D world space
        const wx = dx / s, wy = dy / s;
        const cy = Math.cos(-cam.rotY), sy = Math.sin(-cam.rotY);
        const cx = Math.cos(-cam.rotX), sx = Math.sin(-cam.rotX);
        const y1 = wy * cx;
        const z1 = wy * sx;
        draggingNode.x += wx * cy - z1 * sy;
        draggingNode.y += y1;
        draggingNode.z += wx * sy + z1 * cy;
      }
      lastMouse = { x: e.clientX, y: e.clientY };
      simEnergy = Math.max(simEnergy, 0.18);
    } else if (orbiting) {
      const dRotY = dx * 0.0072;
      const dRotX = -dy * 0.0068;
      targetCam.rotY += dRotY;
      targetCam.rotX = Math.max(-1.42, Math.min(1.42, targetCam.rotX + dRotX));
      velRotY = dRotY * 0.65;
      velRotX = dRotX * 0.65;
      lastMouse = { x: e.clientX, y: e.clientY };
    } else if (panning) {
      cam.x -= dx / cam.zoom;
      cam.y -= dy / cam.zoom;
      targetCam.x = cam.x; targetCam.y = cam.y;
      lastMouse = { x: e.clientX, y: e.clientY };
    } else if (e.target === canvas) {
      const hit = hitTest(e.clientX - rect.left, e.clientY - rect.top);
      hoveredId = hit ? hit.id : null;
      canvas.style.cursor = hit ? "pointer" : "grab";
    }
  });
  window.addEventListener("mouseup", () => {
    if (draggingNode && !dragMoved) {
      selectNode(draggingNode.id, false, true);
    }
    draggingNode = null; orbiting = false; panning = false;
  });
  canvas.addEventListener("wheel", e => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.14 : 0.88;
    targetCam.zoom = Math.max(0.28, Math.min(3.5, targetCam.zoom * factor));
  }, { passive: false });
  canvas.addEventListener("dblclick", e => {
    const rect = canvas.getBoundingClientRect();
    if (!hitTest(e.clientX - rect.left, e.clientY - rect.top)) {
      toggleUiHidden();
    }
  });

  // Touch support for spinning 3D Brain on mobile / tablet!
  let lastTouchDist = null, touchStartPos = null;
  canvas.addEventListener("touchstart", e => {
    if (e.touches.length === 1) {
      const t = e.touches[0];
      lastMouse = { x: t.clientX, y: t.clientY };
      touchStartPos = { x: t.clientX, y: t.clientY };
      orbiting = is3D;
      panning = !is3D;
      velRotY = 0; velRotX = 0;
    } else if (e.touches.length === 2) {
      orbiting = false; panning = false;
      lastTouchDist = Math.hypot(
        e.touches[0].clientX - e.touches[1].clientX,
        e.touches[0].clientY - e.touches[1].clientY
      );
    }
  }, { passive: true });
  canvas.addEventListener("touchmove", e => {
    if (e.touches.length === 1) {
      const t = e.touches[0];
      const dx = t.clientX - lastMouse.x, dy = t.clientY - lastMouse.y;
      if (is3D) {
        targetCam.rotY += dx * 0.0085;
        targetCam.rotX = Math.max(-1.42, Math.min(1.42, targetCam.rotX - dy * 0.0075));
      } else {
        targetCam.x -= dx / cam.zoom; targetCam.y -= dy / cam.zoom;
      }
      lastMouse = { x: t.clientX, y: t.clientY };
    } else if (e.touches.length === 2 && lastTouchDist) {
      const d = Math.hypot(
        e.touches[0].clientX - e.touches[1].clientX,
        e.touches[0].clientY - e.touches[1].clientY
      );
      targetCam.zoom = Math.max(0.28, Math.min(3.5, targetCam.zoom * (d / lastTouchDist)));
      lastTouchDist = d;
    }
  }, { passive: true });
  canvas.addEventListener("touchend", e => {
    if (touchStartPos && e.changedTouches.length === 1) {
      const t = e.changedTouches[0];
      if (Math.hypot(t.clientX - touchStartPos.x, t.clientY - touchStartPos.y) < 8) {
        const rect = canvas.getBoundingClientRect();
        const hit = hitTest(t.clientX - rect.left, t.clientY - rect.top);
        if (hit) selectNode(hit.id, true, true);
      }
    }
    orbiting = false; panning = false; lastTouchDist = null; touchStartPos = null;
  });

  // HUD Controls
  const toggle3DBtn = document.getElementById("toggle3D");
  const toggleOrbitBtn = document.getElementById("toggleOrbit");
  const toggleDeepXrayBtn = document.getElementById("toggleDeepXray");
  const modeHint = document.getElementById("modeHint");

  function refreshModeHint() {
    if (deepXray) {
      const visN = gNodes.filter(isNodeVisible).length;
      const visE = gEdges.filter(e => isNodeVisible(gNodeById[e.source]) && isNodeVisible(gNodeById[e.target])).length;
      modeHint.textContent = `🧬 Deep X-Ray ON · ${visN} นิวรอน · ${visE.toLocaleString()} ไซแนปส์สด · คลิกมาตรา/ข้อเพื่อไล่สายประสาท`;
    } else {
      modeHint.textContent = is3D
        ? "🖱️ ลากเมาส์หมุน 3D 360° · กด X เปิด Deep X-Ray · กด H ซ่อนเมนู"
        : "🖱️ ลากเมาส์เพื่อเลื่อนแผนที่ 2D · กด X เปิด Deep X-Ray · สกรอลล์เพื่อซูม";
    }
  }

  function setDeepXray(on) {
    deepXray = !!on;
    appRoot.classList.toggle("deep-xray", deepXray);
    toggleDeepXrayBtn.classList.toggle("xray-active", deepXray);
    toggleDeepXrayBtn.textContent = deepXray ? "🧬 Deep X-Ray: ON" : "🧬 Deep X-Ray";
    if (deepXray && targetCam.zoom > 0.88) targetCam.zoom = 0.82;
    else if (!deepXray && targetCam.zoom < 0.90) targetCam.zoom = 0.96;
    if (!deepXray && selectedId && gNodeById[selectedId] && gNodeById[selectedId]._isMicro) {
      selectedId = null;
    }
    simEnergy = Math.max(simEnergy, 0.55);
    refreshModeHint();
  }
  toggleDeepXrayBtn.onclick = () => setDeepXray(!deepXray);

  toggle3DBtn.onclick = () => {
    is3D = !is3D;
    toggle3DBtn.classList.toggle("active", is3D);
    toggle3DBtn.textContent = is3D ? "🧊 โหมด 3D" : "🗺️ โหมด 2D";
    toggleOrbitBtn.style.display = is3D ? "" : "none";
    refreshModeHint();
    targetCam.x = 0; targetCam.y = 0;
    simEnergy = 0.6;
  };
  toggleOrbitBtn.onclick = () => {
    autoOrbit = !autoOrbit;
    toggleOrbitBtn.classList.toggle("active", autoOrbit);
  };
  document.getElementById("zoomIn").onclick = () => { targetCam.zoom = Math.min(3.5, targetCam.zoom * 1.25); };
  document.getElementById("zoomOut").onclick = () => { targetCam.zoom = Math.max(0.28, targetCam.zoom * 0.8); };
  document.getElementById("resetCam").onclick = () => {
    targetCam = { x: 0, y: 0, zoom: deepXray ? 0.82 : 0.96, rotY: 0.35, rotX: 0.18 };
    simEnergy = 0.35;
  };

  function escapeHtml(s) {
    return String(s || "").replace(/[&<>"']/g, m => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[m]));
  }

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
      el.addEventListener("click", () => selectNode(el.dataset.id, true, true));
    });
  }

  function shortestAngleTarget(current, desired) {
    const diff = ((desired - current + Math.PI * 3) % (Math.PI * 2)) - Math.PI;
    return current + diff;
  }

  function focusCameraOn(id) {
    const n = gNodeById[id];
    if (!n) return;
    if (!is3D) {
      targetCam.x = n.x; targetCam.y = n.y;
      if (targetCam.zoom < 1.15) targetCam.zoom = 1.3;
    } else {
      // Smoothly rotate 3D Brain sphere so the selected neuron swings to front center!
      const rXZ = Math.hypot(n.x, n.z);
      if (rXZ > 4 || Math.abs(n.y) > 4) {
        const desiredY = Math.atan2(-n.x, -n.z);
        const desiredX = Math.max(-1.35, Math.min(1.35, Math.atan2(-n.y, Math.max(1, rXZ))));
        targetCam.rotY = shortestAngleTarget(cam.rotY, desiredY);
        targetCam.rotX = desiredX;
      }
      targetCam.x = 0; targetCam.y = 0;
      if (targetCam.zoom < 1.12) targetCam.zoom = 1.25;
      autoOrbit = false;
      toggleOrbitBtn.classList.remove("active");
    }
  }

  function selectNode(id, panTo = true, openInspector = true) {
    const targetNode = gNodeById[id];
    if (targetNode && targetNode._isMicro && !deepXray) {
      setDeepXray(true);
    }
    if (targetNode && !targetNode._isHub && (targetNode.status === "cancelled" || targetNode.status === "superseded") && !showInactive) {
      showInactive = true;
      const btn = document.getElementById("toggleInactive");
      btn.classList.add("active");
      btn.textContent = "🔴 ซ่อนยกเลิก";
      refreshModeHint();
    }
    selectedId = id;
    if (panTo) focusCameraOn(id);
    renderDocList();
    renderInspector(id);
    if (openInspector) setRight(true);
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
    const panel = document.getElementById("inspectorBody");
    const node = gNodeById[id];
    if (!node) return;

    if (node._hubKind === "section" || node._hubKind === "clause") {
      const isSec = node._hubKind === "section";
      const label = node.title;
      const bucket = isSec
        ? (((graphData.hubs || {}).sections || {})[label] || { active: [], inactive: [] })
        : (clauseBuckets[label] || { active: [], inactive: [] });
      panel.innerHTML = `
        <span class="badge ${isSec ? 'b-sec' : 'b-clause'}">${isSec ? '🧬 Section Micro-Node (มาตรา)' : '⚡ Clause Micro-Node (ข้อระเบียบ)'}</span>
        <h2 style="margin-top:8px;">${escapeHtml(label)}</h2>
        <div style="font-size:12px;color:var(--muted);margin-bottom:6px;">
          เชื่อมโยงทั้งหมด <b>${(bucket.active || []).length + (bucket.inactive || []).length}</b> เอกสาร (🟢 ${(bucket.active || []).length} มีผลบังคับใช้ · 🔴 ${(bucket.inactive || []).length} ยกเลิก)
        </div>
        <div class="btn-row">
          <button class="action-btn primary" id="btnFocusLocal">🎯 โฟกัสสายประสาทนี้ (Local)</button>
          <button class="action-btn" id="btnSearchMicro">🔍 ค้นหาในสารบัญ</button>
        </div>
        <div class="sec-title">🟢 เอกสารที่มีผลบังคับใช้ (${(bucket.active || []).length})</div>
        <div>${linkChips(bucket.active || [])}</div>
        <div class="sec-title">🔴 ยกเลิก / ถูกแทนที่ (${(bucket.inactive || []).length})</div>
        <div>${linkChips(bucket.inactive || [])}</div>
      `;
      panel.querySelector("#btnFocusLocal").onclick = () => {
        localOnly = !localOnly; document.getElementById("toggleLocal").classList.toggle("active", localOnly);
      };
      panel.querySelector("#btnSearchMicro").onclick = () => {
        const sb = document.getElementById("searchBox");
        sb.value = label;
        searchQuery = label.toLowerCase();
        setLeft(true);
        renderDocList();
      };
      bindInspectorJumps(panel);
      return;
    }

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
        filterTopic = topic; topicSel.value = topic; setLeft(true); renderDocList();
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

    const secChipsHtml = (d.cites_sections || []).slice(0, 16).map(s => {
      const sid = `SEC::${s}`;
      return gNodeById[sid]
        ? `<span class="link-chip" data-jump="${escapeHtml(sid)}">🧬 ${escapeHtml(s)}</span>`
        : `<span class="chip">${escapeHtml(s)}</span>`;
    }).join(" ") || "-";

    const clChipsHtml = (d.cites_clauses || []).filter(c => gNodeById[`CL::${c}`]).slice(0, 14).map(c =>
      `<span class="link-chip" data-jump="${escapeHtml(`CL::${c}`)}">⚡ ${escapeHtml(c)}</span>`
    ).join(" ");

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
        <div><b>อ้างถึงมาตรา (คลิกเปิด Deep X-Ray):</b> ${secChipsHtml}</div>
        ${clChipsHtml ? `<div><b>ข้อระเบียบร่วม:</b> ${clChipsHtml}</div>` : ""}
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
        selectNode(el.dataset.jump, true, true);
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
      body.textContent = `ไม่สามารถโหลดไฟล์ Markdown ผ่านเบราว์เซอร์ได้ (${err.message})\n\nเส้นทางไฟล์ใน Vault: ${d.vault_path}`;
    }
  }
  document.getElementById("closeModal").onclick = () => document.getElementById("readerModal").classList.remove("open");
  document.getElementById("readerModal").onclick = e => { if (e.target.id === "readerModal") e.target.classList.remove("open"); };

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
      if (filterStatus === "inactive" && !showInactive) {
        showInactive = true;
        document.getElementById("toggleInactive").classList.add("active");
        simEnergy = 0.45;
      }
      renderDocList();
    });
  });
  typeSel.onchange = () => { filterType = typeSel.value; renderDocList(); };
  topicSel.onchange = () => { filterTopic = topicSel.value; renderDocList(); };
  yearSel.onchange = () => { filterYear = yearSel.value; renderDocList(); };
  document.getElementById("toggleHubs").onclick = e => {
    showHubs = !showHubs; e.target.classList.toggle("active", showHubs); simEnergy = 0.5; refreshModeHint();
  };
  document.getElementById("toggleInactive").onclick = e => {
    showInactive = !showInactive;
    e.target.classList.toggle("active", showInactive);
    e.target.textContent = showInactive ? "🔴 ซ่อนยกเลิก" : "🔴 แสดงยกเลิก";
    simEnergy = 0.5;
    refreshModeHint();
  };
  const toggleLabelsBtn = document.getElementById("toggleLabels");
  function setShowLabels(on) {
    showLabels = !!on;
    toggleLabelsBtn.classList.toggle("active", showLabels);
    toggleLabelsBtn.textContent = showLabels ? "🏷️ ตัวหนังสือ" : "🏷️ ซ่อนชื่อ";
  }
  toggleLabelsBtn.onclick = () => setShowLabels(!showLabels);
  document.getElementById("togglePulses").onclick = e => {
    showPulses = !showPulses; e.target.classList.toggle("active", showPulses);
  };
  document.getElementById("toggleLocal").onclick = e => {
    localOnly = !localOnly; e.target.classList.toggle("active", localOnly);
  };
  document.getElementById("themeToggle").onclick = () => document.body.classList.toggle("light");

  renderDocList();
  const initialDoc = allDocs.find(d => d.doc_type === "พ.ร.บ.") || allDocs[0];
  if (initialDoc) {
    selectedId = initialDoc.id;
    renderInspector(initialDoc.id);
    renderDocList();
  }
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
    readme = f"""# 🧠 gprocurement-brain — 3D Neuro-Link Legal Brain & Obsidian Vault

คลังสมองกฎหมายจัดซื้อจัดจ้างภาครัฐของไทย (พ.ร.บ. พ.ศ. 2560 · กฎกระทรวง · ระเบียบกระทรวงการคลัง · หนังสือเวียน กวจ.) สร้างและอัปเดตอัตโนมัติทุกเช้า 07:00 น. (`Asia/Bangkok`)

## 🔬 เปิดเครื่องสแกนสมอง 3D ทันที (ไม่ต้องติดตั้งโปรแกรม)
- **3D Web Brain X-Ray Scanner:** https://toonsmith1.github.io/gprocurement-brain/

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
