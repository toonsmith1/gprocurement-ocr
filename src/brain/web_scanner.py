"""Self-contained GPU WebGL 3D/2D Neuro-Link Brain Observatory (index.html).

Generates vault/index.html + vault/.nojekyll + vault/README.md so the Obsidian Vault
doubles as a studio-grade GitHub Pages WebGL 3D Brain Scanner AND works offline via file://.
Zero external JavaScript CDN dependencies: custom pure WebGL 1.0 GLSL shaders render
3D curved synaptic filaments, volumetric ray-shaded neuron spheres, additive plasma pulses,
and a subtle 3D depth starfield at 60 FPS with automatic Canvas 2D fallback.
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
<meta name="description" content="Interactive WebGL 3D Neuro-Link Legal Brain Explorer for Thai Public Procurement Law (พ.ร.บ. จัดซื้อจัดจ้างฯ พ.ศ. 2560)" />
<title>Neuro-Link Legal Brain — 3D WebGL Observatory</title>
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Thai:wght@400;500;600;700&family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet" media="print" onload="this.media='all'" />
<style>
:root {
  --bg: #050911;
  --bg-radial-inner: #0d1628;
  --bg-radial-outer: #04070d;
  --surface: rgba(11, 17, 29, 0.84);
  --surface-elevated: rgba(16, 24, 40, 0.92);
  --surface-solid: #0c1322;
  --surface-hover: rgba(30, 44, 70, 0.56);
  --surface-subtle: rgba(20, 30, 48, 0.62);
  --border: rgba(148, 163, 184, 0.14);
  --border-strong: rgba(148, 163, 184, 0.26);
  --sheen: inset 0 1px 0 rgba(255, 255, 255, 0.055);
  --shadow: 0 18px 50px rgba(0, 0, 0, 0.55);
  --shadow-sm: 0 8px 24px rgba(0, 0, 0, 0.36);

  --text: #eef3f9;
  --text-secondary: #a8b7ce;
  --muted: #7687a1;
  --accent: #38bdf8;
  --accent-strong: #0ea5e9;
  --accent-soft: rgba(56, 189, 248, 0.14);

  --green: #22c55e;
  --green-soft: rgba(34, 197, 94, 0.14);
  --amber: #eab308;
  --amber-soft: rgba(234, 179, 8, 0.14);
  --orange: #f59e0b;
  --orange-soft: rgba(245, 158, 11, 0.14);
  --red: #ef4444;
  --red-soft: rgba(239, 68, 68, 0.14);
  --teal: #2dd4bf;
  --teal-soft: rgba(45, 212, 191, 0.15);
  --rose: #f472b6;
  --rose-soft: rgba(244, 114, 182, 0.15);
  --indigo: #6366f1;
  --sky: #3b82f6;

  --radius-sm: 8px;
  --radius-md: 12px;
  --radius-lg: 16px;
  --font-sans: "IBM Plex Sans Thai", "Inter", "Sarabun", "Noto Sans Thai", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  --font-mono: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace;
}

body.light {
  --bg: #f3f6fa;
  --bg-radial-inner: #ffffff;
  --bg-radial-outer: #e9eff7;
  --surface: rgba(255, 255, 255, 0.90);
  --surface-elevated: rgba(255, 255, 255, 0.97);
  --surface-solid: #ffffff;
  --surface-hover: rgba(15, 23, 42, 0.055);
  --surface-subtle: #f1f5f9;
  --border: rgba(15, 23, 42, 0.10);
  --border-strong: rgba(15, 23, 42, 0.20);
  --sheen: inset 0 1px 0 rgba(255, 255, 255, 0.9);
  --shadow: 0 16px 40px rgba(15, 23, 42, 0.12);
  --shadow-sm: 0 6px 18px rgba(15, 23, 42, 0.08);

  --text: #0f172a;
  --text-secondary: #334155;
  --muted: #64748b;
  --accent: #0284c7;
  --accent-strong: #0369a1;
  --accent-soft: rgba(2, 132, 199, 0.10);
}

*, *::before, *::after { box-sizing: border-box; }
html, body {
  margin: 0; padding: 0; width: 100%; height: 100%;
  background: var(--bg); color: var(--text);
  font-family: var(--font-sans); font-size: 13.5px; line-height: 1.5;
  overflow: hidden; -webkit-font-smoothing: antialiased;
}
button, input, select { font-family: inherit; }
code, .mono { font-family: var(--font-mono); font-variant-numeric: tabular-nums; }
.num { font-variant-numeric: tabular-nums; }

/* Custom subtle scrollbars */
::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: var(--border-strong); border-radius: 99px; }
::-webkit-scrollbar-thumb:hover { background: var(--muted); }

.app {
  display: flex; flex-direction: column; height: 100vh; width: 100vw;
  position: relative; background: radial-gradient(ellipse at 50% 45%, var(--bg-radial-inner) 0%, var(--bg-radial-outer) 100%);
}

/* ==================== TOP BAR ==================== */
.topbar {
  height: 52px; padding: 0 16px;
  display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 12px;
  background: var(--surface); border-bottom: 1px solid var(--border);
  backdrop-filter: blur(18px) saturate(140%); -webkit-backdrop-filter: blur(18px) saturate(140%);
  box-shadow: var(--sheen); z-index: 30; flex-shrink: 0;
  transition: transform 0.28s cubic-bezier(0.22, 1, 0.36, 1), margin-top 0.28s ease, opacity 0.22s ease;
}
.app.ui-hidden .topbar {
  margin-top: -52px; transform: translateY(-100%); opacity: 0; pointer-events: none;
}

.brand { display: flex; align-items: center; gap: 10px; min-width: 0; }
.brand-mark {
  width: 28px; height: 28px; border-radius: 8px; flex-shrink: 0;
  background: var(--surface-subtle); border: 1px solid var(--border-strong);
  display: grid; place-items: center; color: var(--accent);
}
.brand-text { display: flex; flex-direction: column; min-width: 0; }
.brand-text h1 {
  margin: 0; font-size: 13.5px; font-weight: 700; letter-spacing: -0.01em;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; line-height: 1.2;
}
.brand-sub {
  font-size: 11px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}

.nav-segment {
  display: inline-flex; align-items: center; gap: 2px;
  padding: 3px; border-radius: 10px;
  background: var(--surface-subtle); border: 1px solid var(--border);
}
.tab-btn {
  display: inline-flex; align-items: center; gap: 6px;
  background: transparent; color: var(--text-secondary); border: none;
  padding: 5px 12px; border-radius: 7px; cursor: pointer;
  font-size: 12.5px; font-weight: 600; white-space: nowrap;
  transition: background 0.16s ease, color 0.16s ease;
}
.tab-btn:hover { color: var(--text); background: var(--surface-hover); }
.tab-btn.active {
  background: var(--surface-elevated); color: var(--text);
  box-shadow: 0 1px 4px rgba(0,0,0,0.25), inset 0 0 0 1px var(--border-strong);
}
.tab-count {
  font-size: 10.5px; font-family: var(--font-mono); color: var(--muted);
  padding: 0 5px; border-radius: 99px; background: var(--surface-hover);
}
.tab-btn.active .tab-count { color: var(--accent); background: var(--accent-soft); }

.top-actions { display: flex; align-items: center; justify-content: flex-end; gap: 8px; }
.cmd-trigger {
  display: inline-flex; align-items: center; gap: 8px;
  height: 32px; padding: 0 10px; border-radius: 8px;
  background: var(--surface-subtle); border: 1px solid var(--border);
  color: var(--muted); cursor: pointer; font-size: 12px; font-weight: 500;
  transition: border-color 0.15s ease, color 0.15s ease, background 0.15s ease;
}
.cmd-trigger:hover { border-color: var(--border-strong); color: var(--text); background: var(--surface-hover); }
.kbd {
  font-family: var(--font-mono); font-size: 10.5px; padding: 1px 5px;
  border-radius: 5px; background: var(--surface-solid); border: 1px solid var(--border-strong);
  color: var(--text-secondary);
}
.top-icon-btn {
  width: 32px; height: 32px; border-radius: 8px;
  display: grid; place-items: center; cursor: pointer;
  background: transparent; border: 1px solid var(--border); color: var(--text-secondary);
  transition: all 0.15s ease;
}
.top-icon-btn:hover { color: var(--text); border-color: var(--border-strong); background: var(--surface-hover); }

/* ==================== STAGE & WEBGL CANVASES ==================== */
.stage { position: relative; flex: 1; min-height: 0; overflow: hidden; }
.workspace { position: absolute; inset: 0; overflow: hidden; }
canvas#glCanvas, canvas#overlayCanvas {
  position: absolute; inset: 0; width: 100%; height: 100%; display: block;
}
canvas#glCanvas { cursor: grab; touch-action: none; }
canvas#glCanvas:active { cursor: grabbing; }
canvas#overlayCanvas { pointer-events: none; }

/* ==================== DRAWERS (LEFT & RIGHT) ==================== */
.drawer {
  position: absolute; top: 14px; bottom: 14px;
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius-lg);
  backdrop-filter: blur(20px) saturate(140%); -webkit-backdrop-filter: blur(20px) saturate(140%);
  box-shadow: var(--shadow), var(--sheen);
  display: flex; flex-direction: column; overflow: hidden; z-index: 20;
  transition: transform 0.32s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.22s ease;
}
.sidebar { left: 14px; width: 312px; transform: translateX(0); opacity: 1; }
.sidebar.collapsed { transform: translateX(calc(-100% - 28px)); opacity: 0; pointer-events: none; }

.inspector { right: 14px; width: 404px; transform: translateX(0); opacity: 1; }
.inspector.collapsed { transform: translateX(calc(100% + 28px)); opacity: 0; pointer-events: none; }

.drawer-head {
  height: 44px; padding: 0 14px; border-bottom: 1px solid var(--border);
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  flex-shrink: 0;
}
.drawer-title {
  display: flex; align-items: center; gap: 8px;
  font-size: 12.5px; font-weight: 700; letter-spacing: 0.01em; color: var(--text);
}
.drawer-close {
  width: 26px; height: 26px; border-radius: 7px; border: 1px solid transparent;
  background: transparent; color: var(--muted); cursor: pointer;
  display: grid; place-items: center; transition: all 0.15s ease;
}
.drawer-close:hover { background: var(--surface-hover); color: var(--text); border-color: var(--border); }

/* Edge Handle Toggles */
.edge-handle {
  position: absolute; top: 50%; transform: translateY(-50%); z-index: 18;
  background: var(--surface); color: var(--text-secondary); border: 1px solid var(--border);
  backdrop-filter: blur(14px); box-shadow: var(--shadow-sm), var(--sheen);
  cursor: pointer; padding: 12px 7px;
  display: flex; flex-direction: column; align-items: center; gap: 6px;
  font-size: 11px; font-weight: 600; transition: all 0.2s ease;
}
.edge-handle:hover { color: var(--text); border-color: var(--border-strong); background: var(--surface-elevated); }
.edge-left { left: 0; border-left: none; border-radius: 0 10px 10px 0; }
.edge-right { right: 0; border-right: none; border-radius: 10px 0 0 10px; }
.edge-handle.hidden, .app.ui-hidden .edge-handle { opacity: 0; pointer-events: none; }

/* Sidebar Filter Controls */
.filter-pane { padding: 12px 12px 10px; border-bottom: 1px solid var(--border); flex-shrink: 0; }
.search-wrap { position: relative; }
.search-wrap svg {
  position: absolute; left: 10px; top: 50%; transform: translateY(-50%);
  color: var(--muted); pointer-events: none;
}
.search-input {
  width: 100%; height: 34px; padding: 0 10px 0 32px; border-radius: var(--radius-sm);
  border: 1px solid var(--border); background: var(--surface-subtle); color: var(--text);
  font-size: 12.5px; outline: none; transition: border-color 0.15s ease, box-shadow 0.15s ease;
}
.search-input:focus { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }

.status-seg {
  display: grid; grid-template-columns: repeat(5, 1fr); gap: 2px;
  margin-top: 8px; padding: 3px; border-radius: 9px;
  background: var(--surface-subtle); border: 1px solid var(--border);
}
.seg-chip {
  font-size: 10.8px; font-weight: 600; padding: 4px 1px; border-radius: 6px;
  border: none; background: transparent; color: var(--muted); cursor: pointer;
  transition: all 0.14s ease; text-align: center; white-space: nowrap;
}
.seg-chip:hover { color: var(--text); }
.seg-chip.active {
  background: var(--surface-elevated); color: var(--text);
  box-shadow: 0 1px 3px rgba(0,0,0,0.22);
}

.select-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-top: 8px; }
select.ctrl {
  width: 100%; height: 30px; padding: 0 8px; border-radius: 7px;
  border: 1px solid var(--border); background: var(--surface-subtle); color: var(--text);
  font-size: 11.5px; outline: none; cursor: pointer;
}
select.ctrl:focus { border-color: var(--accent); }
select.ctrl-full { grid-column: 1 / -1; }

.list-meta-bar {
  padding: 6px 12px; font-size: 11px; color: var(--muted);
  display: flex; align-items: center; justify-content: space-between;
  border-bottom: 1px solid var(--border); flex-shrink: 0;
}
.doc-list { flex: 1; overflow-y: auto; padding: 6px 8px; }
.doc-item {
  position: relative; padding: 8px 10px 8px 13px; border-radius: 9px;
  cursor: pointer; margin-bottom: 3px; border: 1px solid transparent;
  transition: background 0.14s ease, border-color 0.14s ease;
}
.doc-item::before {
  content: ""; position: absolute; left: 4px; top: 10px; bottom: 10px; width: 3px;
  border-radius: 3px; background: var(--item-color, var(--green)); opacity: 0.85;
}
.doc-item:hover { background: var(--surface-hover); }
.doc-item.selected {
  background: var(--accent-soft); border-color: rgba(56, 189, 248, 0.34);
}
.doc-item-title {
  font-size: 12.5px; font-weight: 600; line-height: 1.38; color: var(--text);
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
}
.doc-item-meta {
  font-size: 11px; color: var(--muted); margin-top: 4px;
  display: flex; align-items: center; gap: 5px; flex-wrap: wrap;
}
.meta-pill {
  font-size: 10.5px; padding: 1px 6px; border-radius: 4px;
  background: var(--surface-subtle); color: var(--text-secondary);
}
.flag-pill {
  font-size: 10px; font-weight: 700; padding: 1px 5px; border-radius: 4px;
}
.flag-review { background: rgba(251, 146, 60, 0.18); color: #fb923c; }
.flag-critical { background: rgba(239, 68, 68, 0.20); color: #f87171; }
.flag-amended { background: rgba(250, 204, 21, 0.18); color: #facc15; }
.flag-ext { background: rgba(129, 140, 248, 0.18); color: #818cf8; }
.flag-appeal { background: rgba(244, 114, 182, 0.18); color: #f472b6; }
.flag-consult { background: rgba(6, 182, 212, 0.18); color: #22d3ee; }
body.light .flag-review { color: #c2410c; }
body.light .flag-critical { color: #b91c1c; }
body.light .flag-amended { color: #a16207; }
body.light .flag-ext { color: #4338ca; }
body.light .flag-appeal { color: #be185d; }
body.light .flag-consult { color: #0e7490; }
.spot-sep { width: 1px; height: 16px; background: var(--border); margin: 0 2px; flex-shrink: 0; }

/* ==================== FLOATING BOTTOM GLASS DOCK ==================== */
.dock-wrap {
  position: absolute; bottom: 14px; left: 50%; transform: translateX(-50%);
  z-index: 22; display: flex; flex-direction: column; align-items: center; gap: 7px;
  max-width: calc(100vw - 24px);
  transition: transform 0.28s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.22s ease;
}
.app.ui-hidden .dock-wrap {
  transform: translate(-50%, 110px); opacity: 0; pointer-events: none;
}

/* Interactive Spotlight Filter Strip (click any category to isolate/highlight in 3D!) */
.spotlight-bar {
  display: flex; align-items: center; gap: 4px; flex-wrap: nowrap;
  padding: 3px 5px; border-radius: 999px; overflow-x: auto; scrollbar-width: none;
  background: var(--surface); border: 1px solid var(--border);
  backdrop-filter: blur(18px) saturate(140%); -webkit-backdrop-filter: blur(18px) saturate(140%);
  box-shadow: var(--shadow-sm), var(--sheen); max-width: 100%;
}
.spotlight-bar::-webkit-scrollbar { display: none; }
.spot-pill {
  display: inline-flex; align-items: center; gap: 5px; height: 26px;
  padding: 0 9px; border-radius: 999px; border: 1px solid transparent;
  background: transparent; color: var(--text-secondary); cursor: pointer;
  font-size: 11.2px; font-weight: 600; white-space: nowrap; flex-shrink: 0;
  transition: all 0.15s ease;
}
.spot-pill:hover { background: var(--surface-hover); color: var(--text); }
.spot-pill.active {
  background: var(--spot-bg, var(--accent-soft));
  color: var(--spot-fg, var(--text));
  border-color: var(--spot-bd, var(--border-strong));
}
.spot-cnt {
  font-family: var(--font-mono); font-size: 10.2px; opacity: 0.8;
}
.spot-sym {
  display: inline-flex; align-items: center; justify-content: center;
  width: 12px; height: 12px; flex-shrink: 0;
}

.dock {
  display: flex; align-items: center; gap: 2px; flex-wrap: nowrap; justify-content: center;
  padding: 4px 6px; border-radius: 13px; overflow-x: auto; scrollbar-width: none;
  background: var(--surface); border: 1px solid var(--border);
  backdrop-filter: blur(20px) saturate(150%); -webkit-backdrop-filter: blur(20px) saturate(150%);
  box-shadow: var(--shadow), var(--sheen);
}
.dock::-webkit-scrollbar { display: none; }
.dock-sep { width: 1px; height: 18px; background: var(--border); margin: 0 2px; flex-shrink: 0; }
.dock-btn {
  display: inline-flex; align-items: center; gap: 5px; height: 30px;
  padding: 0 8px; border-radius: 8px; border: 1px solid transparent;
  background: transparent; color: var(--text-secondary); cursor: pointer;
  font-size: 11.5px; font-weight: 600; white-space: nowrap; flex-shrink: 0;
  transition: all 0.15s ease;
}
.dock-btn:hover { background: var(--surface-hover); color: var(--text); }
.dock-btn.active {
  background: var(--accent-soft); color: var(--accent);
  border-color: rgba(56, 189, 248, 0.28);
}
.dock-btn.xray-active {
  background: var(--teal-soft); color: var(--teal);
  border-color: rgba(45, 212, 191, 0.34);
}
.dock-btn.danger-active {
  background: var(--red-soft); color: var(--red);
  border-color: rgba(239, 68, 68, 0.30);
}
.dock-btn svg { width: 14px; height: 14px; flex-shrink: 0; }

/* Expandable Legend Popover above Dock */
.legend-popover {
  display: none; padding: 10px 14px; border-radius: 12px;
  background: var(--surface-elevated); border: 1px solid var(--border-strong);
  backdrop-filter: blur(18px); box-shadow: var(--shadow), var(--sheen);
  font-size: 11.5px; color: var(--text-secondary);
  gap: 12px; flex-wrap: wrap; justify-content: center; max-width: 720px;
}
.legend-popover.open { display: flex; }
.leg-item { display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; }
.dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
.leg-line { width: 14px; height: 2px; border-radius: 2px; display: inline-block; }

/* Subtle Top-Center GPU Telemetry Pill (never collides with sidebars or bottom dock) */
.telemetry {
  position: absolute; top: 14px; left: 50%; transform: translateX(-50%); z-index: 16;
  display: inline-flex; align-items: center; gap: 7px;
  padding: 4px 11px; border-radius: 999px;
  background: var(--surface); border: 1px solid var(--border);
  backdrop-filter: blur(14px); font-size: 11px; color: var(--muted);
  pointer-events: none; white-space: nowrap;
  transition: opacity 0.25s ease, transform 0.25s ease;
}
.app.ui-hidden .telemetry { opacity: 0; transform: translate(-50%, -20px); }
.gpu-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--green); }
.gpu-dot.fallback { background: var(--amber); }

/* Whisper Restore Button in Zen Mode */
.restore-ui-btn {
  position: absolute; bottom: 16px; right: 16px; z-index: 35;
  display: inline-flex; align-items: center; gap: 6px;
  padding: 7px 13px; border-radius: 999px; border: 1px solid var(--border-strong);
  background: var(--surface); color: var(--text); cursor: pointer;
  font-size: 12px; font-weight: 600; backdrop-filter: blur(14px);
  opacity: 0; pointer-events: none; transform: translateY(8px);
  transition: opacity 0.22s ease, transform 0.22s ease;
}
.app.ui-hidden .restore-ui-btn { opacity: 0.45; pointer-events: auto; transform: translateY(0); }
.app.ui-hidden .restore-ui-btn:hover { opacity: 1; border-color: var(--accent); color: var(--accent); }

/* ==================== FLOATING HOVER CARD ==================== */
.hover-card {
  position: absolute; z-index: 28; pointer-events: none;
  max-width: 310px; padding: 9px 12px; border-radius: 11px;
  background: var(--surface-elevated); border: 1px solid var(--border-strong);
  backdrop-filter: blur(16px); box-shadow: var(--shadow-sm), var(--sheen);
  opacity: 0; transform: translateY(4px); transition: opacity 0.12s ease, transform 0.12s ease;
}
.hover-card.visible { opacity: 1; transform: translateY(0); }
.hc-kicker {
  display: flex; align-items: center; gap: 6px;
  font-size: 10.5px; font-weight: 600; color: var(--muted); margin-bottom: 3px;
}
.hc-title { font-size: 12.5px; font-weight: 600; color: var(--text); line-height: 1.38; }
.hc-meta { font-size: 11px; color: var(--muted); margin-top: 4px; display: flex; gap: 8px; }

/* ==================== INSPECTOR PANEL ==================== */
.inspector-body { flex: 1; overflow-y: auto; padding: 14px 16px 24px; }
.insp-badges { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; margin-bottom: 10px; }
.badge {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 600;
}
.b-active { background: var(--green-soft); color: var(--green); }
.b-amended { background: var(--amber-soft); color: var(--amber); }
.b-superseded, .b-cancelled { background: var(--red-soft); color: var(--red); }
.b-warn { background: var(--orange-soft); color: var(--orange); }
.b-hub { background: var(--accent-soft); color: var(--accent); }
.b-sec { background: var(--teal-soft); color: var(--teal); }
.b-clause { background: var(--rose-soft); color: var(--rose); }
.b-neutral { background: var(--surface-subtle); color: var(--text-secondary); border: 1px solid var(--border); }

.inspector-body h2 {
  margin: 0 0 8px; font-size: 15.5px; font-weight: 700; line-height: 1.42; letter-spacing: -0.01em;
}
.insp-meta-row {
  display: flex; flex-wrap: wrap; gap: 6px 12px; font-size: 11.5px; color: var(--muted);
  margin-bottom: 12px; padding-bottom: 12px; border-bottom: 1px solid var(--border);
}
.copy-id {
  cursor: pointer; padding: 1px 6px; border-radius: 5px;
  background: var(--surface-subtle); color: var(--text-secondary);
  border: 1px solid var(--border); font-size: 11px;
}
.copy-id:hover { color: var(--accent); border-color: var(--accent); }

.action-row { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 14px; }
.action-btn {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 6px 11px; border-radius: 8px; font-size: 12px; font-weight: 600;
  border: 1px solid var(--border); background: var(--surface-subtle); color: var(--text);
  cursor: pointer; text-decoration: none; transition: all 0.14s ease;
}
.action-btn:hover { background: var(--surface-hover); border-color: var(--border-strong); }
.action-btn.primary {
  background: var(--accent-strong); border-color: var(--accent-strong); color: #fff;
}
.action-btn.primary:hover { filter: brightness(1.08); }

.alert-box {
  padding: 10px 12px; border-radius: 9px; margin: 10px 0;
  font-size: 12px; line-height: 1.55; border: 1px solid transparent;
}
.alert-danger { background: var(--red-soft); border-color: rgba(239, 68, 68, 0.24); }
.alert-warning { background: var(--amber-soft); border-color: rgba(234, 179, 8, 0.24); }
.alert-caution { background: var(--orange-soft); border-color: rgba(245, 158, 11, 0.24); }

.sec-title {
  font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em;
  color: var(--muted); margin: 16px 0 8px; display: flex; align-items: center; gap: 6px;
}
.sec-title::after { content: ""; flex: 1; height: 1px; background: var(--border); }

.summary-lead { margin: 0 0 8px; font-size: 13px; line-height: 1.65; color: var(--text); }
ul.clean { margin: 4px 0 8px; padding-left: 17px; }
ul.clean li { margin-bottom: 6px; font-size: 12.5px; line-height: 1.55; color: var(--text-secondary); }

.syn-group { margin-bottom: 10px; }
.syn-label { font-size: 11px; font-weight: 600; color: var(--muted); margin-bottom: 5px; }
.chip-wrap { display: flex; flex-wrap: wrap; gap: 5px; }
.link-chip {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 4px 9px; border-radius: 7px; font-size: 11.5px; font-weight: 500;
  background: var(--surface-subtle); border: 1px solid var(--border); color: var(--text);
  cursor: pointer; text-decoration: none; transition: all 0.14s ease; max-width: 100%;
}
.link-chip:hover { border-color: var(--accent); background: var(--accent-soft); color: var(--text); }
.link-chip.sec-chip { border-color: rgba(45, 212, 191, 0.26); color: var(--teal); }
.link-chip.sec-chip:hover { background: var(--teal-soft); }
.link-chip.cl-chip { border-color: rgba(244, 114, 182, 0.26); color: var(--rose); }
.link-chip.cl-chip:hover { background: var(--rose-soft); }

/* ==================== ALT VIEWS (CHAINS / CATALOG / CHANGELOG) ==================== */
.alt-view {
  position: absolute; inset: 0; overflow-y: auto; padding: 24px 28px 48px;
  display: none; background: var(--bg); z-index: 24;
}
.alt-view.active { display: block; }
.alt-inner { max-width: 1140px; margin: 0 auto; }
.alt-header {
  display: flex; align-items: flex-end; justify-content: space-between; flex-wrap: wrap; gap: 12px;
  margin-bottom: 20px; padding-bottom: 14px; border-bottom: 1px solid var(--border);
}
.alt-header h2 { margin: 0; font-size: 19px; font-weight: 700; letter-spacing: -0.015em; }
.alt-sub { font-size: 12.5px; color: var(--muted); margin-top: 3px; }
.alt-section-title { font-size: 13.5px; font-weight: 700; margin: 22px 0 10px; color: var(--text); }

.chain-card {
  background: var(--surface-solid); border: 1px solid var(--border); border-radius: var(--radius-md);
  padding: 13px 16px; margin-bottom: 10px; box-shadow: var(--sheen);
}
table.catalog {
  width: 100%; border-collapse: separate; border-spacing: 0; font-size: 12.5px;
  background: var(--surface-solid); border: 1px solid var(--border); border-radius: var(--radius-md); overflow: hidden;
}
table.catalog th, table.catalog td {
  text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--border); vertical-align: top;
}
table.catalog th {
  position: sticky; top: 0; background: var(--surface-elevated); color: var(--muted);
  font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; z-index: 2;
}
table.catalog tbody tr { cursor: pointer; transition: background 0.12s ease; }
table.catalog tbody tr:hover td { background: var(--surface-hover); }
table.catalog tbody tr:last-child td { border-bottom: none; }

/* ==================== MODALS (COMMAND PALETTE & MD READER) ==================== */
.modal-backdrop {
  position: fixed; inset: 0; background: rgba(2, 6, 15, 0.72);
  backdrop-filter: blur(8px); display: none; align-items: center; justify-content: center;
  z-index: 60; padding: 20px;
}
.modal-backdrop.open { display: flex; }

.cmd-modal {
  width: min(620px, 100%); max-height: 76vh;
  background: var(--surface-solid); border: 1px solid var(--border-strong); border-radius: 16px;
  box-shadow: var(--shadow), var(--sheen); display: flex; flex-direction: column; overflow: hidden;
  align-self: flex-start; margin-top: 8vh;
}
.cmd-input-row {
  display: flex; align-items: center; gap: 10px; padding: 12px 16px;
  border-bottom: 1px solid var(--border);
}
.cmd-input {
  flex: 1; background: transparent; border: none; outline: none;
  color: var(--text); font-size: 14.5px; font-weight: 500;
}
.cmd-results { flex: 1; overflow-y: auto; padding: 8px; max-height: 440px; }
.cmd-item {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  padding: 9px 11px; border-radius: 9px; cursor: pointer;
  transition: background 0.1s ease;
}
.cmd-item:hover, .cmd-item.active { background: var(--accent-soft); }
.cmd-item-main { min-width: 0; }
.cmd-item-title {
  font-size: 13px; font-weight: 600; color: var(--text);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.cmd-item-sub { font-size: 11px; color: var(--muted); }
.cmd-footer {
  padding: 8px 14px; border-top: 1px solid var(--border);
  font-size: 11px; color: var(--muted); display: flex; gap: 14px;
}

.reader-modal {
  width: min(920px, 100%); max-height: 88vh;
  background: var(--surface-solid); border: 1px solid var(--border-strong); border-radius: 16px;
  box-shadow: var(--shadow), var(--sheen); display: flex; flex-direction: column; overflow: hidden;
}
.modal-head {
  padding: 13px 18px; border-bottom: 1px solid var(--border);
  display: flex; justify-content: space-between; align-items: center; gap: 12px;
}
.modal-body {
  padding: 18px 22px; overflow-y: auto; white-space: pre-wrap;
  line-height: 1.75; font-size: 13.5px; color: var(--text);
}

@media (max-width: 960px) {
  .topbar { grid-template-columns: auto 1fr auto; padding: 0 10px; }
  .brand-sub { display: none; }
  .sidebar { width: min(300px, calc(100vw - 24px)); }
  .inspector { width: min(380px, calc(100vw - 24px)); }
  .telemetry { display: none; }
  .dock-btn span { display: none; }
  .dock-btn { padding: 0 9px; }
}
</style>
</head>
<body>
<div class="app" id="appRoot">
  <!-- TOP NAVIGATION -->
  <header class="topbar">
    <div class="brand">
      <div class="brand-mark" aria-hidden="true">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <circle cx="12" cy="12" r="3"/><circle cx="5" cy="6" r="2"/><circle cx="19" cy="6" r="2"/>
          <circle cx="5" cy="18" r="2"/><circle cx="19" cy="18" r="2"/>
          <path d="M6.8 7.2 9.8 10.2M17.2 7.2 14.2 10.2M6.8 16.8 9.8 13.8M17.2 16.8 14.2 13.8"/>
        </svg>
      </div>
      <div class="brand-text">
        <h1>Neuro-Link Legal Brain</h1>
        <div class="brand-sub" id="brandSub">กำลังโหลดข้อมูลสมองกฎหมาย...</div>
      </div>
    </div>

    <nav class="nav-segment" aria-label="Workspace views">
      <button class="tab-btn active" data-tab="graph">
        <span>3D Brain</span>
      </button>
      <button class="tab-btn" data-tab="chains">
        <span>ห่วงโซ่แก้ไข</span>
        <span class="tab-count" id="tabChainsCount">0</span>
      </button>
      <button class="tab-btn" data-tab="catalog">
        <span>สารบัญ</span>
        <span class="tab-count" id="tabCatalogCount">0</span>
      </button>
      <button class="tab-btn" data-tab="changelog">
        <span>Changelog</span>
      </button>
    </nav>

    <div class="top-actions">
      <button class="cmd-trigger" id="openCmdPalette" title="ค้นหาด่วน (⌘K หรือ /)">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
        <span>ค้นหานิวรอน / มาตรา</span>
        <span class="kbd">⌘K</span>
      </button>
      <button class="top-icon-btn" id="themeToggle" title="สลับโหมดสว่าง / มืด">
        <svg id="themeIcon" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>
      </button>
    </div>
  </header>

  <!-- MAIN STAGE -->
  <div class="stage">
    <main class="workspace">
      <canvas id="glCanvas"></canvas>
      <canvas id="overlayCanvas"></canvas>

      <!-- Floating Hover Tooltip -->
      <div class="hover-card" id="hoverCard" aria-hidden="true">
        <div class="hc-kicker" id="hcKicker"></div>
        <div class="hc-title" id="hcTitle"></div>
        <div class="hc-meta" id="hcMeta"></div>
      </div>

      <!-- Bottom Floating Glass Dock + Interactive Spotlight Bar -->
      <div class="dock-wrap">
        <div class="legend-popover" id="legendPopover">
          <span class="leg-item"><span class="dot" style="background:#38bdf8"></span>พ.ร.บ. 2560 (แกนกลาง)</span>
          <span class="leg-item"><span class="dot" style="background:#22c55e"></span>กฎหมายพัสดุ (ใช้งานปกติ)</span>
          <span class="leg-item"><span class="dot" style="background:#818cf8;box-shadow:0 0 0 2px rgba(129,140,248,0.45)"></span>กฎหมายที่เกี่ยวข้อง (วงโคจรเส้นประรอบนอก)</span>
          <span class="leg-item"><span class="dot" style="background:#facc15;box-shadow:0 0 0 2px rgba(250,204,21,0.55)"></span>มีการปรับปรุง (วงแหวนทองทึบ)</span>
          <span class="leg-item"><span class="dot" style="background:#fb923c;box-shadow:0 0 0 2px rgba(251,146,60,0.6)"></span>ต้องตรวจทาน (คลื่นเรดาร์เตือน)</span>
          <span class="leg-item"><span class="dot" style="background:#c084fc"></span>บทวิเคราะห์และคู่มือ (ดาว 4 แฉก)</span>
          <span class="leg-item"><span class="dot" style="background:#f472b6;box-shadow:0 0 0 2px rgba(244,114,182,0.5)"></span>คำวินิจฉัยอุทธรณ์ (ชั้นคดีเสริม — กดเปิด/ปิด)</span>
          <span class="leg-item"><span class="dot" style="background:#06b6d4;box-shadow:0 0 0 2px rgba(6,182,212,0.5)"></span>ข้อหารือ กวจ. (ความเห็นเฉพาะข้อเท็จจริง — กดเปิด/ปิด)</span>
          <span class="leg-item"><span class="dot" style="background:#3b82f6"></span>Topic Hub</span>
          <span class="leg-item"><span class="dot" style="background:#2dd4bf"></span>มาตรา (Deep X-Ray)</span>
          <span class="leg-item"><span class="dot" style="background:#f472b6"></span>ข้อระเบียบ (Deep X-Ray)</span>
          <span class="leg-item"><span class="dot" style="background:#ef4444"></span>ยกเลิก / แทนที่</span>
          <span class="leg-item"><span class="leg-line" style="background:#facc15"></span>แก้ไข</span>
          <span class="leg-item"><span class="leg-line" style="background:#ef4444"></span>ยกเลิก/แทนที่</span>
          <span class="leg-item"><span class="leg-line" style="background:#38bdf8"></span>เชื่อมโยง</span>
        </div>

        <!-- Always-visible Interactive Category Spotlight Bar (click to spotlight!) -->
        <div class="spotlight-bar" id="spotlightBar" role="group" aria-label="Spotlight legal categories">
          <button class="spot-pill" data-spot="procurement" style="--spot-bg:rgba(34,197,94,0.16);--spot-fg:#4ade80;--spot-bd:rgba(34,197,94,0.42);" title="คลิกเพื่อส่องเฉพาะกฎหมายจัดซื้อจัดจ้างภาครัฐ (แกนกลาง)">
            <span class="spot-sym"><svg width="10" height="10" viewBox="0 0 12 12"><circle cx="6" cy="6" r="4.5" fill="#22c55e"/></svg></span>
            <span>พัสดุ</span><span class="spot-cnt" id="cntProc">0</span>
          </button>
          <button class="spot-pill" data-spot="related" style="--spot-bg:rgba(129,140,248,0.18);--spot-fg:#a5b4fc;--spot-bd:rgba(129,140,248,0.48);" title="คลิกเพื่อส่องเฉพาะกฎหมายที่เกี่ยวข้อง (วงโคจรรอบนอก: ป.พ.พ., ป.ป.ช., งบฯ, สารบรรณ...)">
            <span class="spot-sym"><svg width="12" height="12" viewBox="0 0 14 14"><circle cx="7" cy="7" r="3" fill="#818cf8"/><circle cx="7" cy="7" r="5.8" fill="none" stroke="#818cf8" stroke-width="1.3" stroke-dasharray="2.2 1.8"/></svg></span>
            <span>กฎหมายที่เกี่ยวข้อง</span><span class="spot-cnt" id="cntRelated">0</span>
          </button>
          <button class="spot-pill" data-spot="amended" style="--spot-bg:rgba(250,204,21,0.16);--spot-fg:#fde047;--spot-bd:rgba(250,204,21,0.45);" title="คลิกเพื่อส่องเฉพาะฉบับที่มีการแก้ไขปรับปรุงเพิ่มเติม (วงแหวนทอง)">
            <span class="spot-sym"><svg width="12" height="12" viewBox="0 0 14 14"><circle cx="7" cy="7" r="3" fill="#facc15"/><circle cx="7" cy="7" r="5.6" fill="none" stroke="#facc15" stroke-width="1.4"/></svg></span>
            <span>มีการปรับปรุง</span><span class="spot-cnt" id="cntAmended">0</span>
          </button>
          <button class="spot-pill" data-spot="needs_review" style="--spot-bg:rgba(251,146,60,0.18);--spot-fg:#fdba74;--spot-bd:rgba(251,146,60,0.52);" title="คลิกเพื่อส่องเฉพาะเอกสารที่ต้องตรวจทานผลกระทบจากกฎหมายแก้ไข (คลื่นเรดาร์สีส้ม)">
            <span class="spot-sym"><svg width="12" height="12" viewBox="0 0 14 14"><circle cx="7" cy="7" r="2.8" fill="#fb923c"/><circle cx="7" cy="7" r="5.7" fill="none" stroke="#fb923c" stroke-width="1.4" opacity="0.75"/></svg></span>
            <span>ต้องตรวจ</span><span class="spot-cnt" id="cntReview">0</span>
          </button>
          <button class="spot-pill" data-spot="guides" style="--spot-bg:rgba(192,132,252,0.16);--spot-fg:#d8b4fe;--spot-bd:rgba(192,132,252,0.45);" title="คลิกเพื่อส่องเฉพาะบทวิเคราะห์และคู่มือปฏิบัติ (ดาว 4 แฉก)">
            <span class="spot-sym"><svg width="12" height="12" viewBox="0 0 14 14"><path d="M7 1 8.6 5.4 13 7 8.6 8.6 7 13 5.4 8.6 1 7 5.4 5.4Z" fill="#c084fc"/></svg></span>
            <span>คู่มือ</span><span class="spot-cnt" id="cntGuides">0</span>
          </button>
          <span class="spot-sep" id="appealsSep"></span>
          <button class="spot-pill" id="toggleAppealsPill" data-layer="appeals" style="--spot-bg:rgba(244,114,182,0.18);--spot-fg:#f9a8d4;--spot-bd:rgba(244,114,182,0.50);" title="เปิด/ปิดชั้นคำวินิจฉัยอุทธรณ์รายคดี (ค่าเริ่มต้นซ่อนไว้เพื่อให้สมองกฎหมายหลักอ่านง่าย)">
            <span class="spot-sym"><svg width="12" height="12" viewBox="0 0 14 14"><circle cx="7" cy="7" r="2.8" fill="#f472b6"/><circle cx="7" cy="7" r="5.6" fill="none" stroke="#f472b6" stroke-width="1.2" opacity="0.85"/></svg></span>
            <span>คดีอุทธรณ์</span><span class="spot-cnt" id="cntAppeals">0</span>
          </button>
          <button class="spot-pill" id="toggleConsultPill" data-layer="consultations" style="--spot-bg:rgba(6,182,212,0.18);--spot-fg:#67e8f9;--spot-bd:rgba(6,182,212,0.50);" title="เปิด/ปิดชั้นข้อหารือ กวจ. (ค่าเริ่มต้นซ่อนไว้เพื่อให้สมองกฎหมายหลักอ่านง่าย — ค้นหาเจอผ่าน ⌘K)">
            <span class="spot-sym"><svg width="12" height="12" viewBox="0 0 14 14"><circle cx="7" cy="7" r="2.8" fill="#06b6d4"/><circle cx="7" cy="7" r="5.6" fill="none" stroke="#06b6d4" stroke-width="1.2" opacity="0.85"/></svg></span>
            <span>ข้อหารือ กวจ.</span><span class="spot-cnt" id="cntConsult">0</span>
          </button>
        </div>

        <div class="dock" role="toolbar" aria-label="Brain viewport controls">
          <button class="dock-btn active" id="toggle3D" title="สลับโหมด 3D WebGL / 2D">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2 3 7v10l9 5 9-5V7l-9-5Z"/><path d="M12 22V12M12 12 3 7M12 12l9-5"/></svg>
            <span>3D</span>
          </button>
          <button class="dock-btn active" id="toggleOrbit" title="หมุนอัตโนมัติ (Space)">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><path d="M21 3v6h-6"/></svg>
            <span>หมุน</span>
          </button>
          <button class="dock-btn" id="resetView" title="รีเซ็ตมุมกล้อง (R)">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/></svg>
            <span>รีเซ็ต</span>
          </button>

          <div class="dock-sep"></div>

          <button class="dock-btn active" id="toggleHubs" title="แสดง/ซ่อน Topic Hubs">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><circle cx="19" cy="5" r="2"/><circle cx="5" cy="19" r="2"/><path d="m14.2 9.8 3.2-3.2M9.8 14.2l-3.2 3.2"/></svg>
            <span>Hubs</span>
          </button>
          <button class="dock-btn" id="toggleDeepXray" title="สแกนสมองย่อย: แตกนิวรอนรายมาตราและรายข้อครบทุกไซแนปส์ (กด X)">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M2 15c6.667-6 13.333 0 20-6"/><path d="M9 22c1.798-1.998 2.518-3.995 2.807-5.993"/><path d="M15 2c-1.798 1.998-2.518 3.995-2.807 5.993"/><path d="m17 6-2.5-2.5"/><path d="m14 8-1-1"/><path d="m7 18 2.5 2.5"/><path d="m3.5 14.5.5.5"/><path d="m20 9 .5.5"/><path d="m6.5 12.5 1 1"/><path d="m16.5 10.5 1 1"/><path d="m10 16 1.5 1.5"/></svg>
            <span>Deep X-Ray</span>
          </button>
          <button class="dock-btn active" id="togglePulses" title="แสงสัญญาณประสาทวิ่งตามไซแนปส์">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/></svg>
            <span>สัญญาณ</span>
          </button>
          <button class="dock-btn active" id="toggleLabels" title="แสดง/ซ่อนป้ายชื่อบนกราฟ (กด L)">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 7V4h16v3M9 20h6M12 4v16"/></svg>
            <span>ป้ายชื่อ</span>
          </button>
          <button class="dock-btn" id="toggleInactive" title="แสดง/ซ่อนเอกสารที่ยกเลิกหรือถูกแทนที่">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="m9 9 6 6M15 9l-6 6"/></svg>
            <span>ยกเลิก</span>
          </button>

          <div class="dock-sep"></div>

          <button class="dock-btn" id="toggleLocal" title="โฟกัสเฉพาะเพื่อนบ้าน 2 ระดับของนิวรอนที่เลือก">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/></svg>
            <span>Local</span>
          </button>
          <button class="dock-btn" id="toggleLegend" title="คำอธิบายสีและเส้น">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 16v-4M12 8h.01"/></svg>
          </button>
          <button class="dock-btn" id="toggleZen" title="ซ่อนเมนูทั้งหมดเพื่อชมสมองเต็มจอ (กด H หรือดับเบิลคลิกพื้นที่ว่าง)">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7"/></svg>
          </button>
        </div>
      </div>

      <!-- Alt Views -->
      <section class="alt-view" id="view-chains"><div class="alt-inner" id="chainsInner"></div></section>
      <section class="alt-view" id="view-catalog"><div class="alt-inner" id="catalogInner"></div></section>
      <section class="alt-view" id="view-changelog"><div class="alt-inner" id="changelogInner"></div></section>
    </main>

    <!-- LEFT SIDEBAR DRAWER -->
    <aside class="drawer sidebar" id="leftSidebar" aria-label="Document explorer">
      <div class="drawer-head">
        <div class="drawer-title">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 6h16M4 12h16M4 18h10"/></svg>
          <span>สารบัญและตัวกรอง</span>
        </div>
        <button class="drawer-close" id="closeLeft" title="ซ่อนแถบซ้าย">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="m15 18-6-6 6-6"/></svg>
        </button>
      </div>

      <div class="filter-pane">
        <div class="search-wrap">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
          <input type="text" class="search-input" id="searchBox" placeholder="กรองชื่อเรื่อง, เลข ว, มาตรา..." />
        </div>
        <div class="status-seg" id="statusFilters">
          <button class="seg-chip active" data-status="active_only">ใช้งาน</button>
          <button class="seg-chip" data-status="amended">ปรับปรุง</button>
          <button class="seg-chip" data-status="needs_review">ต้องตรวจ</button>
          <button class="seg-chip" data-status="inactive">ยกเลิก</button>
          <button class="seg-chip" data-status="all">ทั้งหมด</button>
        </div>
        <div class="select-grid">
          <select class="ctrl" id="typeFilter"><option value="">ทุกประเภท</option></select>
          <select class="ctrl" id="yearFilter"><option value="">ทุกปี พ.ศ.</option></select>
          <select class="ctrl ctrl-full" id="topicFilter"><option value="">ทุกหัวข้อกฎหมาย (18 Hubs)</option></select>
        </div>
      </div>

      <div class="list-meta-bar">
        <span id="listCountLabel">0 รายการ</span>
        <span class="mono" id="listSortLabel">เรียงตามลำดับกฎหมาย</span>
      </div>
      <div class="doc-list" id="docList"></div>
    </aside>

    <!-- RIGHT INSPECTOR DRAWER -->
    <aside class="drawer inspector collapsed" id="rightInspector" aria-label="Neuron inspector">
      <div class="drawer-head">
        <div class="drawer-title">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 16v-4M12 8h.01"/></svg>
          <span>รายละเอียดนิวรอน</span>
        </div>
        <button class="drawer-close" id="closeRight" title="ซ่อนแถบขวา">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="m9 18 6-6-6-6"/></svg>
        </button>
      </div>
      <div class="inspector-body" id="inspectorBody">
        <p style="color:var(--muted);margin-top:8px;">คลิกนิวรอนบนสมอง 3D เพื่อดูสาระสำคัญ มาตราอ้างอิง และสายประสาทที่เชื่อมโยง</p>
      </div>
    </aside>

    <!-- EDGE HANDLES -->
    <button class="edge-handle edge-left hidden" id="openLeftEdge" title="เปิดสารบัญและตัวกรอง">
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="m9 18 6-6-6-6"/></svg>
    </button>
    <button class="edge-handle edge-right" id="openRightEdge" title="เปิดรายละเอียดนิวรอน">
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="m15 18-6-6 6-6"/></svg>
    </button>

    <!-- SUBTLE GPU TELEMETRY -->
    <div class="telemetry" id="telemetryBadge">
      <span class="gpu-dot" id="gpuDot"></span>
      <span class="mono" id="telemetryText">WebGL GPU · กำลังเริ่มต้น...</span>
    </div>

    <!-- ZEN RESTORE BUTTON -->
    <button class="restore-ui-btn" id="restoreUiBtn" title="แสดงเมนูทั้งหมด (กด H หรือ Esc)">
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 14h6v6M20 10h-6V4M14 10l7-7M3 21l7-7"/></svg>
      <span>แสดงเมนู (H)</span>
    </button>
  </div>
</div>

<!-- COMMAND PALETTE MODAL (Cmd/Ctrl+K) -->
<div class="modal-backdrop" id="cmdBackdrop">
  <div class="cmd-modal" role="dialog" aria-modal="true" aria-label="Quick search">
    <div class="cmd-input-row">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" style="color:var(--accent)"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
      <input type="text" class="cmd-input" id="cmdInput" placeholder="ค้นหาชื่อกฎหมาย, เลข ว, มาตรา (เช่น มาตรา 56, ค่า K, ป.ป.ช., Factor F)..." autocomplete="off" />
      <span class="kbd">ESC</span>
    </div>
    <div class="cmd-results" id="cmdResults"></div>
    <div class="cmd-footer">
      <span><span class="kbd">↑</span> <span class="kbd">↓</span> เลือก</span>
      <span><span class="kbd">Enter</span> บินไปที่นิวรอน</span>
      <span><span class="kbd">X</span> Deep X-Ray</span>
      <span><span class="kbd">L</span> ป้ายชื่อ</span>
      <span><span class="kbd">H</span> ซ่อนเมนู</span>
    </div>
  </div>
</div>

<!-- FULL-TEXT MARKDOWN READER MODAL -->
<div class="modal-backdrop" id="readerModal">
  <div class="reader-modal" role="dialog" aria-modal="true">
    <div class="modal-head">
      <strong id="modalTitle" style="font-size:14px;line-height:1.35;">เนื้อหาเอกสารฉบับเต็ม</strong>
      <button class="action-btn" id="closeModal">ปิด (Esc)</button>
    </div>
    <div class="modal-body" id="modalBody">กำลังโหลด...</div>
  </div>
</div>

<script id="embedded-graph" type="application/json">__EMBEDDED_GRAPH_JSON__</script>
<script id="embedded-changelog" type="application/json">__EMBEDDED_CHANGELOG_JSON__</script>
<script>
(() => {
  const graphData = JSON.parse(document.getElementById("embedded-graph").textContent || "{}");
  const changelog = JSON.parse(document.getElementById("embedded-changelog").textContent || "[]");
  const nodesMap = graphData.nodes || {};
  const allDocs = Object.values(nodesMap);
  const meta = graphData.meta || {};
  const statusCounts = meta.status_counts || {};

  // ==================== HEADER TELEMETRY ====================
  const activeTotal = (statusCounts.active || 0) + (statusCounts.amended || 0);
  document.getElementById("brandSub").textContent =
    `${activeTotal} ฉบับใช้งาน · ${meta.total_neurons || allDocs.length} นิวรอน · ${(meta.total_synapses || 0).toLocaleString()} ไซแนปส์`;
  document.getElementById("tabChainsCount").textContent =
    ((graphData.chains || {}).amendments || []).length + ((graphData.chains || {}).supersessions || []).length;
  document.getElementById("tabCatalogCount").textContent = allDocs.length;

  // ==================== DRAWER & ZEN UI STATE ====================
  const appRoot = document.getElementById("appRoot");
  const leftSidebar = document.getElementById("leftSidebar");
  const rightInspector = document.getElementById("rightInspector");
  const openLeftEdge = document.getElementById("openLeftEdge");
  const openRightEdge = document.getElementById("openRightEdge");
  const toggleZenBtn = document.getElementById("toggleZen");
  const restoreUiBtn = document.getElementById("restoreUiBtn");
  const legendPopover = document.getElementById("legendPopover");
  const toggleLegendBtn = document.getElementById("toggleLegend");

  let leftOpen = window.innerWidth >= 1180;
  let rightOpen = false;
  let uiHidden = false;
  let legendOpen = false;

  function syncPanelClasses() {
    leftSidebar.classList.toggle("collapsed", !leftOpen || uiHidden);
    rightInspector.classList.toggle("collapsed", !rightOpen || uiHidden);
    openLeftEdge.classList.toggle("hidden", leftOpen || uiHidden);
    openRightEdge.classList.toggle("hidden", rightOpen || uiHidden);
    appRoot.classList.toggle("ui-hidden", uiHidden);
    toggleZenBtn.classList.toggle("active", uiHidden);
    if (uiHidden && legendOpen) {
      legendOpen = false;
      legendPopover.classList.remove("open");
      toggleLegendBtn.classList.remove("active");
    }
  }
  function setLeft(open) { leftOpen = open; if (open) uiHidden = false; syncPanelClasses(); }
  function setRight(open) { rightOpen = open; if (open) uiHidden = false; syncPanelClasses(); }
  function toggleUiHidden() { uiHidden = !uiHidden; syncPanelClasses(); }

  document.getElementById("closeLeft").onclick = () => setLeft(false);
  document.getElementById("closeRight").onclick = () => setRight(false);
  openLeftEdge.onclick = () => setLeft(true);
  openRightEdge.onclick = () => setRight(true);
  toggleZenBtn.onclick = toggleUiHidden;
  restoreUiBtn.onclick = toggleUiHidden;
  toggleLegendBtn.onclick = () => {
    legendOpen = !legendOpen;
    legendPopover.classList.toggle("open", legendOpen);
    toggleLegendBtn.classList.toggle("active", legendOpen);
  };
  syncPanelClasses();

  // ==================== FILTERS SETUP ====================
  const typeSel = document.getElementById("typeFilter");
  const topicSel = document.getElementById("topicFilter");
  const yearSel = document.getElementById("yearFilter");
  [...new Set(allDocs.map(d => d.doc_type))].sort().forEach(t => {
    const o = document.createElement("option"); o.value = t; o.textContent = t; typeSel.appendChild(o);
  });
  Object.keys((graphData.hubs || {}).topics || {}).forEach(t => {
    const o = document.createElement("option"); o.value = t; o.textContent = t; topicSel.appendChild(o);
  });
  [...new Set(allDocs.map(d => d.year_be).filter(Boolean))].sort((a, b) => b - a).forEach(y => {
    const o = document.createElement("option"); o.value = String(y); o.textContent = `พ.ศ. ${y}`; yearSel.appendChild(o);
  });

  let filterStatus = "active_only", filterType = "", filterTopic = "", filterYear = "", searchQuery = "";
  let is3D = true, autoOrbit = true, showHubs = true, deepXray = false, showInactive = false, showAppeals = false, showConsultations = false;
  let showPulses = true, showLabels = true, localOnly = false, selectedId = null;

  function isAppealDoc(n) {
    return !!(n && !n._isHub && n.doc_type === "คำวินิจฉัยอุทธรณ์");
  }
  function isConsultDoc(n) {
    return !!(n && !n._isHub && n.doc_type === "ข้อหารือ กวจ.");
  }
  function hasCriticalWarning(d) {
    return !!(d && !d._isHub && (d.stale_warnings || []).some(w => w.severity === "critical"));
  }
  function isDocVisible(n) {
    if (!n || n._isHub) return true;
    if (!showInactive && (n.status === "cancelled" || n.status === "superseded")) return false;
    if (!showAppeals && isAppealDoc(n)) return false;
    if (!showConsultations && isConsultDoc(n)) return false;
    return true;
  }
  function isNodeVisible(n) {
    if (!n) return false;
    if (n._isMicro) {
      if (!deepXray) return false;
      if (!showInactive && n._activeDocCount === 0) return false;
      return true;
    }
    if (n._isHub) return showHubs;
    return isDocVisible(n);
  }

  function hexToRgb01(hex) {
    const h = hex.replace("#", "");
    const n = parseInt(h, 16);
    return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
  }

  let activeSpotlight = null;
  function hasNeedsReview(d) {
    return !!(d && !d._isHub && d.stale_warnings && d.stale_warnings.length > 0);
  }
  function matchesSpotlight(n) {
    if (!activeSpotlight) return true;
    if (!n || n._isHub) return false;
    if (activeSpotlight === "procurement") {
      return n.doc_type !== "กฎหมายที่เกี่ยวข้อง" && n.doc_type !== "บทวิเคราะห์และคู่มือ" && n.doc_type !== "คำวินิจฉัยอุทธรณ์" && n.doc_type !== "ข้อหารือ กวจ." && n.status !== "cancelled" && n.status !== "superseded";
    }
    if (activeSpotlight === "related") return n.doc_type === "กฎหมายที่เกี่ยวข้อง";
    if (activeSpotlight === "amended") return n.status === "amended";
    if (activeSpotlight === "needs_review") return hasNeedsReview(n);
    if (activeSpotlight === "guides") return n.doc_type === "บทวิเคราะห์และคู่มือ";
    return true;
  }

  // Populate live Spotlight bar counts
  {
    const liveDocs = allDocs.filter(d => d.status === "active" || d.status === "amended");
    const appealsLive = liveDocs.filter(isAppealDoc);
    const consultLive = liveDocs.filter(isConsultDoc);
    document.getElementById("cntProc").textContent = liveDocs.filter(d => d.doc_type !== "กฎหมายที่เกี่ยวข้อง" && d.doc_type !== "บทวิเคราะห์และคู่มือ" && d.doc_type !== "คำวินิจฉัยอุทธรณ์" && d.doc_type !== "ข้อหารือ กวจ.").length;
    document.getElementById("cntRelated").textContent = liveDocs.filter(d => d.doc_type === "กฎหมายที่เกี่ยวข้อง").length;
    document.getElementById("cntAmended").textContent = liveDocs.filter(d => d.status === "amended").length;
    document.getElementById("cntReview").textContent = liveDocs.filter(hasNeedsReview).length;
    document.getElementById("cntGuides").textContent = liveDocs.filter(d => d.doc_type === "บทวิเคราะห์และคู่มือ").length;
    document.getElementById("cntAppeals").textContent = appealsLive.length;
    document.getElementById("cntConsult").textContent = consultLive.length;
    if (appealsLive.length === 0) {
      document.getElementById("toggleAppealsPill").style.display = "none";
    }
    if (consultLive.length === 0) {
      document.getElementById("toggleConsultPill").style.display = "none";
    }
    if (appealsLive.length === 0 && consultLive.length === 0) {
      document.getElementById("appealsSep").style.display = "none";
    }
  }

  function docColor(d) {
    if (d._hubKind === "section") return "#2dd4bf";
    if (d._hubKind === "clause") return "#f472b6";
    if (d._isHub) return "#3b82f6";
    if (d.status === "cancelled" || d.status === "superseded") return "#ef4444";
    if (hasNeedsReview(d)) return "#fb923c"; // Vivid Coral-Orange Warning Beacon (ต้องตรวจ)
    if (d.status === "amended") return "#facc15"; // Bright Solar Gold (มีการปรับปรุง)
    if (d.doc_type === "พ.ร.บ.") return "#38bdf8"; // Sky Cyan (พ.ร.บ. แม่บท)
    if (d.doc_type === "บทวิเคราะห์และคู่มือ") return "#c084fc"; // Orchid (คู่มือวิเคราะห์)
    if (d.doc_type === "กฎหมายที่เกี่ยวข้อง") return "#818cf8"; // Cool Royal Indigo (กฎหมายที่เกี่ยวข้อง)
    if (d.doc_type === "คำวินิจฉัยอุทธรณ์") return "#f472b6"; // Rose-Magenta Case-Law Halo (คำวินิจฉัยอุทธรณ์)
    if (d.doc_type === "ข้อหารือ กวจ.") return "#06b6d4"; // Cyan-Teal Consultation Halo (ข้อหารือ กวจ.)
    return "#22c55e"; // Emerald Green (กฎหมายพัสดุใช้งานปกติ)
  }

  function statusBadgeHtml(st) {
    const map = {
      active: ["b-active", "มีผลบังคับใช้"],
      amended: ["b-amended", "มีแก้ไขเพิ่มเติม"],
      superseded: ["b-superseded", "ถูกแทนที่แล้ว"],
      cancelled: ["b-cancelled", "ยกเลิกแล้ว"],
    };
    const [cls, lbl] = map[st] || ["b-neutral", st];
    return `<span class="badge ${cls}"><span class="dot" style="background:currentColor;width:6px;height:6px;"></span>${lbl}</span>`;
  }

  function matchesFilter(d) {
    if (filterStatus === "active_only" && (d.status === "cancelled" || d.status === "superseded")) return false;
    if (filterStatus === "amended" && d.status !== "amended") return false;
    if (filterStatus === "needs_review" && !hasNeedsReview(d)) return false;
    if (filterStatus === "inactive" && d.status !== "cancelled" && d.status !== "superseded") return false;
    if (filterType && d.doc_type !== filterType) return false;
    if (filterTopic && !(d.topics || []).includes(filterTopic)) return false;
    if (filterYear && String(d.year_be || "") !== filterYear) return false;
    if (searchQuery) {
      const hay = `${d.id} ${d.title} ${d.doc_no} ${d.summary_1line} ${(d.cites_sections || []).join(" ")} ${(d.cites_clauses || []).join(" ")} ${(d.topics || []).join(" ")}`.toLowerCase();
      if (!hay.includes(searchQuery)) return false;
    }
    return true;
  }

  function escapeHtml(s) {
    return String(s || "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  }

  // ==================== BUILD 3D SPHERICAL CONNECTOME MODEL ====================
  let gNodes = [], gEdges = [], gNodeById = {}, pulses = [], microPulses = [], clauseBuckets = {};
  const starfield = [];
  {
    const ga = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < 190; i++) {
      const y = 1 - (i / 189) * 2;
      const r = Math.sqrt(Math.max(0, 1 - y * y));
      const th = ga * i;
      const dist = 560 + (i % 7) * 95;
      starfield.push({
        x: Math.cos(th) * r * dist,
        y: y * dist,
        z: Math.sin(th) * r * dist,
        size: 1.4 + (i % 3) * 0.7,
        alpha: 0.08 + (i % 4) * 0.035,
      });
    }
  }

  function buildGraphModel() {
    gNodes = []; gEdges = []; gNodeById = {}; pulses = []; microPulses = []; clauseBuckets = {};
    const hubNames = Object.keys((graphData.hubs || {}).topics || {});
    const goldenAngle = Math.PI * (3 - Math.sqrt(5));

    hubNames.forEach((topic, idx) => {
      const yNorm = 1 - (idx / Math.max(1, hubNames.length - 1)) * 2;
      const rSlice = Math.sqrt(Math.max(0, 1 - yNorm * yNorm));
      const theta = goldenAngle * idx;
      const R = 210;
      const hn = {
        id: `HUB::${topic}`,
        _isHub: true, _isMicro: false, _hubKind: "topic",
        title: topic, doc_type: "Topic Hub",
        x: Math.cos(theta) * rSlice * R,
        y: yNorm * R * 0.88,
        z: Math.sin(theta) * rSlice * R,
        vx: 0, vy: 0, vz: 0,
        radius: 13, degree: 0,
        _rgb: hexToRgb01("#3b82f6"),
        _p: { sx: 0, sy: 0, z: 0, s: 1 },
      };
      gNodes.push(hn);
      gNodeById[hn.id] = hn;
    });

    const extDocs = allDocs.filter(d => d.doc_type === "กฎหมายที่เกี่ยวข้อง");
    const extIndexMap = new Map(extDocs.map((d, i) => [d.id, i]));
    const consultDocs = allDocs.filter(isConsultDoc);
    const consultIndexMap = new Map(consultDocs.map((d, i) => [d.id, i]));
    const appealDocs = allDocs.filter(isAppealDoc);
    const appealIndexMap = new Map(appealDocs.map((d, i) => [d.id, i]));

    allDocs.forEach((d, idx) => {
      const firstTopic = (d.topics || [])[0];
      const hub = firstTopic ? gNodeById[`HUB::${firstTopic}`] : null;
      const phi = goldenAngle * (idx + 7);
      const cosT = 1 - ((idx % 13) / 12) * 2;
      const sinT = Math.sqrt(Math.max(0, 1 - cosT * cosT));

      let nx, ny, nz;
      if (d.doc_type === "กฎหมายที่เกี่ยวข้อง") {
        // Place External Related Laws on a distinct outer satellite orbit (R = 268) around the procurement brain
        const ei = extIndexMap.get(d.id) || 0;
        const yExt = 1 - (ei / Math.max(1, extDocs.length - 1)) * 2;
        const rExtSlice = Math.sqrt(Math.max(0, 1 - yExt * yExt));
        const thExt = goldenAngle * (ei + 3);
        const R_EXT = 268;
        nx = Math.cos(thExt) * rExtSlice * R_EXT;
        ny = yExt * R_EXT * 0.86;
        nz = Math.sin(thExt) * rExtSlice * R_EXT;
      } else if (d.doc_type === "ข้อหารือ กวจ.") {
        // Place Consultation rulings (ข้อหารือ กวจ.) on dedicated mid-outer orbit (R = 294) when toggled ON
        const ci = consultIndexMap.get(d.id) || 0;
        const yCon = 1 - (ci / Math.max(1, consultDocs.length - 1)) * 2;
        const rConSlice = Math.sqrt(Math.max(0, 1 - yCon * yCon));
        const thCon = goldenAngle * (ci + 11);
        const R_CON = 294;
        nx = Math.cos(thCon) * rConSlice * R_CON;
        ny = yCon * R_CON * 0.85;
        nz = Math.sin(thCon) * rConSlice * R_CON;
      } else if (d.doc_type === "คำวินิจฉัยอุทธรณ์") {
        // Place Appeal Case-Law rulings on the outermost dedicated Case-Law Halo (R = 318) when toggled ON
        const ai = appealIndexMap.get(d.id) || 0;
        const yAp = 1 - (ai / Math.max(1, appealDocs.length - 1)) * 2;
        const rApSlice = Math.sqrt(Math.max(0, 1 - yAp * yAp));
        const thAp = goldenAngle * (ai + 17);
        const R_AP = 318;
        nx = Math.cos(thAp) * rApSlice * R_AP;
        ny = yAp * R_AP * 0.84;
        nz = Math.sin(thAp) * rApSlice * R_AP;
      } else {
        const spread = d.doc_type === "พ.ร.บ." ? 14 : (84 + (idx % 6) * 22);
        const bx = d.doc_type === "พ.ร.บ." ? 0 : (hub ? hub.x : 0);
        const by = d.doc_type === "พ.ร.บ." ? 0 : (hub ? hub.y : 0);
        const bz = d.doc_type === "พ.ร.บ." ? 0 : (hub ? hub.z : 0);
        nx = bx + Math.cos(phi) * sinT * spread;
        ny = by + cosT * spread;
        nz = bz + Math.sin(phi) * sinT * spread;
      }

      const baseRadius = d.doc_type === "พ.ร.บ." ? 16
        : (d.doc_type === "บทวิเคราะห์และคู่มือ" ? 13
        : (d.doc_type === "กฎหมายที่เกี่ยวข้อง" ? 11.2
        : (hasNeedsReview(d) ? 10.5
        : (d.status === "amended" ? 10.5
        : (d.doc_type === "ข้อหารือ กวจ." ? 5.8
        : (d.doc_type === "คำวินิจฉัยอุทธรณ์" ? 5.6
        : (d.doc_type === "ระเบียบ" || d.doc_type === "กฎกระทรวง" || d.doc_type === "คู่มือ" ? 9.8 : 6.2)))))));
      const node = {
        ...d,
        _isHub: false, _isMicro: false, _hubKind: null,
        x: nx, y: ny, z: nz,
        vx: 0, vy: 0, vz: 0,
        radius: baseRadius, degree: 0,
        _rgb: hexToRgb01(docColor(d)),
        _p: { sx: 0, sy: 0, z: 0, s: 1 },
      };
      gNodes.push(node);
      gNodeById[node.id] = node;
    });

    function placeMicroOnShell(docIds, idx, total, shellR) {
      let cx = 0, cy = 0, cz = 0, cnt = 0;
      docIds.forEach(did => {
        const dn = gNodeById[did];
        if (dn) { cx += dn.x; cy += dn.y; cz += dn.z; cnt++; }
      });
      const phi = goldenAngle * (idx + 31);
      const yNorm = 1 - (idx / Math.max(1, total - 1)) * 2;
      const rSlice = Math.sqrt(Math.max(0, 1 - yNorm * yNorm));
      const jx = Math.cos(phi) * rSlice, jy = yNorm, jz = Math.sin(phi) * rSlice;
      if (cnt > 0) {
        cx /= cnt; cy /= cnt; cz /= cnt;
        const mag = Math.hypot(cx, cy, cz) || 1;
        const vx = (cx / mag) * 0.72 + jx * 0.28;
        const vy = (cy / mag) * 0.72 + jy * 0.28;
        const vz = (cz / mag) * 0.72 + jz * 0.28;
        const vm = Math.hypot(vx, vy, vz) || 1;
        return { x: (vx / vm) * shellR, y: (vy / vm) * shellR, z: (vz / vm) * shellR };
      }
      return { x: jx * shellR, y: jy * shellR, z: jz * shellR };
    }

    const secEntries = Object.entries((graphData.hubs || {}).sections || {});
    secEntries.forEach(([secName, bucket], idx) => {
      const activeIds = (bucket.active || []).filter(id => gNodeById[id]);
      const inactiveIds = (bucket.inactive || []).filter(id => gNodeById[id]);
      const allIds = [...activeIds, ...inactiveIds];
      if (!allIds.length) return;
      const shellR = 290 + (idx % 5) * 14;
      const pos = placeMicroOnShell(allIds, idx, secEntries.length, shellR);
      const sn = {
        id: `SEC::${secName}`,
        _isHub: true, _isMicro: true, _hubKind: "section",
        _shellR: shellR, _docIds: allIds, _activeDocCount: activeIds.length,
        title: secName, doc_type: "มาตรา (Section)",
        x: pos.x, y: pos.y, z: pos.z, vx: 0, vy: 0, vz: 0,
        radius: Math.min(8.5, 3.2 + Math.sqrt(allIds.length) * 0.9),
        degree: 0, _rgb: hexToRgb01("#2dd4bf"),
        _p: { sx: 0, sy: 0, z: 0, s: 1 },
      };
      gNodes.push(sn);
      gNodeById[sn.id] = sn;
    });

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
      const shellR = 328 + (idx % 4) * 12;
      const pos = placeMicroOnShell(allIds, idx, clauseEntries.length, shellR);
      const cn = {
        id: `CL::${clName}`,
        _isHub: true, _isMicro: true, _hubKind: "clause",
        _shellR: shellR, _docIds: allIds, _activeDocCount: bucket.active.length,
        title: clName, doc_type: "ข้อระเบียบ (Clause)",
        x: pos.x, y: pos.y, z: pos.z, vx: 0, vy: 0, vz: 0,
        radius: Math.min(7.8, 2.9 + Math.sqrt(allIds.length) * 0.85),
        degree: 0, _rgb: hexToRgb01("#f472b6"),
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
          edge, t: Math.random(),
          speed: kind === "supersedes" ? 0.0065 : (kind === "amends" ? 0.0052 : 0.0034),
        });
      } else if (isMicroEdge) {
        microEdgeIdx++;
        if (microEdgeIdx % 9 === 0) {
          microPulses.push({
            edge, t: Math.random(),
            speed: kind === "section" ? 0.0044 : 0.0050,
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
      if (n._isHub) n.radius = Math.min(18, 9.5 + Math.sqrt(n.degree) * 1.65);
      else if (n.degree > 4) n.radius = Math.min(16.5, n.radius + Math.sqrt(n.degree - 4) * 0.45);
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

  // ==================== WEBGL 1.0 GPU ENGINE (+ AUTO 2D FALLBACK) ====================
  const glCanvas = document.getElementById("glCanvas");
  const overlayCanvas = document.getElementById("overlayCanvas");
  const octx = overlayCanvas.getContext("2d");
  const gl = glCanvas.getContext("webgl", { alpha: true, antialias: true, powerPreference: "high-performance" })
    || glCanvas.getContext("experimental-webgl", { alpha: true, antialias: true });
  const fallbackCtx = gl ? null : glCanvas.getContext("2d");
  const useWebGL = !!gl;

  const gpuDot = document.getElementById("gpuDot");
  const telemetryText = document.getElementById("telemetryText");
  if (!useWebGL) gpuDot.classList.add("fallback");

  // GLSL Shader Compiler Helpers
  let lineProg = null, orbProg = null, pulseProg = null;
  let lineBuf = null, orbBuf = null, pulseBuf = null;
  let lineLoc = {}, orbLoc = {}, pulseLoc = {};

  function compileShader(type, src) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      console.error("GLSL error:", gl.getShaderInfoLog(sh));
      return null;
    }
    return sh;
  }
  function createProgram(vsSrc, fsSrc) {
    const vs = compileShader(gl.VERTEX_SHADER, vsSrc);
    const fs = compileShader(gl.FRAGMENT_SHADER, fsSrc);
    if (!vs || !fs) return null;
    const p = gl.createProgram();
    gl.attachShader(p, vs);
    gl.attachShader(p, fs);
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
      console.error("Program link error:", gl.getProgramInfoLog(p));
      return null;
    }
    return p;
  }

  if (useWebGL) {
    // 1. Curved Synaptic Filaments Shader (screen-space NDC directly from projected 3D Bezier points)
    lineProg = createProgram(
      `attribute vec2 a_pos;
       attribute vec4 a_color;
       varying vec4 v_color;
       void main() {
         gl_Position = vec4(a_pos, 0.0, 1.0);
         v_color = a_color;
       }`,
      `precision mediump float;
       varying vec4 v_color;
       void main() {
         gl_FragColor = v_color;
       }`
    );
    lineLoc = {
      pos: gl.getAttribLocation(lineProg, "a_pos"),
      color: gl.getAttribLocation(lineProg, "a_color"),
    };
    lineBuf = gl.createBuffer();

    // 2. Volumetric Ray-Shaded 3D Neuron Orb Shader
    //    state: 0=procurement, 1=hover/sel, 2=hub, 3=star, 4=related-law(dashed ring), 5=amended(gold ring), 6=needs-review(pulsing radar), 7=guide(diamond flare)
    orbProg = createProgram(
      `attribute vec2 a_pos;
       attribute float a_size;
       attribute vec3 a_color;
       attribute float a_alpha;
       attribute float a_state;
       varying vec3 v_color;
       varying float v_alpha;
       varying float v_state;
       void main() {
         gl_Position = vec4(a_pos, 0.0, 1.0);
         gl_PointSize = a_size;
         v_color = a_color;
         v_alpha = a_alpha;
         v_state = a_state;
       }`,
      `precision mediump float;
       uniform float u_lightMode;
       uniform float u_time;
       varying vec3 v_color;
       varying float v_alpha;
       varying float v_state;
       void main() {
         vec2 p = gl_PointCoord * 2.0 - 1.0;
         float d = length(p);
         if (d > 1.0) discard;

         // State 3: Background depth starfield dust mote
         if (v_state > 2.5 && v_state < 3.5) {
           float soft = exp(-d * d * 5.2);
           gl_FragColor = vec4(v_color, soft * v_alpha);
           return;
         }

         float coreR = 0.42;
         vec3 col = vec3(0.0);
         float alpha = 0.0;

         // Soft volumetric outer corona halo
         float halo = exp(-d * d * 4.5) * (v_state > 0.5 ? 0.62 : 0.34);
         if (u_lightMode > 0.5) halo *= 0.25;
         col += v_color * halo;
         alpha = max(alpha, halo * v_alpha);

         // Ray-shaded 3D Glass/Plasma Sphere inside coreR
         if (d < coreR) {
           vec2 sp = p / coreR;
           float r2 = dot(sp, sp);
           float nz = sqrt(max(0.0, 1.0 - r2));
           vec3 N = vec3(sp.x, -sp.y, nz);
           vec3 L = normalize(vec3(-0.45, 0.58, 0.68));
           vec3 V = vec3(0.0, 0.0, 1.0);
           vec3 H = normalize(L + V);

           float diff = max(dot(N, L), 0.0);
           float spec = pow(max(dot(N, H), 0.0), 28.0);
           float fresnel = pow(1.0 - nz, 2.2);

           vec3 base = v_color * (0.44 + 0.66 * diff);
           vec3 rim = mix(v_color, vec3(1.0), 0.55) * fresnel * (u_lightMode > 0.5 ? 0.35 : 0.85);
           vec3 sphereCol = base + rim + vec3(1.0) * spec * 0.82;

           float edgeAA = smoothstep(coreR, coreR - 0.055, d);
           col = mix(col, sphereCol, edgeAA);
           alpha = max(alpha, edgeAA * v_alpha);
         }

         // State 1: Selected / Hovered bright crisp focus ring
         if (v_state > 0.5 && v_state < 1.5) {
           float pulseR = 0.72 + 0.04 * sin(u_time * 3.8);
           float ring = exp(-pow((d - pulseR) * 20.0, 2.0));
           vec3 ringCol = u_lightMode > 0.5 ? vec3(0.04, 0.45, 0.84) : vec3(0.92, 0.98, 1.0);
           col = mix(col, ringCol, ring * 0.95);
           alpha = max(alpha, ring * 0.95 * v_alpha);
         }

         // State 4: กฎหมายที่เกี่ยวข้อง — Crisp Rotating Dashed Orbital Ring
         if (v_state > 3.5 && v_state < 4.5) {
           float ang = atan(p.y, p.x) + u_time * 0.55;
           float dash = smoothstep(0.0, 0.25, sin(ang * 10.0));
           float ring = exp(-pow((d - 0.68) * 22.0, 2.0)) * dash;
           vec3 ringCol = u_lightMode > 0.5 ? vec3(0.26, 0.22, 0.80) : vec3(0.65, 0.70, 1.0);
           col = mix(col, ringCol, ring * 0.90);
           alpha = max(alpha, ring * 0.90 * v_alpha);
         }

         // State 5: มีการปรับปรุง (Amended) — Solid Crisp Solar-Gold Outer Ring
         if (v_state > 4.5 && v_state < 5.5) {
           float ring = exp(-pow((d - 0.66) * 21.0, 2.0));
           vec3 ringCol = u_lightMode > 0.5 ? vec3(0.75, 0.52, 0.02) : vec3(1.0, 0.88, 0.30);
           col = mix(col, ringCol, ring * 0.92);
           alpha = max(alpha, ring * 0.92 * v_alpha);
         }

         // State 6: ต้องตรวจทาน (Needs Review) — Expanding Animated Radar Warning Beacon
         if (v_state > 5.5 && v_state < 6.5) {
           float wave = fract(u_time * 0.65);
           float rWave = 0.48 + wave * 0.48;
           float radar = exp(-pow((d - rWave) * 18.0, 2.0)) * (1.0 - wave);
           float steady = exp(-pow((d - 0.62) * 22.0, 2.0)) * 0.75;
           float totalR = clamp(radar + steady, 0.0, 1.0);
           vec3 warnCol = u_lightMode > 0.5 ? vec3(0.86, 0.32, 0.04) : vec3(1.0, 0.62, 0.26);
           col = mix(col, warnCol, totalR);
           alpha = max(alpha, totalR * v_alpha);
         }

         // State 7: บทวิเคราะห์และคู่มือ (Guides) — 4-Point Diamond Star Flare
         if (v_state > 6.5 && v_state < 7.5) {
           float flare = exp(-abs(p.x) * 14.0 - abs(p.y) * 3.0) + exp(-abs(p.y) * 14.0 - abs(p.x) * 3.0);
           float mask = smoothstep(0.95, 0.40, d);
           float star = clamp(flare * 0.62 * mask, 0.0, 1.0);
           vec3 starCol = u_lightMode > 0.5 ? vec3(0.58, 0.20, 0.88) : vec3(0.86, 0.72, 1.0);
           col = mix(col, starCol, star);
           alpha = max(alpha, star * v_alpha);
         }

         // State 8: คำวินิจฉัยอุทธรณ์ (Appeal Case-Law) — Crisp Thin Rose-Magenta Halo Ring
         if (v_state > 7.5 && v_state < 8.5) {
           float ring = exp(-pow((d - 0.64) * 24.0, 2.0));
           vec3 apCol = u_lightMode > 0.5 ? vec3(0.76, 0.10, 0.40) : vec3(0.98, 0.58, 0.78);
           col = mix(col, apCol, ring * 0.85);
           alpha = max(alpha, ring * 0.85 * v_alpha);
         }

         // State 9: ข้อหารือ กวจ. (Consultation Rulings) — Crisp Thin Cyan-Teal Halo Ring
         if (v_state > 8.5) {
           float ring = exp(-pow((d - 0.64) * 24.0, 2.0));
           vec3 conCol = u_lightMode > 0.5 ? vec3(0.02, 0.52, 0.66) : vec3(0.14, 0.84, 0.94);
           col = mix(col, conCol, ring * 0.86);
           alpha = max(alpha, ring * 0.86 * v_alpha);
         }

         gl_FragColor = vec4(col, clamp(alpha, 0.0, 1.0));
       }`
    );
    orbLoc = {
      pos: gl.getAttribLocation(orbProg, "a_pos"),
      size: gl.getAttribLocation(orbProg, "a_size"),
      color: gl.getAttribLocation(orbProg, "a_color"),
      alpha: gl.getAttribLocation(orbProg, "a_alpha"),
      state: gl.getAttribLocation(orbProg, "a_state"),
      lightMode: gl.getUniformLocation(orbProg, "u_lightMode"),
      time: gl.getUniformLocation(orbProg, "u_time"),
    };
    orbBuf = gl.createBuffer();

    // 3. Bioluminescent Travelling Signal Sparks Shader
    pulseProg = createProgram(
      `attribute vec2 a_pos;
       attribute float a_size;
       attribute vec3 a_color;
       attribute float a_alpha;
       varying vec3 v_color;
       varying float v_alpha;
       void main() {
         gl_Position = vec4(a_pos, 0.0, 1.0);
         gl_PointSize = a_size;
         v_color = a_color;
         v_alpha = a_alpha;
       }`,
      `precision mediump float;
       varying vec3 v_color;
       varying float v_alpha;
       void main() {
         vec2 p = gl_PointCoord * 2.0 - 1.0;
         float d = length(p);
         if (d > 1.0) discard;
         float core = exp(-d * d * 11.0);
         float glow = exp(-d * d * 3.2) * 0.65;
         vec3 col = mix(v_color, vec3(1.0), core * 0.85);
         gl_FragColor = vec4(col, (core + glow) * v_alpha);
       }`
    );
    pulseLoc = {
      pos: gl.getAttribLocation(pulseProg, "a_pos"),
      size: gl.getAttribLocation(pulseProg, "a_size"),
      color: gl.getAttribLocation(pulseProg, "a_color"),
      alpha: gl.getAttribLocation(pulseProg, "a_alpha"),
    };
    pulseBuf = gl.createBuffer();
  }

  // ==================== CAMERA & PHYSICS ====================
  const FOV = 820;
  let cam = { x: 0, y: 0, zoom: 0.94, rotY: 0.36, rotX: 0.16 };
  let targetCam = { x: 0, y: 0, zoom: 0.94, rotY: 0.36, rotX: 0.16 };
  let velRotY = 0, velRotX = 0;
  let draggingNode = null, orbiting = false, panning = false;
  let lastMouse = { x: 0, y: 0 }, hoveredId = null;
  let simEnergy = 1.0, clock = 0;
  let viewW = 1, viewH = 1, viewDpr = 1;

  function resizeCanvas() {
    const rect = glCanvas.getBoundingClientRect();
    viewDpr = Math.min(window.devicePixelRatio || 1, 2);
    viewW = Math.max(1, rect.width);
    viewH = Math.max(1, rect.height);
    glCanvas.width = Math.round(viewW * viewDpr);
    glCanvas.height = Math.round(viewH * viewDpr);
    overlayCanvas.width = Math.round(viewW * viewDpr);
    overlayCanvas.height = Math.round(viewH * viewDpr);
    octx.setTransform(viewDpr, 0, 0, viewDpr, 0, 0);
    if (useWebGL) gl.viewport(0, 0, glCanvas.width, glCanvas.height);
    else if (fallbackCtx) fallbackCtx.setTransform(viewDpr, 0, 0, viewDpr, 0, 0);
  }
  window.addEventListener("resize", resizeCanvas);
  resizeCanvas();

  function projectPoint3D(px, py, pz) {
    const cx = viewW / 2, cy = viewH / 2;
    if (!is3D) {
      return { sx: cx + (px - cam.x) * cam.zoom, sy: cy + (py - cam.y) * cam.zoom, z: 0, s: cam.zoom };
    }
    const cosY = Math.cos(cam.rotY), sinY = Math.sin(cam.rotY);
    const cosX = Math.cos(cam.rotX), sinX = Math.sin(cam.rotX);
    const x1 = px * cosY - pz * sinY;
    const z1 = px * sinY + pz * cosY;
    const y2 = py * cosX - z1 * sinX;
    const z2 = py * sinX + z1 * cosX;
    const persp = FOV / Math.max(120, FOV + z2 + 240);
    const s = persp * cam.zoom;
    return { sx: cx + (x1 - cam.x) * s, sy: cy + (y2 - cam.y) * s, z: z2, s };
  }

  function stepPhysics() {
    if (simEnergy < 0.015) return;
    const vis = gNodes.filter(n => !n._isMicro && isNodeVisible(n));
    const nLen = vis.length;

    for (let i = 0; i < nLen; i++) {
      const a = vis[i];
      for (let j = i + 1; j < nLen; j++) {
        const b = vis[j];
        let dx = b.x - a.x, dy = b.y - a.y, dz = is3D ? (b.z - a.z) : 0;
        let d2 = dx * dx + dy * dy + dz * dz + 36;
        if (d2 > 22000) continue;
        const rep = (a._isHub && b._isHub ? 2800 : (a._isHub || b._isHub ? 1200 : 480)) / d2;
        const fx = dx * rep, fy = dy * rep, fz = dz * rep;
        a.vx -= fx; a.vy -= fy; a.vz -= fz;
        b.vx += fx; b.vy += fy; b.vz += fz;
      }
    }

    for (const e of gEdges) {
      if (e._isMicro) continue;
      const a = gNodeById[e.source], b = gNodeById[e.target];
      if (!isNodeVisible(a) || !isNodeVisible(b)) continue;
      let dx = b.x - a.x, dy = b.y - a.y, dz = is3D ? (b.z - a.z) : 0;
      const dist = Math.sqrt(dx * dx + dy * dy + dz * dz) || 1;
      const ideal = e.kind === "topic" ? 105 : (e.kind === "amends" || e.kind === "supersedes" ? 72 : 120);
      const k = e.kind === "topic" ? 0.0085 : 0.014;
      const f = (dist - ideal) * k;
      const fx = (dx / dist) * f, fy = (dy / dist) * f, fz = (dz / dist) * f;
      a.vx += fx; a.vy += fy; a.vz += fz;
      b.vx -= fx; b.vy -= fy; b.vz -= fz;
    }

    for (const n of vis) {
      if (n === draggingNode) { n.vx = 0; n.vy = 0; n.vz = 0; continue; }
      const pull = n.doc_type === "พ.ร.บ." ? 0.045 : (n._isHub ? 0.004 : 0.0028);
      n.vx -= n.x * pull; n.vy -= n.y * pull;
      if (is3D) {
        n.vz -= n.z * pull;
        if (n._isHub) {
          const r = Math.hypot(n.x, n.y, n.z) || 1;
          const dr = (210 - r) * 0.012;
          n.vx += (n.x / r) * dr; n.vy += (n.y / r) * dr; n.vz += (n.z / r) * dr;
        } else if (n.doc_type === "กฎหมายที่เกี่ยวข้อง") {
          const r = Math.hypot(n.x, n.y, n.z) || 1;
          const dr = (268 - r) * 0.018;
          n.vx += (n.x / r) * dr; n.vy += (n.y / r) * dr; n.vz += (n.z / r) * dr;
        } else if (n.doc_type === "คำวินิจฉัยอุทธรณ์") {
          const r = Math.hypot(n.x, n.y, n.z) || 1;
          const dr = (318 - r) * 0.022;
          n.vx += (n.x / r) * dr; n.vy += (n.y / r) * dr; n.vz += (n.z / r) * dr;
        }
      } else {
        n.vz -= n.z * 0.12;
      }
      n.vx *= 0.82; n.vy *= 0.82; n.vz *= 0.82;
      n.x += n.vx * simEnergy; n.y += n.vy * simEnergy; n.z += n.vz * simEnergy;
    }
    simEnergy *= 0.992;
  }

  // Reusable TypedArrays for zero-GC 60 FPS GPU streaming
  let lineVerts = new Float32Array(60000 * 6);
  let orbVerts = new Float32Array(2000 * 8);
  let pulseVerts = new Float32Array(4000 * 7);

  function ensureLineCap(floatsNeeded) {
    if (floatsNeeded > lineVerts.length) {
      const next = new Float32Array(Math.max(floatsNeeded, lineVerts.length * 2));
      next.set(lineVerts);
      lineVerts = next;
    }
  }
  function ensureOrbCap(floatsNeeded) {
    if (floatsNeeded > orbVerts.length) {
      const next = new Float32Array(Math.max(floatsNeeded, orbVerts.length * 2));
      next.set(orbVerts);
      orbVerts = next;
    }
  }
  function ensurePulseCap(floatsNeeded) {
    if (floatsNeeded > pulseVerts.length) {
      const next = new Float32Array(Math.max(floatsNeeded, pulseVerts.length * 2));
      next.set(pulseVerts);
      pulseVerts = next;
    }
  }

  function screenQuadCP(pa, pb, sign) {
    const mx = (pa.sx + pb.sx) * 0.5, my = (pa.sy + pb.sy) * 0.5;
    const dx = pb.sx - pa.sx, dy = pb.sy - pa.sy;
    const dist = Math.hypot(dx, dy) || 1;
    const bend = Math.min(26, dist * 0.11) * sign;
    return { x: mx - (dy / dist) * bend, y: my + (dx / dist) * bend };
  }
  function quadAt(pa, cp, pb, t) {
    const u = 1 - t;
    return {
      x: u * u * pa.sx + 2 * u * t * cp.x + t * t * pb.sx,
      y: u * u * pa.sy + 2 * u * t * cp.y + t * t * pb.sy,
    };
  }
  function toNdcX(sx) { return (sx / viewW) * 2 - 1; }
  function toNdcY(sy) { return 1 - (sy / viewH) * 2; }

  // FPS counter for subtle telemetry
  let fpsFrames = 0, fpsLast = performance.now(), currentFps = 60, lastTelemetryUpdate = 0;

  function updateTelemetry(visDocsCount, liveEdgesCount) {
    const now = performance.now();
    fpsFrames++;
    if (now - fpsLast >= 700) {
      currentFps = Math.round((fpsFrames * 1000) / (now - fpsLast));
      fpsFrames = 0;
      fpsLast = now;
    }
    if (now - lastTelemetryUpdate > 350) {
      lastTelemetryUpdate = now;
      const engine = useWebGL ? "WebGL GPU" : "2D Fallback";
      const xrayTag = deepXray ? " · Deep X-Ray" : "";
      const appealTag = showAppeals ? " · คดีอุทธรณ์" : "";
      telemetryText.textContent =
        `${engine}${xrayTag}${appealTag} · ${visDocsCount} นิวรอน · ${liveEdgesCount.toLocaleString()} ไซแนปส์ · ${currentFps} fps`;
    }
  }

  // ==================== MAIN 60 FPS RENDER LOOP ====================
  function draw() {
    clock += 0.016;
    stepPhysics();

    // Smooth camera interpolation + organic auto-orbit
    if (is3D && autoOrbit && !orbiting && !draggingNode) {
      targetCam.rotY += 0.0022;
    }
    if (!orbiting) {
      targetCam.rotY += velRotY;
      targetCam.rotX = Math.max(-1.35, Math.min(1.35, targetCam.rotX + velRotX));
      velRotY *= 0.91;
      velRotX *= 0.91;
    }
    cam.x += (targetCam.x - cam.x) * 0.14;
    cam.y += (targetCam.y - cam.y) * 0.14;
    cam.zoom += (targetCam.zoom - cam.zoom) * 0.14;
    cam.rotY += (targetCam.rotY - cam.rotY) * 0.14;
    cam.rotX += (targetCam.rotX - cam.rotX) * 0.14;

    const isLight = document.body.classList.contains("light");
    const focusCenter = hoveredId || selectedId;
    const neighborhood = (localOnly && selectedId) ? getNeighborhood(selectedId, 2) : null;

    const visibleNodes = [];
    for (const n of gNodes) {
      if (!isNodeVisible(n)) continue;
      if (neighborhood && !neighborhood.has(n.id)) continue;
      n._p = projectPoint3D(n.x, n.y, n.z);
      visibleNodes.push(n);
    }
    // Depth sort back-to-front so foreground orbs & labels naturally occlude distant ones
    visibleNodes.sort((a, b) => b._p.z - a._p.z);

    // Build edge & pulse geometry
    let lineFloatIdx = 0;
    let liveEdgesCount = 0;
    const SEGS_FOCUSED = 7, SEGS_NORMAL = 4, SEGS_MICRO = 2;

    for (const e of gEdges) {
      if (e._isMicro && !deepXray) continue;
      const a = gNodeById[e.source], b = gNodeById[e.target];
      if (!isNodeVisible(a) || !isNodeVisible(b)) continue;
      if (neighborhood && (!neighborhood.has(e.source) || !neighborhood.has(e.target))) continue;
      liveEdgesCount++;

      const pa = a._p, pb = b._p;
      const isFocused = focusCenter && (e.source === focusCenter || e.target === focusCenter);
      const isSpotEdge = activeSpotlight && (matchesSpotlight(a) || matchesSpotlight(b));
      const depthAvg = (pa.z + pb.z) * 0.5;
      const depthFade = is3D ? Math.max(0.20, Math.min(1.0, (440 - depthAvg) / 680)) : 1.0;

      let r = 0.22, g = 0.74, bl = 0.97, alpha = 0.20;
      if (e.kind === "amends") { r = 0.98; g = 0.80; bl = 0.08; alpha = (isFocused || isSpotEdge) ? 0.95 : 0.52; }
      else if (e.kind === "supersedes") { r = 0.94; g = 0.27; bl = 0.27; alpha = (isFocused || isSpotEdge) ? 0.95 : 0.56; }
      else if (e.kind === "section") { r = 0.18; g = 0.83; bl = 0.75; alpha = isFocused ? 0.85 : (focusCenter ? 0.03 : 0.12); }
      else if (e.kind === "clause") { r = 0.96; g = 0.45; bl = 0.71; alpha = isFocused ? 0.85 : (focusCenter ? 0.025 : 0.10); }
      else if (e.kind === "topic") {
        r = isLight ? 0.35 : 0.42; g = isLight ? 0.48 : 0.58; bl = isLight ? 0.70 : 0.82;
        alpha = isFocused ? 0.65 : (focusCenter ? 0.035 : (deepXray ? 0.055 : 0.13));
      } else {
        r = isLight ? 0.08 : 0.28; g = isLight ? 0.52 : 0.74; bl = isLight ? 0.84 : 0.98;
        alpha = (isFocused || isSpotEdge) ? 0.88 : (focusCenter ? 0.045 : (deepXray ? 0.10 : 0.24));
      }
      if (activeSpotlight && !isSpotEdge && !isFocused) alpha *= 0.12;
      alpha *= depthFade;
      if (alpha < 0.014) continue;

      const segs = isFocused ? SEGS_FOCUSED : (e._isMicro ? SEGS_MICRO : SEGS_NORMAL);
      ensureLineCap(lineFloatIdx + segs * 2 * 6);
      const cp = screenQuadCP(pa, pb, e.curveSign);

      let prevX = toNdcX(pa.sx), prevY = toNdcY(pa.sy);
      for (let s = 1; s <= segs; s++) {
        const pt = quadAt(pa, cp, pb, s / segs);
        const nx = toNdcX(pt.x), ny = toNdcY(pt.y);
        lineVerts[lineFloatIdx++] = prevX;
        lineVerts[lineFloatIdx++] = prevY;
        lineVerts[lineFloatIdx++] = r;
        lineVerts[lineFloatIdx++] = g;
        lineVerts[lineFloatIdx++] = bl;
        lineVerts[lineFloatIdx++] = alpha;
        lineVerts[lineFloatIdx++] = nx;
        lineVerts[lineFloatIdx++] = ny;
        lineVerts[lineFloatIdx++] = r;
        lineVerts[lineFloatIdx++] = g;
        lineVerts[lineFloatIdx++] = bl;
        lineVerts[lineFloatIdx++] = alpha;
        prevX = nx; prevY = ny;
      }
    }

    // Build Orb Vertex Buffer (starfield + depth-sorted neurons)
    let orbFloatIdx = 0;
    if (is3D && !isLight) {
      ensureOrbCap((starfield.length + visibleNodes.length + 16) * 8);
      for (const st of starfield) {
        const sp = projectPoint3D(st.x, st.y, st.z);
        if (sp.sx < -20 || sp.sx > viewW + 20 || sp.sy < -20 || sp.sy > viewH + 20) continue;
        orbVerts[orbFloatIdx++] = toNdcX(sp.sx);
        orbVerts[orbFloatIdx++] = toNdcY(sp.sy);
        orbVerts[orbFloatIdx++] = st.size * viewDpr * Math.max(0.5, sp.s);
        orbVerts[orbFloatIdx++] = 0.65;
        orbVerts[orbFloatIdx++] = 0.80;
        orbVerts[orbFloatIdx++] = 0.98;
        orbVerts[orbFloatIdx++] = st.alpha;
        orbVerts[orbFloatIdx++] = 3.0; // star state
      }
    } else {
      ensureOrbCap((visibleNodes.length + 16) * 8);
    }

    for (const n of visibleNodes) {
      const p = n._p;
      if (p.sx < -60 || p.sx > viewW + 60 || p.sy < -60 || p.sy > viewH + 60) continue;
      const isSel = (n.id === selectedId);
      const isHov = (n.id === hoveredId);
      const isMatch = !n._isHub && matchesFilter(n);
      const isSpotHit = activeSpotlight ? matchesSpotlight(n) : true;
      const dimmedByFilter = (!n._isHub && (searchQuery || filterType || filterTopic || filterYear) && !isMatch);
      const dimmedBySpot = (activeSpotlight && !isSpotHit && !isSel && !isHov);

      let alpha = dimmedBySpot ? 0.09 : (dimmedByFilter ? 0.14 : (is3D ? Math.max(0.36, Math.min(1.0, (470 - p.z) / 560)) : 1.0));
      if (activeSpotlight && isSpotHit) alpha = 1.0;

      if (focusCenter && !isSel && !isHov && !neighborhood && !activeSpotlight) {
        let isNeighbor = false;
        if (!n._isHub && nodesMap[focusCenter]) {
          const fc = nodesMap[focusCenter];
          if ((fc.related || []).includes(n.id) || (fc.amends || []).includes(n.id) ||
              (fc.amended_by || []).includes(n.id) || (fc.supersedes || []).includes(n.id) ||
              (fc.superseded_by || []).includes(n.id)) isNeighbor = true;
        }
        if (isNeighbor) alpha = Math.max(alpha, 0.96);
      }

      const spotBoost = (activeSpotlight && isSpotHit) ? 1.24 : 1.0;
      const breathe = (isSel || isHov) ? (1.16 + 0.05 * Math.sin(clock * 4)) : spotBoost;
      const rPx = Math.max(n._isMicro ? 2.6 : 3.6, n.radius * p.s * breathe);
      // PointSize covers core + orbital ring/radar wave (core occupies 0.42 of radius)
      const ptSize = Math.min(120, (rPx / 0.42) * 2.0) * viewDpr;

      let stateVal = 0.0;
      if (isSel || isHov) stateVal = 1.0;
      else if (n._isHub) stateVal = 2.0;
      else if (hasNeedsReview(n)) stateVal = 6.0;
      else if (n.status === "amended") stateVal = 5.0;
      else if (n.doc_type === "กฎหมายที่เกี่ยวข้อง") stateVal = 4.0;
      else if (n.doc_type === "บทวิเคราะห์และคู่มือ") stateVal = 7.0;
      else if (n.doc_type === "คำวินิจฉัยอุทธรณ์") stateVal = 8.0;
      else if (n.doc_type === "ข้อหารือ กวจ.") stateVal = 9.0;

      orbVerts[orbFloatIdx++] = toNdcX(p.sx);
      orbVerts[orbFloatIdx++] = toNdcY(p.sy);
      orbVerts[orbFloatIdx++] = ptSize;
      orbVerts[orbFloatIdx++] = n._rgb[0];
      orbVerts[orbFloatIdx++] = n._rgb[1];
      orbVerts[orbFloatIdx++] = n._rgb[2];
      orbVerts[orbFloatIdx++] = alpha;
      orbVerts[orbFloatIdx++] = stateVal;
    }

    // Build Bioluminescent Pulse Sparks Buffer
    let pulseFloatIdx = 0;
    if (showPulses) {
      const pulseLists = deepXray ? [pulses, microPulses] : [pulses];
      for (const list of pulseLists) {
        for (const pl of list) {
          pl.t = (pl.t + pl.speed) % 1;
          const e = pl.edge;
          const a = gNodeById[e.source], b = gNodeById[e.target];
          if (!isNodeVisible(a) || !isNodeVisible(b)) continue;
          if (neighborhood && (!neighborhood.has(e.source) || !neighborhood.has(e.target))) continue;

          const pa = a._p, pb = b._p;
          const cp = screenQuadCP(pa, pb, e.curveSign);
          let r = 0.42, g = 0.85, bl = 1.0;
          if (e.kind === "amends") { r = 1.0; g = 0.82; bl = 0.25; }
          else if (e.kind === "supersedes") { r = 1.0; g = 0.38; bl = 0.38; }
          else if (e.kind === "section") { r = 0.25; g = 0.92; bl = 0.84; }
          else if (e.kind === "clause") { r = 0.98; g = 0.55; bl = 0.78; }

          const isMicro = e._isMicro;
          const baseSz = (isMicro ? 5.5 : 8.5) * viewDpr * Math.max(0.55, Math.min(1.4, (pa.s + pb.s) * 0.5));
          const baseAl = isMicro ? 0.65 : 0.88;
          // 3-step comet trail
          ensurePulseCap(pulseFloatIdx + 3 * 7);
          for (let k = 0; k < 3; k++) {
            const tk = Math.max(0, pl.t - k * 0.018);
            const pt = quadAt(pa, cp, pb, tk);
            const fade = k === 0 ? 1.0 : (k === 1 ? 0.52 : 0.24);
            pulseVerts[pulseFloatIdx++] = toNdcX(pt.x);
            pulseVerts[pulseFloatIdx++] = toNdcY(pt.y);
            pulseVerts[pulseFloatIdx++] = baseSz * (1.0 - k * 0.22);
            pulseVerts[pulseFloatIdx++] = r;
            pulseVerts[pulseFloatIdx++] = g;
            pulseVerts[pulseFloatIdx++] = bl;
            pulseVerts[pulseFloatIdx++] = baseAl * fade;
          }
        }
      }
    }

    // ==================== GPU DRAW CALLS (WEBGL) ====================
    if (useWebGL) {
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.enable(gl.BLEND);

      // Pass 1: Curved 3D Synaptic Filaments (Additive Glow in Dark Mode)
      if (lineFloatIdx > 0) {
        if (isLight) gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
        else gl.blendFunc(gl.SRC_ALPHA, gl.ONE);
        gl.useProgram(lineProg);
        gl.bindBuffer(gl.ARRAY_BUFFER, lineBuf);
        gl.bufferData(gl.ARRAY_BUFFER, lineVerts.subarray(0, lineFloatIdx), gl.DYNAMIC_DRAW);
        const stride = 6 * 4;
        gl.enableVertexAttribArray(lineLoc.pos);
        gl.vertexAttribPointer(lineLoc.pos, 2, gl.FLOAT, false, stride, 0);
        gl.enableVertexAttribArray(lineLoc.color);
        gl.vertexAttribPointer(lineLoc.color, 4, gl.FLOAT, false, stride, 2 * 4);
        gl.drawArrays(gl.LINES, 0, lineFloatIdx / 6);
      }

      // Pass 2: Volumetric Ray-Shaded 3D Neuron Spheres
      if (orbFloatIdx > 0) {
        gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
        gl.useProgram(orbProg);
        gl.uniform1f(orbLoc.lightMode, isLight ? 1.0 : 0.0);
        gl.uniform1f(orbLoc.time, clock);
        gl.bindBuffer(gl.ARRAY_BUFFER, orbBuf);
        gl.bufferData(gl.ARRAY_BUFFER, orbVerts.subarray(0, orbFloatIdx), gl.DYNAMIC_DRAW);
        const stride = 8 * 4;
        gl.enableVertexAttribArray(orbLoc.pos);
        gl.vertexAttribPointer(orbLoc.pos, 2, gl.FLOAT, false, stride, 0);
        gl.enableVertexAttribArray(orbLoc.size);
        gl.vertexAttribPointer(orbLoc.size, 1, gl.FLOAT, false, stride, 2 * 4);
        gl.enableVertexAttribArray(orbLoc.color);
        gl.vertexAttribPointer(orbLoc.color, 3, gl.FLOAT, false, stride, 3 * 4);
        gl.enableVertexAttribArray(orbLoc.alpha);
        gl.vertexAttribPointer(orbLoc.alpha, 1, gl.FLOAT, false, stride, 6 * 4);
        gl.enableVertexAttribArray(orbLoc.state);
        gl.vertexAttribPointer(orbLoc.state, 1, gl.FLOAT, false, stride, 7 * 4);
        gl.drawArrays(gl.POINTS, 0, orbFloatIdx / 8);
      }

      // Pass 3: Additive Plasma Pulses
      if (pulseFloatIdx > 0) {
        if (isLight) gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
        else gl.blendFunc(gl.SRC_ALPHA, gl.ONE);
        gl.useProgram(pulseProg);
        gl.bindBuffer(gl.ARRAY_BUFFER, pulseBuf);
        gl.bufferData(gl.ARRAY_BUFFER, pulseVerts.subarray(0, pulseFloatIdx), gl.DYNAMIC_DRAW);
        const stride = 7 * 4;
        gl.enableVertexAttribArray(pulseLoc.pos);
        gl.vertexAttribPointer(pulseLoc.pos, 2, gl.FLOAT, false, stride, 0);
        gl.enableVertexAttribArray(pulseLoc.size);
        gl.vertexAttribPointer(pulseLoc.size, 1, gl.FLOAT, false, stride, 2 * 4);
        gl.enableVertexAttribArray(pulseLoc.color);
        gl.vertexAttribPointer(pulseLoc.color, 3, gl.FLOAT, false, stride, 3 * 4);
        gl.enableVertexAttribArray(pulseLoc.alpha);
        gl.vertexAttribPointer(pulseLoc.alpha, 1, gl.FLOAT, false, stride, 6 * 4);
        gl.drawArrays(gl.POINTS, 0, pulseFloatIdx / 7);
      }
    } else if (fallbackCtx) {
      // Automatic Canvas 2D Fallback if WebGL unavailable
      fallbackCtx.clearRect(0, 0, viewW, viewH);
      for (let i = 0; i < lineFloatIdx; i += 12) {
        const x1 = (lineVerts[i] + 1) * 0.5 * viewW, y1 = (1 - lineVerts[i + 1]) * 0.5 * viewH;
        const x2 = (lineVerts[i + 6] + 1) * 0.5 * viewW, y2 = (1 - lineVerts[i + 7]) * 0.5 * viewH;
        const r = Math.round(lineVerts[i + 2] * 255), g = Math.round(lineVerts[i + 3] * 255), bl = Math.round(lineVerts[i + 4] * 255);
        fallbackCtx.strokeStyle = `rgba(${r},${g},${bl},${lineVerts[i + 5].toFixed(2)})`;
        fallbackCtx.lineWidth = 1;
        fallbackCtx.beginPath(); fallbackCtx.moveTo(x1, y1); fallbackCtx.lineTo(x2, y2); fallbackCtx.stroke();
      }
      for (const n of visibleNodes) {
        const p = n._p;
        fallbackCtx.fillStyle = docColor(n);
        fallbackCtx.beginPath();
        fallbackCtx.arc(p.sx, p.sy, Math.max(2.5, n.radius * p.s), 0, Math.PI * 2);
        fallbackCtx.fill();
      }
    }

    // ==================== CRISP HIDPI TEXT OVERLAY ====================
    octx.clearRect(0, 0, viewW, viewH);
    if (showLabels) {
      // Prioritize hovered/selected first, then front-to-back, with 6px collision margin so pills never overlap
      const occupied = [];
      const frontFirst = [...visibleNodes].reverse().sort((a, b) => {
        const pa = (a.id === hoveredId ? 2 : (a.id === selectedId ? 1 : 0));
        const pb = (b.id === hoveredId ? 2 : (b.id === selectedId ? 1 : 0));
        return pb - pa;
      });
      const textFill = isLight ? "#0f172a" : "#e8eef7";
      const pillBg = isLight ? "rgba(255,255,255,0.88)" : "rgba(8,13,24,0.82)";
      const pillBorder = isLight ? "rgba(15,23,42,0.14)" : "rgba(148,163,184,0.22)";
      const PAD = 6;

      for (const n of frontFirst) {
        const p = n._p;
        if (p.sx < 24 || p.sx > viewW - 24 || p.sy < 52 || p.sy > viewH - 96) continue;
        const isSel = (n.id === selectedId);
        const isHov = (n.id === hoveredId);
        const isSpotHit = activeSpotlight ? matchesSpotlight(n) : false;
        const isCore = n.doc_type === "พ.ร.บ." || n.doc_type === "บทวิเคราะห์และคู่มือ" || n.doc_type === "ระเบียบ";
        const isTopicHub = n._isHub && !n._isMicro;

        const wantLabel = isSel || isHov
          || (activeSpotlight && isSpotHit)
          || (!activeSpotlight && isTopicHub && p.z < 110)
          || (!activeSpotlight && isCore && p.z < 130)
          || (!activeSpotlight && n._isMicro && deepXray && cam.zoom > 1.08 && p.z < 40 && n.degree >= 6)
          || (!activeSpotlight && !n._isHub && cam.zoom > 1.38 && p.z < 60 && matchesFilter(n));
        if (!wantLabel) continue;

        const rawLbl = n._isHub ? n.title : (n.title.length > 32 ? n.title.slice(0, 32) + "…" : n.title);
        const fontSize = (isSel || isHov || isSpotHit) ? 11.8 : (isTopicHub || isCore ? 11.2 : 10.5);
        octx.font = `${(isSel || isHov || isSpotHit || isTopicHub || isCore) ? "600" : "500"} ${fontSize}px "IBM Plex Sans Thai", "Inter", sans-serif`;
        const tw = octx.measureText(rawLbl).width;
        const rPx = Math.max(3, n.radius * p.s);
        const lx = p.sx;
        const ly = p.sy + rPx + 14;
        const bx = lx - tw * 0.5 - 7, by = ly - fontSize * 0.78 - 3, bw = tw + 14, bh = fontSize + 7;

        if (!isHov) {
          let collides = false;
          for (const ob of occupied) {
            if (bx - PAD < ob.x + ob.w && bx + bw + PAD > ob.x && by - PAD < ob.y + ob.h && by + bh + PAD > ob.y) {
              collides = true; break;
            }
          }
          if (collides) continue;
        }
        occupied.push({ x: bx, y: by, w: bw, h: bh });

        const depthAl = (isSel || isHov || isSpotHit) ? 1.0 : Math.max(0.42, Math.min(0.95, (380 - p.z) / 480));
        octx.save();
        octx.globalAlpha = depthAl;

        if (isSel || isHov || isSpotHit || isTopicHub || isCore) {
          octx.fillStyle = pillBg;
          let bCol = pillBorder;
          if (isSel) bCol = "#38bdf8";
          else if (hasNeedsReview(n)) bCol = "rgba(251,146,60,0.65)";
          else if (n.status === "amended") bCol = "rgba(250,204,21,0.55)";
          else if (n.doc_type === "กฎหมายที่เกี่ยวข้อง") bCol = "rgba(129,140,248,0.55)";
          else if (n.doc_type === "คำวินิจฉัยอุทธรณ์") bCol = "rgba(244,114,182,0.55)";
          octx.strokeStyle = bCol;
          octx.lineWidth = 1;
          const rr = 6;
          octx.beginPath();
          octx.moveTo(bx + rr, by);
          octx.arcTo(bx + bw, by, bx + bw, by + bh, rr);
          octx.arcTo(bx + bw, by + bh, bx, by + bh, rr);
          octx.arcTo(bx, by + bh, bx, by, rr);
          octx.arcTo(bx, by, bx + bw, by, rr);
          octx.closePath();
          octx.fill();
          octx.stroke();
        }

        octx.textAlign = "center";
        octx.textBaseline = "middle";
        octx.fillStyle = isSel ? (isLight ? "#0369a1" : "#7dd3fc") : (n._hubKind === "section" ? "#2dd4bf" : (n._hubKind === "clause" ? "#f472b6" : textFill));
        octx.fillText(rawLbl, lx, by + bh * 0.52);
        octx.restore();
      }
    }

    updateTelemetry(visibleNodes.length, liveEdgesCount);
    requestAnimationFrame(draw);
  }
  requestAnimationFrame(draw);

  // ==================== INTERACTION & HIT-TESTING ====================
  const hoverCard = document.getElementById("hoverCard");
  const hcKicker = document.getElementById("hcKicker");
  const hcTitle = document.getElementById("hcTitle");
  const hcMeta = document.getElementById("hcMeta");

  function hitTest(sx, sy) {
    let best = null, bestZ = Infinity;
    for (const n of gNodes) {
      if (!isNodeVisible(n)) continue;
      const p = n._p;
      const hitR = Math.max(n._isMicro ? 8 : 11, n.radius * p.s + 5);
      if (Math.hypot(sx - p.sx, sy - p.sy) <= hitR && p.z < bestZ) {
        best = n; bestZ = p.z;
      }
    }
    return best;
  }

  function updateHoverCard(hit, mx, my) {
    if (!hit || orbiting || panning || draggingNode) {
      hoverCard.classList.remove("visible");
      return;
    }
    const color = docColor(hit);
    let flagTag = "";
    if (!hit._isHub) {
      if (hasNeedsReview(hit)) flagTag = `<span class="flag-pill flag-review">⚠ ต้องตรวจทาน</span>`;
      else if (hit.status === "amended") flagTag = `<span class="flag-pill flag-amended">◉ มีการปรับปรุง</span>`;
      else if (hit.doc_type === "กฎหมายที่เกี่ยวข้อง") flagTag = `<span class="flag-pill flag-ext">◎ กฎหมายที่เกี่ยวข้อง</span>`;
      else if (hit.doc_type === "คำวินิจฉัยอุทธรณ์") flagTag = `<span class="flag-pill flag-appeal">⚖️ คำวินิจฉัยอุทธรณ์</span>`;
    }
    hcKicker.innerHTML = `<span class="dot" style="background:${color};width:7px;height:7px;"></span><span>${escapeHtml(hit.doc_type)}</span>${hit.year_be ? `<span>· พ.ศ. ${hit.year_be}</span>` : ""}${flagTag}`;
    hcTitle.textContent = hit.title;
    const synCount = hit.degree || 0;
    hcMeta.textContent = hit._isHub
      ? `เชื่อมโยง ${synCount} สายประสาท · คลิกเพื่อดูรายการ`
      : `${hit.doc_no || hit.id} · ${synCount} สายประสาท · คลิกดูรายละเอียด`;

    const pad = 16;
    const cardW = 310, cardH = 92;
    let left = mx + 18, top = my + 16;
    if (left + cardW > viewW - pad) left = mx - cardW - 16;
    if (top + cardH > viewH - pad) top = my - cardH - 12;
    hoverCard.style.left = `${Math.max(pad, left)}px`;
    hoverCard.style.top = `${Math.max(pad, top)}px`;
    hoverCard.classList.add("visible");
  }

  function focusCameraOn(id) {
    const n = gNodeById[id];
    if (!n) return;
    if (is3D) {
      const rXZ = Math.hypot(n.x, n.z);
      if (rXZ > 6) targetCam.rotY = Math.atan2(n.x, n.z);
      const rAll = Math.hypot(n.x, n.y, n.z) || 1;
      targetCam.rotX = Math.max(-1.1, Math.min(1.1, Math.asin(Math.max(-1, Math.min(1, n.y / rAll))) * 0.75));
      targetCam.x = 0; targetCam.y = 0;
      targetCam.zoom = Math.max(cam.zoom, 1.12);
    } else {
      targetCam.x = n.x; targetCam.y = n.y;
      targetCam.zoom = Math.max(cam.zoom, 1.15);
    }
  }

  let pointerDownPos = { x: 0, y: 0 }, pointerMoved = false;
  glCanvas.addEventListener("contextmenu", e => e.preventDefault());

  glCanvas.addEventListener("mousedown", e => {
    const r = glCanvas.getBoundingClientRect();
    const sx = e.clientX - r.left, sy = e.clientY - r.top;
    pointerDownPos = { x: sx, y: sy }; pointerMoved = false;
    lastMouse = { x: e.clientX, y: e.clientY };
    hoverCard.classList.remove("visible");

    const hit = hitTest(sx, sy);
    if (e.button === 2 || e.shiftKey) {
      panning = true;
    } else if (hit && !is3D) {
      draggingNode = hit;
    } else {
      orbiting = is3D;
      panning = !is3D;
      velRotY = 0; velRotX = 0;
    }
  });

  window.addEventListener("mousemove", e => {
    const r = glCanvas.getBoundingClientRect();
    const sx = e.clientX - r.left, sy = e.clientY - r.top;
    if (Math.hypot(sx - pointerDownPos.x, sy - pointerDownPos.y) > 4) pointerMoved = true;

    const dx = e.clientX - lastMouse.x, dy = e.clientY - lastMouse.y;
    lastMouse = { x: e.clientX, y: e.clientY };

    if (draggingNode) {
      draggingNode.x += dx / cam.zoom;
      draggingNode.y += dy / cam.zoom;
      simEnergy = Math.max(simEnergy, 0.25);
    } else if (orbiting) {
      targetCam.rotY += dx * 0.0072;
      targetCam.rotX = Math.max(-1.35, Math.min(1.35, targetCam.rotX + dy * 0.0072));
      velRotY = dx * 0.0012;
      velRotX = dy * 0.0012;
    } else if (panning) {
      targetCam.x -= dx / cam.zoom;
      targetCam.y -= dy / cam.zoom;
    } else if (sx >= 0 && sy >= 0 && sx <= viewW && sy <= viewH) {
      const hit = hitTest(sx, sy);
      hoveredId = hit ? hit.id : null;
      glCanvas.style.cursor = hit ? "pointer" : "grab";
      updateHoverCard(hit, sx, sy);
    } else {
      hoveredId = null;
      hoverCard.classList.remove("visible");
    }
  });

  window.addEventListener("mouseup", e => {
    if (!pointerMoved && e.target === glCanvas) {
      const r = glCanvas.getBoundingClientRect();
      const hit = hitTest(e.clientX - r.left, e.clientY - r.top);
      if (hit) selectNode(hit.id, true, true);
    }
    draggingNode = null; orbiting = false; panning = false;
  });

  glCanvas.addEventListener("dblclick", e => {
    const r = glCanvas.getBoundingClientRect();
    const hit = hitTest(e.clientX - r.left, e.clientY - r.top);
    if (!hit) toggleUiHidden();
  });

  glCanvas.addEventListener("wheel", e => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.12 : 0.89;
    targetCam.zoom = Math.max(0.32, Math.min(3.8, targetCam.zoom * factor));
  }, { passive: false });

  // Touch Orbit + Pinch Zoom
  let touchStartDist = 0, touchStartZoom = 1, lastTouch = null;
  glCanvas.addEventListener("touchstart", e => {
    if (e.touches.length === 1) {
      lastTouch = { x: e.touches[0].clientX, y: e.touches[0].clientY };
      orbiting = is3D; panning = !is3D;
    } else if (e.touches.length === 2) {
      orbiting = false; panning = false;
      touchStartDist = Math.hypot(e.touches[0].clientX - e.touches[1].clientX, e.touches[0].clientY - e.touches[1].clientY);
      touchStartZoom = targetCam.zoom;
    }
  }, { passive: true });
  glCanvas.addEventListener("touchmove", e => {
    if (e.touches.length === 1 && lastTouch) {
      const dx = e.touches[0].clientX - lastTouch.x, dy = e.touches[0].clientY - lastTouch.y;
      lastTouch = { x: e.touches[0].clientX, y: e.touches[0].clientY };
      if (is3D) {
        targetCam.rotY += dx * 0.008;
        targetCam.rotX = Math.max(-1.35, Math.min(1.35, targetCam.rotX + dy * 0.008));
      } else {
        targetCam.x -= dx / cam.zoom; targetCam.y -= dy / cam.zoom;
      }
    } else if (e.touches.length === 2 && touchStartDist > 0) {
      const dist = Math.hypot(e.touches[0].clientX - e.touches[1].clientX, e.touches[0].clientY - e.touches[1].clientY);
      targetCam.zoom = Math.max(0.32, Math.min(3.8, touchStartZoom * (dist / touchStartDist)));
    }
  }, { passive: true });
  glCanvas.addEventListener("touchend", () => { orbiting = false; panning = false; lastTouch = null; });

  // ==================== DOCK CONTROLS ====================
  const toggle3DBtn = document.getElementById("toggle3D");
  const toggleOrbitBtn = document.getElementById("toggleOrbit");
  const toggleDeepXrayBtn = document.getElementById("toggleDeepXray");
  const toggleInactiveBtn = document.getElementById("toggleInactive");
  const toggleLabelsBtn = document.getElementById("toggleLabels");
  const toggleHubsBtn = document.getElementById("toggleHubs");
  const togglePulsesBtn = document.getElementById("togglePulses");
  const toggleLocalBtn = document.getElementById("toggleLocal");

  function setDeepXray(on) {
    deepXray = !!on;
    toggleDeepXrayBtn.classList.toggle("xray-active", deepXray);
    if (deepXray) {
      targetCam.zoom = Math.min(targetCam.zoom, 0.82);
    }
  }
  function setShowLabels(on) {
    showLabels = !!on;
    toggleLabelsBtn.classList.toggle("active", showLabels);
  }
  function resetCamera() {
    targetCam = { x: 0, y: 0, zoom: deepXray ? 0.80 : 0.94, rotY: 0.36, rotX: 0.16 };
    velRotY = 0; velRotX = 0;
  }

  toggle3DBtn.onclick = () => {
    is3D = !is3D;
    toggle3DBtn.classList.toggle("active", is3D);
    toggle3DBtn.querySelector("span").textContent = is3D ? "3D" : "2D";
    simEnergy = 0.7;
  };
  toggleOrbitBtn.onclick = () => {
    autoOrbit = !autoOrbit;
    toggleOrbitBtn.classList.toggle("active", autoOrbit);
  };
  document.getElementById("resetView").onclick = resetCamera;
  toggleHubsBtn.onclick = () => {
    showHubs = !showHubs;
    toggleHubsBtn.classList.toggle("active", showHubs);
    simEnergy = 0.45;
  };
  toggleDeepXrayBtn.onclick = () => setDeepXray(!deepXray);
  togglePulsesBtn.onclick = () => {
    showPulses = !showPulses;
    togglePulsesBtn.classList.toggle("active", showPulses);
  };
  toggleLabelsBtn.onclick = () => setShowLabels(!showLabels);
  toggleInactiveBtn.onclick = () => {
    showInactive = !showInactive;
    toggleInactiveBtn.classList.toggle("danger-active", showInactive);
    simEnergy = 0.45;
  };
  toggleLocalBtn.onclick = () => {
    localOnly = !localOnly;
    toggleLocalBtn.classList.toggle("active", localOnly);
  };

  // ==================== COMMAND PALETTE (Cmd/Ctrl+K) ====================
  const cmdBackdrop = document.getElementById("cmdBackdrop");
  const cmdInput = document.getElementById("cmdInput");
  const cmdResults = document.getElementById("cmdResults");
  let cmdMatches = [], cmdIndex = 0;

  const cmdCorpus = [
    ...allDocs.map(d => ({
      id: d.id, title: d.title,
      sub: `${d.doc_type}${d.year_be ? ` · พ.ศ. ${d.year_be}` : ""}${d.doc_no ? ` · ${d.doc_no}` : ""}`,
      hay: `${d.id} ${d.title} ${d.doc_no} ${d.summary_1line} ${(d.cites_sections || []).join(" ")} ${(d.topics || []).join(" ")}`.toLowerCase(),
      color: docColor(d),
    })),
    ...Object.keys((graphData.hubs || {}).sections || {}).map(s => ({
      id: `SEC::${s}`, title: s, sub: "Section Micro-Node (Deep X-Ray)",
      hay: `${s} มาตรา section`.toLowerCase(), color: "#2dd4bf",
    })),
    ...Object.keys((graphData.hubs || {}).topics || {}).map(t => ({
      id: `HUB::${t}`, title: t, sub: "Topic Hub",
      hay: `${t} topic hub หัวข้อ`.toLowerCase(), color: "#3b82f6",
    })),
  ];

  function openCmdPalette() {
    cmdBackdrop.classList.add("open");
    cmdInput.value = "";
    renderCmdResults("");
    setTimeout(() => cmdInput.focus(), 10);
  }
  function closeCmdPalette() {
    cmdBackdrop.classList.remove("open");
  }
  function renderCmdResults(q) {
    const term = q.trim().toLowerCase();
    cmdMatches = term
      ? cmdCorpus.filter(x => x.hay.includes(term)).slice(0, 22)
      : cmdCorpus.slice(0, 14);
    cmdIndex = 0;
    cmdResults.innerHTML = cmdMatches.length
      ? cmdMatches.map((m, i) => `
        <div class="cmd-item ${i === 0 ? "active" : ""}" data-cmd-idx="${i}">
          <div class="cmd-item-main">
            <div class="cmd-item-title"><span class="dot" style="background:${m.color};margin-right:7px;"></span>${escapeHtml(m.title)}</div>
            <div class="cmd-item-sub">${escapeHtml(m.sub)}</div>
          </div>
          <span class="mono" style="font-size:10.5px;color:var(--muted);flex-shrink:0;">${escapeHtml(m.id.replace(/^(HUB|SEC)::/, ""))}</span>
        </div>`).join("")
      : `<div style="padding:20px;text-align:center;color:var(--muted);">ไม่พบนิวรอนหรือมาตราที่ตรงกับ "${escapeHtml(q)}"</div>`;

    cmdResults.querySelectorAll(".cmd-item").forEach(el => {
      el.onclick = () => {
        const chosen = cmdMatches[Number(el.dataset.cmdIdx)];
        if (chosen) {
          closeCmdPalette();
          switchTab("graph");
          selectNode(chosen.id, true, true);
        }
      };
    });
  }

  document.getElementById("openCmdPalette").onclick = openCmdPalette;
  cmdBackdrop.onclick = e => { if (e.target === cmdBackdrop) closeCmdPalette(); };
  cmdInput.addEventListener("input", e => renderCmdResults(e.target.value));
  cmdInput.addEventListener("keydown", e => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      cmdIndex = Math.min(cmdMatches.length - 1, cmdIndex + 1);
      syncCmdHighlight();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      cmdIndex = Math.max(0, cmdIndex - 1);
      syncCmdHighlight();
    } else if (e.key === "Enter" && cmdMatches[cmdIndex]) {
      e.preventDefault();
      const chosen = cmdMatches[cmdIndex];
      closeCmdPalette();
      switchTab("graph");
      selectNode(chosen.id, true, true);
    } else if (e.key === "Escape") {
      closeCmdPalette();
    }
  });
  function syncCmdHighlight() {
    cmdResults.querySelectorAll(".cmd-item").forEach((el, i) => {
      el.classList.toggle("active", i === cmdIndex);
      if (i === cmdIndex) el.scrollIntoView({ block: "nearest" });
    });
  }

  // Spotlight Bar interactive click toggles
  const toggleAppealsPill = document.getElementById("toggleAppealsPill");
  function setShowAppeals(on) {
    showAppeals = !!on;
    if (toggleAppealsPill) toggleAppealsPill.classList.toggle("active", showAppeals);
    simEnergy = 0.5;
    if (showAppeals) {
      targetCam.zoom = Math.min(targetCam.zoom, 0.84);
    }
  }
  if (toggleAppealsPill) {
    toggleAppealsPill.addEventListener("click", () => setShowAppeals(!showAppeals));
  }
  const toggleConsultPill = document.getElementById("toggleConsultPill");
  function setShowConsultations(on) {
    showConsultations = !!on;
    if (toggleConsultPill) toggleConsultPill.classList.toggle("active", showConsultations);
    simEnergy = 0.5;
    if (showConsultations) {
      targetCam.zoom = Math.min(targetCam.zoom, 0.84);
    }
  }
  if (toggleConsultPill) {
    toggleConsultPill.addEventListener("click", () => setShowConsultations(!showConsultations));
  }

  function setSpotlight(kind) {
    activeSpotlight = (activeSpotlight === kind) ? null : kind;
    document.querySelectorAll("#spotlightBar .spot-pill[data-spot]").forEach(btn => {
      btn.classList.toggle("active", btn.dataset.spot === activeSpotlight);
    });
    if (activeSpotlight) {
      targetCam.zoom = Math.min(targetCam.zoom, 0.90);
    }
  }
  document.querySelectorAll("#spotlightBar .spot-pill[data-spot]").forEach(btn => {
    btn.addEventListener("click", () => setSpotlight(btn.dataset.spot));
  });

  // Global Keyboard Shortcuts
  window.addEventListener("keydown", e => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      if (cmdBackdrop.classList.contains("open")) closeCmdPalette();
      else openCmdPalette();
      return;
    }
    if (e.key === "Escape") {
      if (cmdBackdrop.classList.contains("open")) { closeCmdPalette(); return; }
      if (document.getElementById("readerModal").classList.contains("open")) {
        document.getElementById("readerModal").classList.remove("open"); return;
      }
      if (activeSpotlight) { setSpotlight(null); return; }
      if (uiHidden) { uiHidden = false; syncPanelClasses(); }
      return;
    }
    const tag = (e.target && e.target.tagName) || "";
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;

    if (e.key === "/") { e.preventDefault(); openCmdPalette(); }
    else if (e.key === "h" || e.key === "H" || e.key === "f" || e.key === "F") toggleUiHidden();
    else if (e.key === "x" || e.key === "X") setDeepXray(!deepXray);
    else if (e.key === "l" || e.key === "L") setShowLabels(!showLabels);
    else if (e.key === "r" || e.key === "R") resetCamera();
    else if (e.key === " ") { e.preventDefault(); autoOrbit = !autoOrbit; toggleOrbitBtn.classList.toggle("active", autoOrbit); }
  });

  // ==================== DOCUMENT LIST & INSPECTOR ====================
  const docTypeOrder = { "พ.ร.บ.": 0, "บทวิเคราะห์และคู่มือ": 1, "ระเบียบ": 2, "กฎกระทรวง": 3, "กฎหมายที่เกี่ยวข้อง": 4, "คู่มือ": 5, "ประกาศ": 6, "หนังสือเวียน": 7, "ข้อหารือ กวจ.": 8, "คำวินิจฉัยอุทธรณ์": 9 };

  function renderDocList() {
    const list = document.getElementById("docList");
    const docs = allDocs.filter(matchesFilter).sort((a, b) => {
      const ta = docTypeOrder[a.doc_type] ?? 10, tb = docTypeOrder[b.doc_type] ?? 10;
      if (ta !== tb) return ta - tb;
      return (b.year_be || 0) - (a.year_be || 0);
    });
    document.getElementById("listCountLabel").textContent = `${docs.length} / ${allDocs.length} เอกสาร`;
    list.innerHTML = docs.map(d => {
      const gn = gNodeById[d.id];
      const deg = gn ? gn.degree : 0;
      const col = docColor(d);
      let badgeHtml = "";
      if (hasCriticalWarning(d)) badgeHtml = `<span class="flag-pill flag-critical">🔴 ฐานกฎหมายยกเลิก</span>`;
      else if (hasNeedsReview(d)) badgeHtml = `<span class="flag-pill flag-review">⚠ ต้องตรวจ</span>`;
      else if (d.status === "amended") badgeHtml = `<span class="flag-pill flag-amended">ปรับปรุง</span>`;
      else if (d.doc_type === "กฎหมายที่เกี่ยวข้อง") badgeHtml = `<span class="flag-pill flag-ext">เกี่ยวเนื่อง</span>`;
      else if (d.doc_type === "ข้อหารือ กวจ.") badgeHtml = `<span class="flag-pill flag-consult">💬 หารือ</span>`;
      else if (d.doc_type === "คำวินิจฉัยอุทธรณ์") badgeHtml = `<span class="flag-pill flag-appeal">⚖️ อุทธรณ์</span>`;
      return `<div class="doc-item ${d.id === selectedId ? "selected" : ""}" data-id="${d.id}" style="--item-color:${col}">
        <div class="doc-item-title">${escapeHtml(d.title)}</div>
        <div class="doc-item-meta">
          <span class="meta-pill">${escapeHtml(d.doc_type)}</span>
          ${badgeHtml}
          ${d.year_be ? `<span class="num">พ.ศ. ${d.year_be}</span>` : ""}
          <span class="mono" style="margin-left:auto;">${deg} syn</span>
        </div>
      </div>`;
    }).join("") || `<div style="padding:20px 12px;text-align:center;color:var(--muted);font-size:12.5px;">ไม่พบเอกสารตามเงื่อนไขที่กรอง</div>`;

    list.querySelectorAll(".doc-item").forEach(el => {
      el.onclick = () => selectNode(el.dataset.id, true, true);
    });
  }

  function selectNode(id, panTo = true, openInspector = true) {
    const targetNode = gNodeById[id];
    if (targetNode && targetNode._isMicro && !deepXray) setDeepXray(true);
    if (targetNode && !targetNode._isHub && (targetNode.status === "cancelled" || targetNode.status === "superseded") && !showInactive) {
      showInactive = true;
      toggleInactiveBtn.classList.add("danger-active");
    }
    if (targetNode && isAppealDoc(targetNode) && !showAppeals) {
      setShowAppeals(true);
    }
    if (targetNode && isConsultDoc(targetNode) && !showConsultations) {
      setShowConsultations(true);
    }
    selectedId = id;
    if (panTo) focusCameraOn(id);
    renderDocList();
    renderInspector(id);
    if (openInspector) setRight(true);
  }

  function linkChips(ids) {
    if (!ids || !ids.length) return "<span style='color:var(--muted)'>—</span>";
    return `<div class="chip-wrap">${ids.map(tid => {
      const t = nodesMap[tid];
      const lbl = t ? `${t.title.slice(0, 44)}${t.title.length > 44 ? "…" : ""}` : tid;
      const col = t ? docColor(t) : "#94a3b8";
      return `<span class="link-chip" data-jump="${tid}"><span class="dot" style="background:${col};width:6px;height:6px;"></span>${escapeHtml(lbl)}</span>`;
    }).join("")}</div>`;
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
        <div class="insp-badges">
          <span class="badge ${isSec ? "b-sec" : "b-clause"}">${isSec ? "Section Micro-Node (มาตรา)" : "Clause Micro-Node (ข้อระเบียบ)"}</span>
        </div>
        <h2>${escapeHtml(label)}</h2>
        <div class="insp-meta-row">
          <span>เชื่อมโยงทั้งหมด <b class="num">${(bucket.active || []).length + (bucket.inactive || []).length}</b> ฉบับ</span>
          <span>ใช้งาน <b class="num">${(bucket.active || []).length}</b></span>
          <span>ยกเลิก <b class="num">${(bucket.inactive || []).length}</b></span>
        </div>
        <div class="action-row">
          <button class="action-btn primary" id="btnFocusLocal">โฟกัสสายประสาทนี้ (Local)</button>
          <button class="action-btn" id="btnSearchMicro">กรองในสารบัญ</button>
        </div>
        <div class="sec-title">เอกสารที่มีผลบังคับใช้ (${(bucket.active || []).length})</div>
        ${linkChips(bucket.active || [])}
        <div class="sec-title">ยกเลิก / ถูกแทนที่ (${(bucket.inactive || []).length})</div>
        ${linkChips(bucket.inactive || [])}
      `;
      panel.querySelector("#btnFocusLocal").onclick = () => {
        localOnly = !localOnly; toggleLocalBtn.classList.toggle("active", localOnly);
      };
      panel.querySelector("#btnSearchMicro").onclick = () => {
        const sb = document.getElementById("searchBox");
        sb.value = label; searchQuery = label.toLowerCase(); setLeft(true); renderDocList();
      };
      bindInspectorJumps(panel);
      return;
    }

    if (node._isHub) {
      const topic = node.title;
      const bucket = ((graphData.hubs || {}).topics || {})[topic] || { active: [], inactive: [] };
      panel.innerHTML = `
        <div class="insp-badges"><span class="badge b-hub">Topic Hub</span></div>
        <h2>${escapeHtml(topic)}</h2>
        <div class="insp-meta-row">
          <span>มีผลบังคับใช้ <b class="num">${bucket.active.length}</b> ฉบับ</span>
          <span>ยกเลิก <b class="num">${bucket.inactive.length}</b> ฉบับ</span>
        </div>
        <div class="action-row">
          <button class="action-btn primary" id="btnFilterThisTopic">กรองเฉพาะหัวข้อนี้</button>
          <button class="action-btn" id="btnFocusLocal">โฟกัส Local Graph</button>
        </div>
        <div class="sec-title">มีผลบังคับใช้ (${bucket.active.length})</div>
        ${linkChips(bucket.active)}
        <div class="sec-title">ยกเลิก / ถูกแทนที่ (${bucket.inactive.length})</div>
        ${linkChips(bucket.inactive)}
      `;
      panel.querySelector("#btnFilterThisTopic").onclick = () => {
        filterTopic = topic; topicSel.value = topic; setLeft(true); renderDocList();
      };
      panel.querySelector("#btnFocusLocal").onclick = () => {
        localOnly = !localOnly; toggleLocalBtn.classList.toggle("active", localOnly);
      };
      bindInspectorJumps(panel);
      return;
    }

    const d = nodesMap[id];
    let banners = "";
    if (d.status === "cancelled" || d.status === "superseded") {
      banners += `<div class="alert-box alert-danger"><b>เอกสารนี้ไม่มีผลบังคับใช้แล้ว</b> (เก็บเนื้อหาเดิมไว้ตรวจสอบสัญญาเก่า)${d.cancelled_reason ? `<br>เหตุผล: ${escapeHtml(d.cancelled_reason)}` : ""}</div>`;
    } else if (d.status === "amended") {
      banners += `<div class="alert-box alert-warning"><b>มีผลบังคับใช้ แต่มีการแก้ไขเพิ่มเติม</b> — โปรดตรวจสอบฉบับแก้ไขใน Timeline ด้านล่าง</div>`;
    }
    if (d.doc_type === "ข้อหารือ กวจ.") {
      banners += `<div class="alert-box" style="background:rgba(6,182,212,0.12);border-color:rgba(6,182,212,0.34);"><b>💬 ข้อหารือ กวจ. — ความเห็นเฉพาะข้อเท็จจริงของเรื่องนั้น</b><br>ไม่ใช่หนังสือเวียนทั่วไป โปรดเทียบเคียงข้อเท็จจริงและกฎหมายปัจจุบันก่อนนำไปอ้างอิง</div>`;
    }
    if ((d.stale_warnings || []).length) {
      const critWarns = d.stale_warnings.filter(w => w.severity === "critical");
      const stdWarns = d.stale_warnings.filter(w => w.severity !== "critical");
      const renderWarnItem = w => {
        const targetId = w.changer_id || w.law_id;
        const targetLabel = w.changer_title || w.law_title || targetId;
        const linkPart = (targetId && nodesMap[targetId])
          ? `<span class="link-chip" data-jump="${escapeHtml(targetId)}">${escapeHtml(targetLabel)}</span>`
          : `<span>${escapeHtml(targetLabel)}</span>`;
        return `<li>${escapeHtml(w.reason)}: ${linkPart}</li>`;
      };
      if (critWarns.length) {
        banners += `<div class="alert-box alert-danger"><b>🔴 เตือนฐานกฎหมาย/หนังสือเวียนที่อ้างอิงถูกยกเลิกหรือสิ้นผลแล้ว (Critical)</b><ul class="clean">${critWarns.map(renderWarnItem).join("")}</ul></div>`;
      }
      if (stdWarns.length) {
        banners += `<div class="alert-box alert-caution"><b>🟡 แจ้งเตือนผลกระทบจากกฎหมายแก้ไขภายหลัง (Needs Review)</b><ul class="clean">${stdWarns.map(renderWarnItem).join("")}</ul></div>`;
      }
    }

    let timelineHtml = "";
    if ((d.amended_by || []).length || (d.superseded_by || []).length) {
      const steps = [`<li><b>พ.ศ. ${d.year_be || "-"} (ฉบับตั้งต้น):</b> ${escapeHtml(d.title)}</li>`];
      (d.amended_by || []).forEach(aid => {
        const am = nodesMap[aid]; if (!am) return;
        const dets = (am.amendment_details || []).length ? `<br><small style="color:var(--muted)">${escapeHtml(am.amendment_details.join(" · "))}</small>` : "";
        steps.push(`<li><b>พ.ศ. ${am.year_be || "-"} (แก้ไข):</b> <span class="link-chip" data-jump="${aid}">${escapeHtml(am.title)}</span>${dets}</li>`);
      });
      (d.superseded_by || []).forEach(sid => {
        const sp = nodesMap[sid]; if (!sp) return;
        steps.push(`<li><b>พ.ศ. ${sp.year_be || "-"} (ยกเลิก/แทนที่):</b> <span class="link-chip" data-jump="${sid}">${escapeHtml(sp.title)}</span></li>`);
      });
      timelineHtml = `<div class="sec-title">ประวัติการแก้ไข / ยกเลิก (Timeline)</div><ol style="padding-left:18px;line-height:1.65;font-size:12.5px;color:var(--text-secondary);">${steps.join("")}</ol>`;
    }

    const secChipsHtml = (d.cites_sections || []).slice(0, 18).map(s => {
      const sid = `SEC::${s}`;
      return gNodeById[sid]
        ? `<span class="link-chip sec-chip" data-jump="${escapeHtml(sid)}">${escapeHtml(s)}</span>`
        : `<span class="badge b-neutral">${escapeHtml(s)}</span>`;
    }).join("");

    const clChipsHtml = (d.cites_clauses || []).filter(c => gNodeById[`CL::${c}`]).slice(0, 14).map(c =>
      `<span class="link-chip cl-chip" data-jump="${escapeHtml(`CL::${c}`)}">${escapeHtml(c)}</span>`
    ).join("");

    panel.innerHTML = `
      <div class="insp-badges">
        ${statusBadgeHtml(d.status)}
        <span class="badge b-neutral">${escapeHtml(d.doc_type)}</span>
        ${d.year_be ? `<span class="badge b-neutral num">พ.ศ. ${d.year_be}</span>` : ""}
      </div>
      <h2>${escapeHtml(d.title)}</h2>
      <div class="insp-meta-row">
        <button class="copy-id mono" id="btnCopyId" title="คลิกคัดลอก Neuron ID">${d.id}</button>
        ${d.doc_no ? `<span>${escapeHtml(d.doc_no)}</span>` : ""}
        <span class="num">${d.pages || 0} หน้า</span>
        ${d.doc_date ? `<span class="mono">${d.doc_date}</span>` : ""}
      </div>
      <div class="action-row">
        <button class="action-btn primary" id="btnReadMd">อ่านเนื้อหาฉบับเต็ม</button>
        <button class="action-btn" id="btnFocusLocal">Local Graph</button>
        ${d.source_url ? `<a class="action-btn" href="${escapeHtml(d.source_url)}" target="_blank" rel="noopener">ต้นฉบับ ↗</a>` : ""}
      </div>
      ${banners}
      ${timelineHtml}
      <div class="sec-title">สรุปสาระสำคัญ</div>
      <p class="summary-lead">${escapeHtml(d.summary_1line || "รอคิววิเคราะห์เชิงลึกในรอบ 07:00 น.")}</p>
      ${(d.key_points || []).length ? `<ul class="clean">${d.key_points.map(k => `<li>${escapeHtml(k)}</li>`).join("")}</ul>` : ""}
      ${(d.amendment_details || []).length ? `<div class="sec-title">ข้อ / มาตราที่แก้ไข</div><ul class="clean">${d.amendment_details.map(k => `<li>${escapeHtml(k)}</li>`).join("")}</ul>` : ""}
      ${(d.practical_notes || []).length ? `<div class="sec-title">ข้อควรระวังหน้างาน</div><ul class="clean">${d.practical_notes.map(k => `<li>${escapeHtml(k)}</li>`).join("")}</ul>` : ""}
      <div class="sec-title">สายประสาทที่เชื่อมโยง (Synapses)</div>
      <div class="syn-group">
        <div class="syn-label">หัวข้อกฎหมาย</div>
        <div class="chip-wrap">${(d.topics || []).map(t => `<span class="link-chip" data-jump="HUB::${escapeHtml(t)}"><span class="dot" style="background:#3b82f6;width:6px;height:6px;"></span>${escapeHtml(t)}</span>`).join("") || "<span style='color:var(--muted)'>—</span>"}</div>
      </div>
      ${secChipsHtml ? `<div class="syn-group"><div class="syn-label">มาตราที่อ้างถึง (คลิกเปิด Deep X-Ray)</div><div class="chip-wrap">${secChipsHtml}</div></div>` : ""}
      ${clChipsHtml ? `<div class="syn-group"><div class="syn-label">ข้อระเบียบร่วม</div><div class="chip-wrap">${clChipsHtml}</div></div>` : ""}
      ${(d.amends || []).length ? `<div class="syn-group"><div class="syn-label">แก้ไขเพิ่มเติมฉบับเดิม</div>${linkChips(d.amends)}</div>` : ""}
      ${(d.amended_by || []).length ? `<div class="syn-group"><div class="syn-label">ถูกแก้ไขโดย</div>${linkChips(d.amended_by)}</div>` : ""}
      ${(d.supersedes || []).length ? `<div class="syn-group"><div class="syn-label">ยกเลิก / แทนที่</div>${linkChips(d.supersedes)}</div>` : ""}
      ${(d.superseded_by || []).length ? `<div class="syn-group"><div class="syn-label">ถูกแทนที่โดย</div>${linkChips(d.superseded_by)}</div>` : ""}
      ${(d.related || []).length ? `<div class="syn-group"><div class="syn-label">เชื่อมโยงที่เกี่ยวข้อง (${d.related.length})</div>${linkChips(d.related)}</div>` : ""}
    `;

    const copyBtn = panel.querySelector("#btnCopyId");
    copyBtn.onclick = () => {
      navigator.clipboard && navigator.clipboard.writeText(d.id).catch(() => {});
      copyBtn.textContent = "คัดลอกแล้ว ✓";
      setTimeout(() => { copyBtn.textContent = d.id; }, 1200);
    };
    panel.querySelector("#btnFocusLocal").onclick = () => {
      localOnly = !localOnly; toggleLocalBtn.classList.toggle("active", localOnly);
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

  // ==================== ALT VIEWS ====================
  function renderChainsTab() {
    const el = document.getElementById("chainsInner");
    const chains = graphData.chains || {};
    const ams = chains.amendments || [];
    const sups = chains.supersessions || [];
    const warns = allDocs.filter(d => (d.stale_warnings || []).length > 0);
    el.innerHTML = `
      <div class="alt-header">
        <div>
          <h2>สายโซ่การแก้ไขและยกเลิกกฎหมาย</h2>
          <div class="alt-sub">${ams.length} สายแก้ไขเพิ่มเติม · ${sups.length} สายยกเลิก/แทนที่ · ${warns.length} เตือนผลกระทบลูกโซ่</div>
        </div>
      </div>
      <div class="alt-section-title">เอกสารที่ควรตรวจทานความทันสมัย (Cascade Warnings · ${warns.length})</div>
      ${warns.length ? warns.map(d => `<div class="chain-card">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;"><span class="badge b-warn">Needs Review</span><span class="link-chip" data-jump="${d.id}">${escapeHtml(d.title)}</span></div>
        <ul class="clean" style="margin-top:8px;">${d.stale_warnings.map(w => `<li>${escapeHtml(w.reason)} → <span class="link-chip" data-jump="${w.changer_id || w.law_id}">${escapeHtml(w.changer_title || w.law_title)}</span></li>`).join("")}</ul>
      </div>`).join("") : "<p style='color:var(--muted)'>ไม่มีเอกสารค้างตรวจทาน</p>"}
      <div class="alt-section-title">สายโซ่การแก้ไขเพิ่มเติม (Amendment Chains · ${ams.length})</div>
      ${ams.map(c => `<div class="chain-card">
        <div><span style="color:var(--muted);font-size:11.5px;margin-right:6px;">ฉบับหลัก</span><span class="link-chip" data-jump="${c.base_id}">${escapeHtml(c.base_title)}</span></div>
        <div style="margin-top:8px;display:flex;align-items:center;gap:6px;flex-wrap:wrap;"><span style="color:var(--muted);font-size:11.5px;">↳ แก้ไขโดย</span>${c.amended_by.map(a => `<span class="link-chip" data-jump="${a.id}">พ.ศ. ${a.year_be || "-"} · ${escapeHtml(a.title)}</span>`).join("")}</div>
      </div>`).join("")}
      <div class="alt-section-title">สายโซ่การยกเลิก / แทนที่ (Supersession Chains · ${sups.length})</div>
      ${sups.map(c => `<div class="chain-card">
        <div><s style="color:var(--muted)"><span class="link-chip" data-jump="${c.old_id}">${escapeHtml(c.old_title)}</span></s></div>
        <div style="margin-top:8px;display:flex;align-items:center;gap:6px;flex-wrap:wrap;"><span style="color:var(--muted);font-size:11.5px;">↳ แทนที่โดย</span>${c.replaced_by.map(r => `<span class="link-chip" data-jump="${r.id}">${escapeHtml(r.title)}</span>`).join("")}</div>
      </div>`).join("")}
    `;
    bindInspectorJumps(el);
  }

  function renderChangelogTab() {
    const el = document.getElementById("changelogInner");
    el.innerHTML = `
      <div class="alt-header">
        <div>
          <h2>บันทึกการเปลี่ยนแปลงสถานะกฎหมาย (Legal Changelog)</h2>
          <div class="alt-sub">ประวัติการตรวจจับกฎหมายใหม่ แก้ไขเพิ่มเติม และยกเลิกอัตโนมัติ</div>
        </div>
      </div>` + (
      changelog.length
        ? `<table class="catalog"><thead><tr><th style="width:110px;">วันที่</th><th style="width:140px;">เหตุการณ์</th><th>เอกสาร</th><th>รายละเอียด</th></tr></thead><tbody>` +
          changelog.map(ev => `<tr data-jump="${ev.neuron_id}"><td class="mono">${escapeHtml(ev.date)}</td><td><span class="badge b-neutral">${escapeHtml(ev.event_type)}</span></td><td><b>${escapeHtml(ev.title || ev.neuron_id)}</b></td><td style="color:var(--text-secondary)">${escapeHtml(ev.detail)}</td></tr>`).join("") +
          `</tbody></table>`
        : `<p style="color:var(--muted)">ยังไม่มีการเปลี่ยนแปลงสถานะกฎหมายเพิ่มเติม</p>`
    );
    bindInspectorJumps(el);
  }

  function renderCatalogTab() {
    const el = document.getElementById("catalogInner");
    const docs = allDocs.filter(matchesFilter).sort((a, b) => (b.year_be || 0) - (a.year_be || 0));
    el.innerHTML = `
      <div class="alt-header">
        <div>
          <h2>สารบัญเอกสารทั้งหมด (${docs.length} ฉบับ)</h2>
          <div class="alt-sub">คลิกที่แถวใดก็ได้เพื่อบินไปยังนิวรอนนั้นบนสมอง 3D WebGL</div>
        </div>
      </div>
      <table class="catalog"><thead><tr><th style="width:130px;">สถานะ</th><th style="width:74px;">พ.ศ.</th><th style="width:140px;">ประเภท</th><th>ชื่อเรื่อง</th><th>สรุปสาระสำคัญ</th></tr></thead><tbody>` +
      docs.map(d => `<tr data-jump="${d.id}"><td>${statusBadgeHtml(d.status)}</td><td class="num">${d.year_be || "-"}</td><td><span class="badge b-neutral">${escapeHtml(d.doc_type)}</span></td><td><b>${escapeHtml(d.title)}</b></td><td style="color:var(--text-secondary)">${escapeHtml(d.summary_1line || "—")}</td></tr>`).join("") +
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

  // ==================== FILTER & THEME EVENTS ====================
  document.getElementById("searchBox").addEventListener("input", e => {
    searchQuery = e.target.value.trim().toLowerCase();
    renderDocList();
    if (document.getElementById("view-catalog").classList.contains("active")) renderCatalogTab();
  });
  document.querySelectorAll("#statusFilters .seg-chip").forEach(ch => {
    ch.addEventListener("click", () => {
      document.querySelectorAll("#statusFilters .seg-chip").forEach(c => c.classList.remove("active"));
      ch.classList.add("active");
      filterStatus = ch.dataset.status;
      if (filterStatus === "inactive" && !showInactive) {
        showInactive = true;
        toggleInactiveBtn.classList.add("danger-active");
        simEnergy = 0.45;
      }
      renderDocList();
      if (document.getElementById("view-catalog").classList.contains("active")) renderCatalogTab();
    });
  });
  typeSel.onchange = () => {
    filterType = typeSel.value;
    if (filterType === "คำวินิจฉัยอุทธรณ์" && !showAppeals) setShowAppeals(true);
    if (filterType === "ข้อหารือ กวจ." && !showConsultations) setShowConsultations(true);
    renderDocList();
  };
  topicSel.onchange = () => { filterTopic = topicSel.value; renderDocList(); };
  yearSel.onchange = () => { filterYear = yearSel.value; renderDocList(); };
  document.getElementById("themeToggle").onclick = () => document.body.classList.toggle("light");

  // Initial state: render document list & pre-populate inspector (kept collapsed until user clicks!)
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
    readme = f"""<p align="center">
  <img src="https://raw.githubusercontent.com/toonsmith1/gprocurement-ocr/main/docs/images/logo.png" alt="KRIANGKRAI Neuro-Link Legal Brain" width="120" />
</p>

<h1 align="center">🧠 gprocurement-brain — 3D WebGL Neuro-Link Legal Brain & Obsidian Vault</h1>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT" /></a>
  <a href="https://toonsmith1.github.io/gprocurement-brain/"><img src="https://img.shields.io/badge/Live%20Demo-3D%20WebGL%20Observatory-00C853.svg" alt="Live 3D Observatory" /></a>
  <a href="https://github.com/toonsmith1/gprocurement-ocr"><img src="https://img.shields.io/badge/Engine%20%26%20MCP-gprocurement--ocr-8A2BE2.svg" alt="Engine & MCP Server" /></a>
</p>

คลังสมองกฎหมายจัดซื้อจัดจ้างภาครัฐของไทย (**พ.ร.บ. พ.ศ. 2560 · กฎกระทรวง · ระเบียบกระทรวงการคลัง · ประกาศคณะกรรมการราคากลาง · หนังสือเวียน กวจ./กรมบัญชีกลาง · คำวินิจฉัยอุทธรณ์ · ข้อหารือ กวจ. · กฎหมายที่เกี่ยวข้อง**) สร้างและอัปเดตอัตโนมัติทุกเช้า 07:00 น. (`Asia/Bangkok`)

## 🔬 เปิดเครื่องสแกนสมอง 3D WebGL ทันที (ไม่ต้องติดตั้งโปรแกรม)
- **3D WebGL Neuro-Link Observatory:** https://toonsmith1.github.io/gprocurement-brain/

## 🎬 ตัวอย่างการสอบถามผ่าน ChatGPT + MCP (`คลังกฎหมายพัสดุ`)
<p align="center">
  <img src="https://raw.githubusercontent.com/toonsmith1/gprocurement-ocr/main/docs/images/chatgpt-mcp-demo.png" alt="ตัวอย่างการสอบถามกฎหมายจัดซื้อจัดจ้างผ่าน ChatGPT เชื่อมต่อ MCP Server" width="760" />
</p>

## 🗂️ เปิดเป็น Obsidian Vault (ไม่ต้องใช้ Google Drive for Desktop)
1. โคลนด้วย Git (`git clone https://github.com/toonsmith1/gprocurement-brain.git`) หรือกด **Code → Download ZIP**
2. เปิดแอป **Obsidian** → **Open folder as vault** → เลือกโฟลเดอร์ `gprocurement-brain`
3. เริ่มจากบุ๊กมาร์ก `00_MOC/BRAIN_MAP.md` หรือกด `Ctrl+G` / `Cmd+G` ดู Graph View (ตั้งค่าสีและ Bookmarks ไว้ให้แล้ว)

## 📘 คู่มือการใช้งาน (ออนไลน์ / Obsidian / เชื่อมต่อ AI ผ่าน MCP)
- **คู่มือการใช้งานสำหรับผู้ใช้งานทั่วไป (เว็บออนไลน์ · Obsidian · เชื่อมต่อ MCP):** [USER_GUIDE.md](https://github.com/toonsmith1/gprocurement-ocr/blob/main/docs/USER_GUIDE.md)
- **เอกสารอ้างอิงทางเทคนิค MCP Server (`gprocurement-legal-brain`):** [toonsmith1/gprocurement-ocr/mcp_server](https://github.com/toonsmith1/gprocurement-ocr/tree/main/mcp_server)

## 📊 สถานะสมองล่าสุด
- **อัปเดตล่าสุด:** `{graph_data.get('built_at', '')}`
- **นิวรอนทั้งหมด:** **{meta.get('total_neurons', 0)}** ฉบับ (🟢 Active: **{sc.get('active', 0)}** · 🟡 Amended: **{sc.get('amended', 0)}** · 🔴 Superseded: **{sc.get('superseded', 0)}** · 🔴 Cancelled: **{sc.get('cancelled', 0)}**)
- **ไซแนปส์รวม:** **{meta.get('total_synapses', 0)}** เส้น · **แจ้งเตือนผลกระทบลูกโซ่:** **{meta.get('needs_review_count', 0)}** ฉบับ

## ⚠️ ข้อจำกัดความรับผิดชอบ (Disclaimer)
คลังข้อมูลนี้จัดทำขึ้นเพื่อช่วยสืบค้นและจัดการความรู้เท่านั้น โปรดตรวจสอบความถูกต้องกับต้นฉบับประกาศในราชกิจจานุเบกษา หรือเอกสารทางการของกรมบัญชีกลาง (`www.gprocurement.go.th`) เสมอ

## 📄 สัญญาอนุญาต (License)
โค้ดหน้าเว็บ โครงสร้างคลัง และสคริปต์ประมวลผลเผยแพร่ภายใต้ **[MIT License](LICENSE)** — Copyright © 2026 Kriangkrai Chawsan (`toonsmith1`)  
*เอกสารกฎหมายและหนังสือเวียนของทางราชการเป็นข้อมูลสาธารณะตาม พ.ร.บ.ลิขสิทธิ์ พ.ศ. 2537 มาตรา 7*
"""
    write_text_atomic(vault_dir / "README.md", readme)
    project_license = Path(__file__).resolve().parent.parent.parent / "LICENSE"
    if project_license.exists():
        write_text_atomic(vault_dir / "LICENSE", project_license.read_text(encoding="utf-8"))
    return index_path
