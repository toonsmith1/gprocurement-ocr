"""Obsidian X-Ray Vault writer for the Neuro-Link Brain.

Generates:
- 00_MOC/BRAIN_MAP.md          (Single Cortex entry point for AI & humans)
- 00_MOC/หัวข้อ/<topic>.md      (Topic Hub Neurons)
- 00_MOC/มาตรา/มาตรา_<N>.md     (Act Section Hub Neurons)
- 00_MOC/CANCELLED_INDEX.md    (Cancelled & Superseded documents table)
- 01_เอกสาร/<category>/*.md     (Memory Neurons — strictly preserves user's ## บันทึกส่วนตัว)
- 99_System/neuro_graph.json   (Machine-readable Neuro-Link graph for AI agents)
- 99_System/BRAIN_HEALTH.md    (Brain diagnostic report)
- .obsidian/graph.json         (Pre-configured X-Ray colors if absent)
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import yaml

from .models import Neuron, write_text_atomic
from .web_scanner import write_web_scanner

USER_NOTES_HEADER = "## บันทึกส่วนตัว (My Notes)"
USER_NOTES_END_MARKER = "<!-- USER_NOTES_END -->"

STATUS_BADGE: Dict[str, str] = {
    "active": "🟢 มีผลบังคับใช้ (Active)",
    "amended": "🟡 มีผลบังคับใช้ — มีฉบับแก้ไขเพิ่มเติม (Amended)",
    "superseded": "🔴 ถูกแทนที่ด้วยฉบับใหม่แล้ว (Superseded)",
    "cancelled": "🔴 ยกเลิกแล้ว (Cancelled)",
}

DEFAULT_OBSIDIAN_GRAPH_CONFIG: Dict[str, Any] = {
    "collapse-filter": False,
    "search": "-tag:#status/cancelled -tag:#status/superseded",
    "showTags": False,
    "showAttachments": False,
    "hideUnresolved": True,
    "showOrphans": True,
    "collapse-color-groups": False,
    "colorGroups": [
        {"query": "path:00_MOC", "color": {"a": 1, "rgb": 2450155}},
        {"query": "tag:#review/needs-check", "color": {"a": 1, "rgb": 16347926}},
        {"query": "tag:#status/superseded OR tag:#status/cancelled", "color": {"a": 1, "rgb": 14431557}},
        {"query": "tag:#type/กฎหมายที่เกี่ยวข้อง", "color": {"a": 1, "rgb": 440020}},
        {"query": "tag:#type/ข้อหารือ กวจ.", "color": {"a": 1, "rgb": 439892}},
        {"query": "tag:#status/amended", "color": {"a": 1, "rgb": 14329120}},
        {"query": "tag:#status/active", "color": {"a": 1, "rgb": 1482068}},
        {"query": "path:99_System/Daily_Digest", "color": {"a": 1, "rgb": 9646826}},
    ],
    "collapse-display": False,
    "showArrow": True,
    "textFadeMultiplier": 0,
    "nodeSizeMultiplier": 1.15,
    "lineSizeMultiplier": 1,
    "collapse-forces": False,
    "centerStrength": 0.45,
    "repelStrength": 14,
    "linkStrength": 0.8,
    "linkDistance": 240,
}

DEFAULT_OBSIDIAN_BOOKMARKS: Dict[str, Any] = {
    "items": [
        {"type": "file", "ctime": 1766448000000, "path": "00_MOC/BRAIN_MAP.md", "title": "🧠 ศูนย์กลางสมอง (BRAIN_MAP)"},
        {"type": "file", "ctime": 1766448000001, "path": "00_MOC/LEGAL_CHANGELOG.md", "title": "📜 ประวัติเปลี่ยนแปลงกฎหมาย"},
        {"type": "file", "ctime": 1766448000002, "path": "00_MOC/CANCELLED_INDEX.md", "title": "🚫 เอกสารยกเลิก / ถูกแทนที่"},
        {"type": "file", "ctime": 1766448000003, "path": "99_System/BRAIN_HEALTH.md", "title": "🩺 สุขภาพสมอง & Cascade Alert"},
        {"type": "folder", "ctime": 1766448000004, "path": "99_System/Daily_Digest", "title": "🗞️ สรุปสมองรายวัน (07:00 น.)"},
        {"type": "file", "ctime": 1766448000005, "path": "00_MOC/OBSIDIAN_XRAY_GUIDE.md", "title": "🔬 คู่มือสแกนสมอง Obsidian"},
    ]
}

DEFAULT_OBSIDIAN_CORE_PLUGINS: Dict[str, bool] = {
    "file-explorer": True,
    "global-search": True,
    "switcher": True,
    "graph": True,
    "backlink": True,
    "outgoing-link": True,
    "tag-pane": True,
    "page-preview": True,
    "outline": True,
    "bookmarks": True,
    "properties": True,
    "canvas": True,
    "word-count": False,
    "daily-notes": False,
}

DEFAULT_OBSIDIAN_APPEARANCE: Dict[str, Any] = {
    "cssTheme": "",
    "enabledCssSnippets": ["neuro-xray"],
    "showViewHeader": True,
}

DEFAULT_OBSIDIAN_APP_CONFIG: Dict[str, Any] = {
    "readableLineLength": False,
    "showFrontmatter": True,
    "propertiesInDocument": "visible",
    "defaultViewMode": "preview",
    "livePreview": True,
    "strictLineBreaks": False,
}

DEFAULT_NEURO_XRAY_CSS: str = """/* Neuro-Link Brain X-Ray Styling for Thai Public Procurement Vault */
body {
  --font-text: "Sarabun", "Noto Sans Thai", "Tahoma", -apple-system, BlinkMacSystemFont, sans-serif;
  --line-height-normal: 1.7;
}

.markdown-preview-view table,
.markdown-rendered table {
  width: 100%;
  font-size: 0.92em;
  border-collapse: collapse;
}

.markdown-preview-view th,
.markdown-rendered th {
  text-align: left;
  background-color: var(--background-secondary);
}

.callout[data-callout="danger"] {
  --callout-color: 220, 38, 38;
  border-left: 4px solid rgb(220, 38, 38);
}

.callout[data-callout="caution"] {
  --callout-color: 249, 115, 22;
  border-left: 4px solid rgb(249, 115, 22);
}

.callout[data-callout="warning"] {
  --callout-color: 234, 179, 8;
  border-left: 4px solid rgb(234, 179, 8);
}

.callout[data-callout="success"] {
  --callout-color: 22, 163, 74;
  border-left: 4px solid rgb(22, 163, 74);
}
"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _extract_existing_user_notes(md_path: Path) -> str:
    """Preserve user's personal notes block if the vault file was already edited in Obsidian."""
    if not md_path.exists():
        return ""
    text = md_path.read_text(encoding="utf-8")
    start_idx = text.find(USER_NOTES_HEADER)
    if start_idx == -1:
        return ""
    after_header = text[start_idx + len(USER_NOTES_HEADER) :]
    end_idx = after_header.find(USER_NOTES_END_MARKER)
    if end_idx != -1:
        block = after_header[:end_idx]
    else:
        # Fallback: stop at next H2 heading
        m = re.search(r"\n##\s+", after_header)
        block = after_header[: m.start()] if m else after_header
    return block.strip()


def _wikilink(note_name: str, alias: str = "") -> str:
    if alias and alias != note_name:
        return f"[[{note_name}|{alias}]]"
    return f"[[{note_name}]]"


def _sec_note_name(section_label: str) -> str:
    # "มาตรา 56" -> "มาตรา_56", "ป.พ.พ. มาตรา 193/30" -> "ป.พ.พ._มาตรา_193-30"
    return section_label.replace("/", "-").replace(" ", "_")


def _escape_md_cell(text: str) -> str:
    return (text or "").replace("\r", " ").replace("\n", " ").replace("|", "\\|").strip()


def _render_memory_neuron(
    neuron: Neuron,
    by_id: Dict[str, Neuron],
    existing_user_notes: str,
    materialized_sections: Optional[Set[str]] = None,
) -> str:
    tags = [
        f"status/{neuron.status}",
        f"type/{neuron.doc_type}",
        f"lang/{neuron.lang}",
        *[f"topic/{t}" for t in neuron.topics],
    ]
    if neuron.stale_warnings:
        tags.append("review/needs-check")
    if neuron.override_applied:
        tags.append("governance/manual-override")

    linked_sections = (
        [s for s in neuron.cites_sections if s in materialized_sections]
        if materialized_sections is not None
        else list(neuron.cites_sections)
    )

    fm: Dict[str, Any] = {
        "id": neuron.id,
        "uuid": neuron.uuid,
        "title": neuron.title,
        "doc_type": neuron.doc_type,
        "category": neuron.category,
        "lang": neuron.lang,
        "status": neuron.status,
        "doc_no": neuron.doc_no,
        "doc_date": neuron.doc_date,
        "effective_date": neuron.effective_date,
        "year_be": neuron.year_be,
        "edition": neuron.edition,
        "pages": neuron.pages,
        "source_url": neuron.source_url,
        "summary_1line": neuron.summary_1line,
        "amendment_details": neuron.amendment_details,
        "needs_review": bool(neuron.stale_warnings),
        "override_applied": neuron.override_applied,
        "topics": [f"[[{t}]]" for t in neuron.topics],
        "cites_sections": [f"[[{_sec_note_name(s)}|{s}]]" for s in linked_sections],
        "amends": [_wikilink(by_id[i].note_name) for i in neuron.amends if i in by_id],
        "amended_by": [_wikilink(by_id[i].note_name) for i in neuron.amended_by if i in by_id],
        "supersedes": [_wikilink(by_id[i].note_name) for i in neuron.supersedes if i in by_id],
        "superseded_by": [_wikilink(by_id[i].note_name) for i in neuron.superseded_by if i in by_id],
        "related": [_wikilink(by_id[i].note_name) for i in neuron.related if i in by_id],
        "tags": tags,
        "ai_enriched": neuron.ai_enriched,
        "ai_model": neuron.ai_model,
    }
    yaml_str = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False, width=1000).strip()

    lines: List[str] = [
        "---",
        yaml_str,
        "---",
        "",
        f"# {neuron.title}",
        "",
        "<!-- AUTO_SYNAPSE_START -->",
    ]

    # Status alert banner
    eff_suffix = f" | มีผลบังคับใช้: `{neuron.effective_date}`" if neuron.effective_date else ""
    if neuron.status in {"cancelled", "superseded"}:
        lines.append("> [!DANGER] เอกสารนี้ไม่มีผลบังคับใช้แล้ว (เก็บเนื้อหาเดิมไว้สำหรับตรวจสอบย้อนหลัง)")
        if neuron.cancelled_reason:
            lines.append(f"> - เหตุผล: {neuron.cancelled_reason}")
        if neuron.superseded_by:
            links = ", ".join(_wikilink(by_id[i].note_name) for i in neuron.superseded_by if i in by_id)
            lines.append(f"> - **ดูฉบับใหม่ที่แทนที่:** {links}")
        if neuron.override_applied:
            lines.append(f"> - **ยืนยันสถานะด้วย Manual Override:** {neuron.override_reason or 'state/legal_overrides.yaml'}")
        lines.append("")
    elif neuron.status == "amended":
        links = ", ".join(_wikilink(by_id[i].note_name) for i in neuron.amended_by if i in by_id)
        lines.append(f"> [!WARNING] เอกสารนี้ยังมีผลบังคับใช้ แต่มีการแก้ไขเพิ่มเติม{eff_suffix}")
        lines.append(f"> - **ต้องอ่านควบคู่กับ:** {links}")
        if neuron.override_applied:
            lines.append(f"> - **หมายเหตุ Override:** {neuron.override_reason or 'state/legal_overrides.yaml'}")
        lines.append("")
    else:
        lines.append(
            f"> [!SUCCESS] สถานะ: {STATUS_BADGE[neuron.status]} | ลงวันที่: `{neuron.doc_date or '-'}`{eff_suffix}"
        )
        if neuron.override_applied:
            lines.append(f"> - **หมายเหตุ Override:** {neuron.override_reason or 'state/legal_overrides.yaml'}")
        lines.append("")

    # Consultation ruling scope caveat (individual factual ruling, not a general circular)
    if neuron.doc_type == "ข้อหารือ กวจ.":
        lines.append(
            "> [!NOTE] ข้อหารือ กวจ. — ความเห็นเฉพาะข้อเท็จจริงของเรื่องนั้น "
            "(ไม่ใช่หนังสือเวียนทั่วไป โปรดเทียบเคียงข้อเท็จจริงและกฎหมายปัจจุบันก่อนนำไปอ้างอิง)"
        )
        lines.append("")

    # Cascade / Stale Impact Warning Banner (critical repealed basis vs amended warning)
    if neuron.stale_warnings:
        crit_warns = [w for w in neuron.stale_warnings if w.get("severity") == "critical"]
        std_warns = [w for w in neuron.stale_warnings if w.get("severity") != "critical"]

        def _fmt_warn_line(w: Dict[str, str]) -> str:
            ch_id = w.get("changer_id", "")
            law_id = w.get("law_id", "")
            ch_link = _wikilink(by_id[ch_id].note_name) if ch_id in by_id else (w.get("changer_title") or "-")
            law_link = _wikilink(by_id[law_id].note_name) if law_id in by_id else (w.get("law_title") or "-")
            if ch_id and ch_id in by_id:
                return f"> - {w.get('reason', 'กฎหมายที่อ้างถึงมีการเปลี่ยนแปลงภายหลัง')}: {law_link} → **ตรวจสอบกับ {ch_link}**"
            return f"> - {w.get('reason', 'กฎหมายที่อ้างถึงถูกยกเลิกแล้ว')}: {law_link}"

        if crit_warns:
            lines.append("> [!DANGER] 🔴 เตือนฐานกฎหมาย/หนังสือเวียนที่อ้างอิงถูกยกเลิกหรือสิ้นผลแล้ว (Critical)")
            for w in crit_warns:
                lines.append(_fmt_warn_line(w))
            lines.append("")
        if std_warns:
            lines.append("> [!CAUTION] 🟡 แจ้งเตือนผลกระทบจากกฎหมายที่แก้ไขภายหลัง (Needs Review)")
            for w in std_warns:
                lines.append(_fmt_warn_line(w))
            lines.append("")

    # Chronological Amendment / Supersession Timeline
    if neuron.amended_by or neuron.superseded_by:
        lines.extend(["## 📜 ประวัติการแก้ไขและยกเลิก (Amendment Timeline)", ""])
        base_yr = f"พ.ศ. {neuron.year_be}" if neuron.year_be else (neuron.doc_date or "ฉบับตั้งต้น")
        lines.append(f"1. **{base_yr} (ฉบับตั้งต้น):** {neuron.title}")
        step = 2
        for aid in neuron.amended_by:
            am = by_id.get(aid)
            if not am:
                continue
            yr = f"พ.ศ. {am.year_be}" if am.year_be else "-"
            ed = f" (ฉบับที่ {am.edition})" if am.edition else ""
            eff = f" | มีผล `{am.effective_date}`" if am.effective_date else ""
            lines.append(f"{step}. **🟡 {yr}{ed} — แก้ไขเพิ่มเติม:** {_wikilink(am.note_name)}{eff}")
            if am.amendment_details:
                for det in am.amendment_details:
                    lines.append(f"   - {det}")
            elif am.summary_1line:
                lines.append(f"   - {am.summary_1line}")
            step += 1
        for sid in neuron.superseded_by:
            sp = by_id.get(sid)
            if not sp:
                continue
            yr = f"พ.ศ. {sp.year_be}" if sp.year_be else "-"
            eff = f" | มีผล `{sp.effective_date}`" if sp.effective_date else ""
            lines.append(f"{step}. **🔴 {yr} — ยกเลิก/แทนที่ทั้งฉบับ:** {_wikilink(sp.note_name)}{eff}")
            if sp.summary_1line:
                lines.append(f"   - {sp.summary_1line}")
            step += 1
        lines.append("")

    # Summary & Key Points
    if neuron.summary_1line:
        lines.extend(["## สรุปสาระสำคัญ", "", f"**สรุป 1 บรรทัด:** {neuron.summary_1line}", ""])
    if neuron.key_points:
        for kp in neuron.key_points:
            lines.append(f"- {kp}")
        lines.append("")
    if neuron.amendment_details:
        lines.extend(["## ✏️ รายการข้อ/มาตราที่แก้ไขเพิ่มเติม", ""])
        for det in neuron.amendment_details:
            lines.append(f"- {det}")
        lines.append("")
    if neuron.practical_notes:
        lines.append("> [!TIP] ข้อควรระวังสำหรับเจ้าหน้าที่พัสดุ")
        for pn in neuron.practical_notes:
            lines.append(f"> - {pn}")
        lines.append("")

    # Typed Synapses Section
    lines.extend(["## ความเชื่อมโยงทางกฎหมาย (Neuro Synapses)", ""])
    lines.append(f"- **จุดศูนย์กลางสมอง:** [[BRAIN_MAP|🧠 แผนที่สมอง (BRAIN_MAP)]]")
    if neuron.topics:
        t_links = ", ".join(_wikilink(t) for t in neuron.topics)
        lines.append(f"- **หัวข้อ (Topics):** {t_links}")
    if linked_sections:
        s_links = ", ".join(_wikilink(_sec_note_name(s), s) for s in linked_sections)
        lines.append(f"- **อาศัยอำนาจ / อ้างถึงมาตรา:** {s_links}")
    if neuron.cites_clauses:
        lines.append(f"- **อ้างถึงข้อระเบียบ:** {', '.join(neuron.cites_clauses)}")
    if neuron.cites_circulars:
        lines.append(f"- **อ้างถึงหนังสือเวียน:** {', '.join(neuron.cites_circulars)}")
    if neuron.amends:
        lines.append(
            "- **แก้ไขเพิ่มเติมฉบับเดิม (Amends):** "
            + ", ".join(_wikilink(by_id[i].note_name) for i in neuron.amends if i in by_id)
        )
    if neuron.amended_by:
        lines.append(
            "- **ถูกแก้ไขเพิ่มเติมโดย (Amended By):** "
            + ", ".join(_wikilink(by_id[i].note_name) for i in neuron.amended_by if i in by_id)
        )
    if neuron.supersedes:
        lines.append(
            "- **ยกเลิก/แทนที่ฉบับเดิม (Supersedes):** "
            + ", ".join(_wikilink(by_id[i].note_name) for i in neuron.supersedes if i in by_id)
        )
    if neuron.superseded_by:
        lines.append(
            "- **ถูกยกเลิก/แทนที่โดย (Superseded By):** "
            + ", ".join(_wikilink(by_id[i].note_name) for i in neuron.superseded_by if i in by_id)
        )
    if neuron.related:
        lines.append(
            "- **เอกสารที่เกี่ยวข้อง / ฉบับแปล (Related):** "
            + ", ".join(_wikilink(by_id[i].note_name) for i in neuron.related if i in by_id)
        )
    if neuron.source_url:
        lines.append(f"- **ลิงก์ PDF ต้นฉบับ:** [เปิดไฟล์จาก gprocurement.go.th]({neuron.source_url})")
    lines.extend(["", "<!-- AUTO_SYNAPSE_END -->", ""])

    # Preserved Personal Notes Section
    lines.append(USER_NOTES_HEADER)
    lines.append("")
    if existing_user_notes:
        lines.append(existing_user_notes)
    else:
        lines.append("_พื้นที่สำหรับจดบันทึกส่วนตัวใน Obsidian (สคริปต์ build_brain.py จะไม่เขียนทับส่วนนี้)_")
    lines.extend(["", USER_NOTES_END_MARKER, ""])

    # Full body markdown (custom analytical guide or Typhoon OCR text)
    if neuron.body_markdown.strip():
        if neuron.doc_type == "บทวิเคราะห์และคู่มือ":
            lines.extend(["## 📖 เนื้อหาบทวิเคราะห์และคู่มือฉบับเต็ม", "", neuron.body_markdown.strip(), ""])
        else:
            lines.extend(["## เนื้อหาฉบับเต็ม (จาก Typhoon OCR)", "", neuron.body_markdown.strip(), ""])

    return "\n".join(lines)


def _render_hub_table_rows(neuron_ids: List[str], by_id: Dict[str, Neuron]) -> List[str]:
    rows = [
        "| สถานะ | ปี พ.ศ. | ประเภท | เอกสาร (Neuron) | สรุป 1 บรรทัด / หมายเหตุ |",
        "|---|---:|---|---|---|",
    ]
    for nid in neuron_ids:
        n = by_id.get(nid)
        if not n:
            continue
        icon = {"active": "🟢 active", "amended": "🟡 amended", "superseded": "🔴 superseded", "cancelled": "🔴 cancelled"}.get(
            n.status, n.status
        )
        yr = str(n.year_be or "-")
        link = _wikilink(n.note_name)
        note = _escape_md_cell(n.summary_1line or n.title)
        if n.amended_by:
            ab = ", ".join(_wikilink(by_id[i].note_name) for i in n.amended_by if i in by_id)
            note += f" *(แก้เพิ่มโดย: {ab})*"
        if n.superseded_by:
            sb = ", ".join(_wikilink(by_id[i].note_name) for i in n.superseded_by if i in by_id)
            note += f" *(แทนที่โดย: {sb})*"
        rows.append(f"| {icon} | {yr} | {n.doc_type} | {link} | {note} |")
    return rows


def _write_topic_hubs(vault_dir: Path, graph_data: Dict[str, Any], by_id: Dict[str, Neuron]) -> int:
    topic_dir = vault_dir / "00_MOC" / "หัวข้อ"
    topic_dir.mkdir(parents=True, exist_ok=True)
    topics = graph_data["hubs"]["topics"]

    for topic, buckets in topics.items():
        active_ids = buckets["active"]
        inactive_ids = buckets["inactive"]
        lines = [
            "---",
            f'id: "HUB-TOPIC-{topic}"',
            'hub_type: "topic"',
            f'topic: "{topic}"',
            f"active_count: {len(active_ids)}",
            f"inactive_count: {len(inactive_ids)}",
            "tags:",
            "  - hub/topic",
            "---",
            "",
            f"# 🧠 หัวข้อ: {topic}",
            "",
            f"กลับไปที่ [[BRAIN_MAP|แผนที่สมอง (BRAIN_MAP)]] | 🟢 มีผลบังคับใช้: **{len(active_ids)}** ฉบับ | 🔴 ยกเลิก/ถูกแทนที่: **{len(inactive_ids)}** ฉบับ",
            "",
            "## 🟢 กฎหมายที่มีผลบังคับใช้ (Active / Amended)",
            "",
        ]
        if active_ids:
            lines.extend(_render_hub_table_rows(active_ids, by_id))
        else:
            lines.append("_ยังไม่มีเอกสารที่มีผลบังคับใช้ในหัวข้อนี้_")
        lines.append("")

        if inactive_ids:
            lines.extend(
                [
                    "## 🔴 เอกสารที่ยกเลิกหรือถูกแทนที่แล้ว (ไม่ควรนำไปใช้อ้างอิง)",
                    "",
                    *_render_hub_table_rows(inactive_ids, by_id),
                    "",
                ]
            )

        write_text_atomic(topic_dir / f"{topic}.md", "\n".join(lines))
    return len(topics)


def _write_section_hubs(vault_dir: Path, graph_data: Dict[str, Any], by_id: Dict[str, Neuron]) -> int:
    sec_dir = vault_dir / "00_MOC" / "มาตรา"
    sec_dir.mkdir(parents=True, exist_ok=True)
    sections = graph_data["hubs"]["sections"]

    for sec_label, buckets in sections.items():
        active_ids = buckets["active"]
        inactive_ids = buckets["inactive"]
        sec_note = _sec_note_name(sec_label)
        lines = [
            "---",
            f'id: "HUB-SEC-{sec_note}"',
            'hub_type: "section"',
            f'section: "{sec_label}"',
            f"active_count: {len(active_ids)}",
            f"inactive_count: {len(inactive_ids)}",
            "tags:",
            "  - hub/section",
            "---",
            "",
            f"# ⚖️ พ.ร.บ.จัดซื้อจัดจ้างฯ พ.ศ. 2560 — {sec_label}",
            "",
            f"กลับไปที่ [[BRAIN_MAP|แผนที่สมอง (BRAIN_MAP)]] | เอกสารที่อ้างถึงมาตรานี้: **{len(active_ids) + len(inactive_ids)}** ฉบับ",
            "",
            "## 🟢 เอกสารที่มีผลบังคับใช้",
            "",
        ]
        if active_ids:
            lines.extend(_render_hub_table_rows(active_ids, by_id))
        else:
            lines.append("_ไม่มีเอกสารที่มีผลบังคับใช้ที่อ้างถึงมาตรานี้_")
        lines.append("")

        if inactive_ids:
            lines.extend(
                [
                    "## 🔴 เอกสารที่ยกเลิกหรือถูกแทนที่แล้ว",
                    "",
                    *_render_hub_table_rows(inactive_ids, by_id),
                    "",
                ]
            )

        write_text_atomic(sec_dir / f"{sec_note}.md", "\n".join(lines))
    return len(sections)


def _write_year_hubs(vault_dir: Path, graph_data: Dict[str, Any], by_id: Dict[str, Neuron]) -> int:
    year_dir = vault_dir / "00_MOC" / "รายปี"
    year_dir.mkdir(parents=True, exist_ok=True)
    years = graph_data["hubs"].get("years", {})

    for yr, buckets in years.items():
        active_ids = buckets["active"]
        inactive_ids = buckets["inactive"]
        lines = [
            "---",
            f'id: "HUB-YEAR-{yr}"',
            'hub_type: "year"',
            f"year_be: {yr}",
            f"active_count: {len(active_ids)}",
            f"inactive_count: {len(inactive_ids)}",
            "tags:",
            "  - hub/year",
            "---",
            "",
            f"# 📅 เอกสารประจำปี พ.ศ. {yr}",
            "",
            f"กลับไปที่ [[BRAIN_MAP|แผนที่สมอง (BRAIN_MAP)]] | 🟢 มีผลบังคับใช้: **{len(active_ids)}** ฉบับ | 🔴 ยกเลิก/แทนที่: **{len(inactive_ids)}** ฉบับ",
            "",
            "## 🟢 เอกสารที่มีผลบังคับใช้",
            "",
        ]
        if active_ids:
            lines.extend(_render_hub_table_rows(active_ids, by_id))
        else:
            lines.append("_ไม่มีเอกสารที่มีผลบังคับใช้ในปีนี้_")
        lines.append("")

        if inactive_ids:
            lines.extend(
                [
                    "## 🔴 เอกสารที่ยกเลิกหรือถูกแทนที่แล้ว",
                    "",
                    *_render_hub_table_rows(inactive_ids, by_id),
                    "",
                ]
            )

        write_text_atomic(year_dir / f"ปี_{yr}.md", "\n".join(lines))
    return len(years)


def _write_brain_map(vault_dir: Path, graph_data: Dict[str, Any], neurons: List[Neuron], by_id: Dict[str, Neuron]) -> None:
    meta = graph_data["meta"]
    sc = meta["status_counts"]
    tc = meta.get("type_counts", {})
    topics = graph_data["hubs"]["topics"]
    sections = graph_data["hubs"]["sections"]
    years = graph_data["hubs"].get("years", {})

    type_summary = " · ".join(f"{k}: **{v}**" for k, v in sorted(tc.items(), key=lambda x: -x[1]))

    lines = [
        "---",
        'id: "CORTEX-BRAIN-MAP"',
        'hub_type: "cortex"',
        f'built_at: "{graph_data["built_at"]}"',
        f'total_neurons: {meta["total_neurons"]}',
        "tags:",
        "  - hub/cortex",
        "---",
        "",
        "# 🧠 BRAIN_MAP — ศูนย์กลางสมองกฎหมายจัดซื้อจัดจ้างภาครัฐ",
        "",
        "> ไฟล์นี้คือ **จุดเข้าหลัก (Hop 1 Entry Point)** สำหรับทั้ง AI (Neuro-Link Traversal) และมนุษย์ (Obsidian X-Ray) — คุมขนาดให้กระชับแม้สมองโตเกิน 1,000 ฉบับ",
        "",
        "## สถานะสมองปัจจุบัน",
        "",
        f"- อัปเดตล่าสุด: `{graph_data['built_at']}`",
        f"- นิวรอนทั้งหมด: **{meta['total_neurons']}** ฉบับ (AI Enriched: **{meta['ai_enriched_count']}**, ไซแนปส์รวม: **{meta['total_synapses']}** เส้น)",
        f"- ประเภทเอกสาร: {type_summary}",
        f"- 🟢 Active: **{sc.get('active', 0)}** | 🟡 Amended: **{sc.get('amended', 0)}** | 🔴 Superseded: **{sc.get('superseded', 0)}** | 🔴 Cancelled: **{sc.get('cancelled', 0)}** | ⚠️ Needs Review: **{meta.get('needs_review_count', 0)}**",
        "- รายงานสุขภาพสมอง: [[BRAIN_HEALTH|🩺 BRAIN_HEALTH]] | ตารางเอกสารยกเลิก: [[CANCELLED_INDEX|🚫 CANCELLED_INDEX]] | บันทึกการเปลี่ยนแปลงกฎหมาย: [[LEGAL_CHANGELOG|📜 LEGAL_CHANGELOG]]",
        "",
        "## 1. แผนที่หัวข้อ (Topic Hubs — จุดเริ่มต้นค้นหาตามประเด็น)",
        "",
        "| หัวข้อ (Topic Hub) | 🟢 ใช้บังคับ | 🔴 ยกเลิก/แทนที่ |",
        "|---|---:|---:|",
    ]

    for topic, buckets in topics.items():
        lines.append(f"| {_wikilink(topic)} | {len(buckets['active'])} | {len(buckets['inactive'])} |")

    lines.extend(["", "## 2. แผนที่รายปี (Year Hubs)", ""])
    yr_chips = [
        f"{_wikilink(f'ปี_{yr}', f'พ.ศ. {yr}')} ({len(b['active'])})"
        for yr, b in years.items()
    ]
    lines.append(" · ".join(yr_chips) if yr_chips else "_ยังไม่มีข้อมูลปี_")

    lines.extend(
        [
            "",
            "## 3. แผนที่มาตรา พ.ร.บ.จัดซื้อจัดจ้างฯ 2560 (Section Hubs)",
            "",
        ]
    )
    sec_chips = [
        f"{_wikilink(_sec_note_name(sec), sec)} ({len(b['active'])})"
        for sec, b in sections.items()
    ]
    lines.append(" · ".join(sec_chips) if sec_chips else "_ยังไม่มีข้อมูลมาตรา_")
    lines.append("")

    # Amendment & Supersession Chains
    amendments = graph_data["chains"]["amendments"]
    supersessions = graph_data["chains"]["supersessions"]

    if amendments:
        lines.extend(["## 4. สายโซ่การแก้ไขเพิ่มเติม (Amendment Chains)", ""])
        for ch in amendments:
            base = by_id[ch["base_id"]]
            amenders = " → ".join(_wikilink(by_id[a["id"]].note_name) for a in ch["amended_by"] if a["id"] in by_id)
            lines.append(f"- **ฉบับหลัก:** {_wikilink(base.note_name)}  \n  ↳ แก้ไขเพิ่มเติมโดย: {amenders}")
        lines.append("")

    if supersessions:
        lines.extend(["## 5. สายโซ่การยกเลิกและแทนที่ (Supersession Chains)", ""])
        for ch in supersessions:
            old_n = by_id[ch["old_id"]]
            replacers = ", ".join(_wikilink(by_id[r["id"]].note_name) for r in ch["replaced_by"] if r["id"] in by_id)
            lines.append(f"- ~~{_wikilink(old_n.note_name)}~~ → **แทนที่โดย:** {replacers}")
        lines.append("")

    # Core Statutory & Regulatory Pillars (compact & always visible at Hop 1)
    core_ids = [
        n.id
        for n in neurons
        if n.status in {"active", "amended"}
        and n.lang == "th"
        and n.doc_type in {"พ.ร.บ.", "ระเบียบ", "กฎกระทรวง"}
    ]
    lines.extend(
        [
            f"## 6. กฎหมายหลักที่มีผลบังคับใช้ (พ.ร.บ. / ระเบียบ / กฎกระทรวง — {len(core_ids)} ฉบับ)",
            "",
        ]
    )
    if core_ids:
        lines.extend(_render_hub_table_rows(core_ids, by_id))
    else:
        lines.append("_ยังไม่มีกฎหมายหลัก_")
    lines.append("")

    # External Related Laws (e.g. ป.พ.พ., พ.ร.บ.วิ.ปกครอง)
    related_law_ids = [
        n.id
        for n in neurons
        if n.status in {"active", "amended"} and n.doc_type == "กฎหมายที่เกี่ยวข้อง"
    ]
    if related_law_ids:
        lines.extend(
            [
                f"## 6.5 กฎหมายที่เกี่ยวข้อง (ป.พ.พ. / กฎหมายข้างเคียง — {len(related_law_ids)} ฉบับ)",
                "",
                *_render_hub_table_rows(related_law_ids, by_id),
                "",
            ]
        )

    # Latest 15 Circulars / Announcements / Other (full lists live in Topic/Year Hubs)
    other_active = [
        n.id
        for n in neurons
        if n.status in {"active", "amended"}
        and n.doc_type not in {"พ.ร.บ.", "ระเบียบ", "กฎกระทรวง", "กฎหมายที่เกี่ยวข้อง", "บทวิเคราะห์และคู่มือ", "คำวินิจฉัยอุทธรณ์", "ข้อหารือ กวจ."}
    ]
    if other_active:
        shown = other_active[:15]
        lines.extend(
            [
                f"## 7. หนังสือเวียน / ประกาศ / คู่มือล่าสุด (แสดง {len(shown)} จาก {len(other_active)} ฉบับ — ดูทั้งหมดในฮับหัวข้อหรือรายปี)",
                "",
                *_render_hub_table_rows(shown, by_id),
                "",
            ]
        )

    # 7.5 Appeal Case-Law Rulings (separated layer so individual cases don't crowd core circulars)
    appeal_ids = [
        n.id
        for n in neurons
        if n.status in {"active", "amended"} and n.doc_type == "คำวินิจฉัยอุทธรณ์"
    ]
    if appeal_ids:
        shown_appeals = appeal_ids[:10]
        lines.extend(
            [
                f"## 7.5 คำวินิจฉัยอุทธรณ์ (Case Law — แสดงล่าสุด {len(shown_appeals)} จาก {len(appeal_ids)} คดี)",
                "",
                "> ⚖️ **ชั้นคดีอุทธรณ์ (แยกจากกฎหมายหลัก):** คำวินิจฉัยคณะกรรมการพิจารณาอุทธรณ์ฯ เชื่อมโยงอัตโนมัติตามประเด็น (`TOR`, `ล็อกสเปค`, `พิจารณาผล`, `ว 214`, `ว 78`, `ว 56`) และสรุปภาพรวมไว้ในหมวดบทวิเคราะห์ด้านล่าง",
                "",
                *_render_hub_table_rows(shown_appeals, by_id),
                "",
            ]
        )

    # 7.6 Consultation Rulings (ข้อหารือ กวจ. — separated layer with Auto-Staleness Radar)
    consult_ids = [
        n.id
        for n in neurons
        if n.status in {"active", "amended"} and n.doc_type == "ข้อหารือ กวจ."
    ]
    if consult_ids:
        shown_consults = consult_ids[:10]
        lines.extend(
            [
                f"## 7.6 ข้อหารือ กวจ. (Consultation Rulings — แสดงล่าสุด {len(shown_consults)} จาก {len(consult_ids)} เรื่อง)",
                "",
                "> 💬 **ชั้นข้อหารือ กวจ. (ความเห็นเฉพาะข้อเท็จจริง):** เชื่อมโยงอัตโนมัติเข้ากับกฎหมายหลัก/หนังสือเวียน/คู่มือ พร้อม Auto-Staleness Radar ตรวจจับ 🔴 ฐานกฎหมายที่ยกเลิก (รวม 2535/โควิด) และ 🟡 กฎหมายที่แก้ไขภายหลัง",
                "",
                *_render_hub_table_rows(shown_consults, by_id),
                "",
            ]
        )

    # 8. Practical Guides & Analytical Briefs
    guide_ids = [
        n.id
        for n in neurons
        if n.status in {"active", "amended"} and n.doc_type == "บทวิเคราะห์และคู่มือ"
    ]
    if guide_ids:
        lines.extend(
            [
                f"## 8. คู่มือและบทวิเคราะห์เชิงปฏิบัติการ (Practical Guides & Analysis — {len(guide_ids)} เรื่อง)",
                "",
                "> 💡 **คู่มือและบทวิเคราะห์เชิงลึก:** สรุปสาระสำคัญ เชื่อมโยงแนวทางปฏิบัติ กฎกระทรวง และหนังสือเวียนที่เกี่ยวข้อง พร้อมข้อสังเกตและเช็กลิสต์สำหรับเจ้าหน้าที่",
                "",
                *_render_hub_table_rows(guide_ids, by_id),
                "",
            ]
        )

    write_text_atomic(vault_dir / "00_MOC" / "BRAIN_MAP.md", "\n".join(lines))


def _write_legal_changelog(
    vault_dir: Path,
    changelog_history: List[Dict[str, Any]],
    by_id: Dict[str, Neuron],
) -> None:
    """Write 00_MOC/LEGAL_CHANGELOG.md tracking all status transitions, repeals, and cascade warnings."""
    event_labels = {
        "status_changed": "🔄 เปลี่ยนสถานะ",
        "new_amendment": "🟡 แก้ไขเพิ่มเติมใหม่",
        "new_supersession": "🔴 ยกเลิก/แทนที่ใหม่",
        "new_stale_warning": "⚠️ ผลกระทบลูกโซ่",
    }
    lines = [
        "---",
        'id: "HUB-LEGAL-CHANGELOG"',
        'hub_type: "changelog"',
        f"event_count: {len(changelog_history)}",
        "tags:",
        "  - hub/changelog",
        "---",
        "",
        "# 📜 บันทึกการเปลี่ยนแปลงสถานะกฎหมาย (LEGAL_CHANGELOG)",
        "",
        f"กลับไปที่ [[BRAIN_MAP|🧠 แผนที่สมอง (BRAIN_MAP)]] | เหตุการณ์ที่บันทึกทั้งหมด **{len(changelog_history)}** รายการ",
        "",
    ]
    if not changelog_history:
        lines.append("_ยังไม่มีการเปลี่ยนแปลงสถานะกฎหมายนับตั้งแต่เริ่มเก็บ snapshot (เมื่อมีฉบับใหม่แก้ไข/ยกเลิกฉบับเก่า หรือพบการยกเลิกย้อนหลัง ระบบจะบันทึกให้อัตโนมัติ)_")
        lines.append("")
    else:
        lines.extend(
            [
                "| วันที่ตรวจพบ | เหตุการณ์ | เอกสาร (Neuron) | รายละเอียด |",
                "|---|---|---|---|",
            ]
        )
        for ev in changelog_history[:200]:
            dt = _escape_md_cell(str(ev.get("date", "")))
            ev_type = event_labels.get(str(ev.get("event_type", "")), str(ev.get("event_type", "")))
            nid = str(ev.get("neuron_id", ""))
            note_name = by_id[nid].note_name if nid in by_id else str(ev.get("note_name") or ev.get("title") or nid)
            doc_cell = _wikilink(note_name) if note_name else _escape_md_cell(nid)
            detail = _escape_md_cell(str(ev.get("detail", "")))
            lines.append(f"| `{dt}` | {ev_type} | {doc_cell} | {detail} |")
        lines.append("")

    write_text_atomic(vault_dir / "00_MOC" / "LEGAL_CHANGELOG.md", "\n".join(lines))


def write_daily_digest(
    vault_dir: Path,
    date_str: str,
    enriched_ids: List[str],
    graph_data: Dict[str, Any],
    by_id: Dict[str, Neuron],
    *,
    today_legal_events: List[Dict[str, Any]] | None = None,
) -> Path:
    """Write 99_System/Daily_Digest/YYYY-MM-DD.md summarizing today's brain update."""
    digest_dir = vault_dir / "99_System" / "Daily_Digest"
    digest_dir.mkdir(parents=True, exist_ok=True)
    meta = graph_data["meta"]
    unenriched_remaining = len(graph_data["health"]["unenriched_active_neurons"])
    legal_events = today_legal_events or []

    lines = [
        "---",
        f'id: "DIGEST-{date_str}"',
        f'date: "{date_str}"',
        f"newly_enriched_count: {len(enriched_ids)}",
        f"legal_change_events: {len(legal_events)}",
        f"total_neurons: {meta['total_neurons']}",
        "tags:",
        "  - system/daily-digest",
        "---",
        "",
        f"# 🗞️ Daily Brain Digest — {date_str}",
        "",
        f"- กลับไปที่ [[BRAIN_MAP|🧠 แผนที่สมอง (BRAIN_MAP)]] | [[BRAIN_HEALTH|🩺 สุขภาพสมอง]] | [[LEGAL_CHANGELOG|📜 บันทึกการเปลี่ยนแปลงกฎหมาย]]",
        f"- นิวรอนในสมองทั้งหมด: **{meta['total_neurons']}** ฉบับ (AI Enriched แล้ว **{meta['ai_enriched_count']}** ฉบับ, รอคิววิเคราะห์อีก **{unenriched_remaining}** ฉบับ)",
        f"- วิเคราะห์เพิ่มวันนี้: **{len(enriched_ids)}** ฉบับ | การเปลี่ยนแปลงสถานะกฎหมายวันนี้: **{len(legal_events)}** เหตุการณ์ | เอกสารที่ควรตรวจทาน (Cascade): **{meta.get('needs_review_count', 0)}** ฉบับ",
        "",
    ]

    if legal_events:
        lines.extend(
            [
                "## 🚨 การเปลี่ยนแปลงสถานะกฎหมายวันนี้ (Legal Status Changes)",
                "",
            ]
        )
        for ev in legal_events:
            nid = str(ev.get("neuron_id", ""))
            doc_link = _wikilink(by_id[nid].note_name) if nid in by_id else str(ev.get("title") or nid)
            lines.append(f"- **[{ev.get('event_type', 'change')}]** {doc_link} — {ev.get('detail', '')}")
        lines.append("")

    if enriched_ids:
        lines.append("## 📌 สรุปกฎหมาย / หนังสือเวียนที่เพิ่มเข้าสมองวันนี้")
        lines.append("")
        for idx, nid in enumerate(enriched_ids, start=1):
            n = by_id.get(nid)
            if not n:
                continue
            lines.append(f"### {idx}. {_wikilink(n.note_name)}")
            eff_str = f" | **มีผลบังคับใช้:** `{n.effective_date}`" if n.effective_date else ""
            lines.append(
                f"- **ประเภท:** {n.doc_type} | **ปี พ.ศ.:** {n.year_be or '-'} | **สถานะ:** {STATUS_BADGE.get(n.status, n.status)}{eff_str}"
            )
            if n.topics:
                lines.append("- **หัวข้อ:** " + ", ".join(_wikilink(t) for t in n.topics))
            if n.cites_sections:
                shown_secs = n.cites_sections[:10]
                sec_str = ", ".join(_wikilink(_sec_note_name(s), s) for s in shown_secs)
                if len(n.cites_sections) > 10:
                    sec_str += f" *(และอีก {len(n.cites_sections) - 10} มาตรา)*"
                lines.append(f"- **อ้างถึง พ.ร.บ. 2560:** {sec_str}")
            if n.summary_1line:
                lines.append(f"- **สรุป:** {n.summary_1line}")
            for kp in n.key_points[:3]:
                lines.append(f"  - {kp}")
            if n.amendment_details:
                lines.append("- **ข้อ/มาตราที่แก้ไข:** " + "; ".join(n.amendment_details[:4]))
            if n.amends:
                lines.append(
                    "- **แก้ไขเพิ่มเติม:** "
                    + ", ".join(_wikilink(by_id[i].note_name) for i in n.amends if i in by_id)
                )
            if n.supersedes:
                lines.append(
                    "- **ยกเลิก/แทนที่:** "
                    + ", ".join(_wikilink(by_id[i].note_name) for i in n.supersedes if i in by_id)
                )
            lines.append("")
    else:
        lines.append("_วันนี้ไม่มีเอกสารใหม่ที่ต้องวิเคราะห์เพิ่ม — อัปเดตดัชนีไซแนปส์และตรวจสุขภาพสมองเรียบร้อยแล้ว_")
        lines.append("")

    out_path = digest_dir / f"{date_str}.md"
    write_text_atomic(out_path, "\n".join(lines))
    return out_path


def _write_cancelled_moc(vault_dir: Path, neurons: List[Neuron], by_id: Dict[str, Neuron]) -> None:
    inactive = [n for n in neurons if n.status in {"cancelled", "superseded"}]
    lines = [
        "---",
        'id: "HUB-CANCELLED-INDEX"',
        'hub_type: "cancelled"',
        f"count: {len(inactive)}",
        "tags:",
        "  - hub/cancelled",
        "---",
        "",
        "# 🚫 รายการเอกสารที่ยกเลิกหรือถูกแทนที่ (Cancelled & Superseded)",
        "",
        f"กลับไปที่ [[BRAIN_MAP|🧠 แผนที่สมอง (BRAIN_MAP)]] | ทั้งหมด **{len(inactive)}** ฉบับ",
        "",
    ]
    if inactive:
        lines.extend(_render_hub_table_rows([n.id for n in inactive], by_id))
    else:
        lines.append("_ยังไม่มีเอกสารที่ยกเลิกหรือถูกแทนที่_")
    lines.append("")
    write_text_atomic(vault_dir / "00_MOC" / "CANCELLED_INDEX.md", "\n".join(lines))


def _write_health_report(vault_dir: Path, graph_data: Dict[str, Any], by_id: Dict[str, Neuron]) -> None:
    meta = graph_data["meta"]
    health = graph_data["health"]
    orphans = health["orphan_neurons"]
    needs_review = health.get("needs_review_neurons", [])
    unenriched = health["unenriched_active_neurons"]

    lines = [
        "---",
        'id: "SYS-BRAIN-HEALTH"',
        f'built_at: "{graph_data["built_at"]}"',
        "---",
        "",
        "# 🩺 รายงานสุขภาพสมอง (BRAIN_HEALTH)",
        "",
        f"- ตรวจล่าสุด: `{graph_data['built_at']}`",
        f"- จำนวนนิวรอนทั้งหมด: **{meta['total_neurons']}**",
        f"- จำนวนไซแนปส์รวม: **{meta['total_synapses']}**",
        f"- อัตรา AI Enrichment: **{meta['ai_enriched_count']} / {meta['status_counts'].get('active', 0) + meta['status_counts'].get('amended', 0) + meta['status_counts'].get('superseded', 0)}**",
        f"- Manual Overrides ที่ใช้งานอยู่: **{meta.get('override_count', 0)}**",
        f"- เอกสารที่ควรตรวจทานความทันสมัย (Cascade Warning): **{len(needs_review)}**",
        f"- โหนดลอย (Orphan Neurons): **{len(orphans)}**",
        f"- นิวรอนที่รอคิว AI Enrich: **{len(unenriched)}**",
        "",
    ]
    if needs_review:
        lines.append("## ⚠️ เอกสารที่ควรตรวจทานความทันสมัย (ได้รับผลกระทบจากกฎหมายแก้ไขภายหลัง)")
        for rid in needs_review:
            n = by_id.get(rid)
            if not n:
                continue
            reasons = "; ".join(w.get("reason", "") for w in n.stale_warnings[:2])
            lines.append(f"- {_wikilink(n.note_name)} (`{rid}`) — {reasons}")
        lines.append("")
    if orphans:
        lines.append("## โหนดลอย (Orphan Neurons)")
        for oid in orphans:
            if oid in by_id:
                lines.append(f"- {_wikilink(by_id[oid].note_name)} (`{oid}`)")
        lines.append("")
    if unenriched:
        lines.append(f"## นิวรอนที่รอคิว AI Enrich (แสดงสูงสุด 30 จาก {len(unenriched)} ฉบับ)")
        for uid in unenriched[:30]:
            if uid in by_id:
                lines.append(f"- {_wikilink(by_id[uid].note_name)} (`{uid}`)")
        lines.append("")

    write_text_atomic(vault_dir / "99_System" / "BRAIN_HEALTH.md", "\n".join(lines))


def _write_xray_guide(vault_dir: Path) -> None:
    """Write 00_MOC/OBSIDIAN_XRAY_GUIDE.md explaining how to inspect the Neuro-Link Brain in Obsidian."""
    content = """---
id: "GUIDE-OBSIDIAN-XRAY"
hub_type: "guide"
tags:
  - hub/guide
---

# 🔬 คู่มือใช้ Obsidian เป็น “เครื่องสแกนสมอง” (Neuro-Link X-Ray)

กลับไปที่ [[BRAIN_MAP|🧠 ศูนย์กลางสมอง (BRAIN_MAP)]] | [[LEGAL_CHANGELOG|📜 ประวัติเปลี่ยนแปลงกฎหมาย]] | [[BRAIN_HEALTH|🩺 สุขภาพสมอง]]

---

## 1. ความหมายของสีจุดประสาทใน Graph View (กด `Ctrl+G` หรือ `Cmd+G`)
| สี | ความหมาย | ตัวกรอง (Search Filter) |
|---|---|---|
| 🔵 **น้ำเงิน** | จุดศูนย์กลางสมอง & ฮับ (`BRAIN_MAP`, หัวข้อ, มาตรา, รายปี) | `path:00_MOC` |
| 🟢 **เขียว** | กฎหมาย/หนังสือเวียนที่ **มีผลบังคับใช้** | `tag:#status/active` |
| 🟡 **เหลือง** | มีผลบังคับใช้ แต่ **มีการแก้ไขเพิ่มเติม** (ต้องอ่านควบคู่ฉบับแก้) | `tag:#status/amended` |
| 🟠 **ส้ม** | หนังสือเวียนเก่าที่ **ควรตรวจทานความทันสมัย** (Cascade Warning) | `tag:#review/needs-check` |
| 🔴 **แดง** | **ยกเลิก / ถูกแทนที่แล้ว** (เก็บเนื้อหาไว้ตรวจสัญญาเก่าเท่านั้น) | `tag:#status/superseded OR tag:#status/cancelled` |
| 🟣 **ม่วง** | สรุปอัปเดตสมองรายวันทุกเช้า 07:00 น. | `path:99_System/Daily_Digest` |

## 2. ท่าสแกนสมองที่ใช้บ่อยที่สุด (3 ท่าหลัก)
1. **สแกนภาพรวมทั้งสมอง (Global Graph):** กด `Ctrl+G` / `Cmd+G` — ลองพิมพ์ `path:01_เอกสาร` เพื่อซ่อนฮับแล้วดูเฉพาะสายใยกฎหมายชนกฎหมาย
2. **สแกนเจาะลึกเฉพาะฉบับ (Local Graph — แนะนำที่สุด!):**
   - เปิดโน้ตกฎหมายที่สนใจ (เช่น ระเบียบ 2560 หรือ มาตรา 56)
   - กด `Ctrl+P` / `Cmd+P` → พิมพ์ `Open local graph`
   - ปรับ **Depth = 2** จะเห็นกฎหมายแม่บท + ฉบับแก้ไข + หนังสือเวียนที่เกี่ยวข้องทั้งหมดในจอเดียว
3. **เปิดทางลัดจากแถบ Bookmarks (ซ้ายมือ):** ตั้งปักหมุดไว้ให้ครบ 6 จุดหลักแล้ว (BRAIN_MAP, LEGAL_CHANGELOG, CANCELLED_INDEX, BRAIN_HEALTH, Daily_Digest, คู่มือนี้)

## 3. จดบันทึกส่วนตัวได้อย่างปลอดภัย
- ทุกโน้ตเอกสารมีหัวข้อ **`## บันทึกส่วนตัว (My Notes)`**
- คุณสามารถพิมพ์บันทึกเคสงานจริง คำวินิจฉัย หรือข้อสังเกตในส่วนนี้ได้เลย — สคริปต์อัปเดตรายวัน 07:00 น. จะ **ไม่เขียนทับ** ข้อความของคุณ
"""
    write_text_atomic(vault_dir / "00_MOC" / "OBSIDIAN_XRAY_GUIDE.md", content)


def _init_obsidian_xray_config(vault_dir: Path) -> None:
    """Create default .obsidian/ X-Ray presets ONLY when each file does not already exist."""
    obs_dir = vault_dir / ".obsidian"
    json_presets = {
        obs_dir / "graph.json": DEFAULT_OBSIDIAN_GRAPH_CONFIG,
        obs_dir / "bookmarks.json": DEFAULT_OBSIDIAN_BOOKMARKS,
        obs_dir / "core-plugins.json": DEFAULT_OBSIDIAN_CORE_PLUGINS,
        obs_dir / "appearance.json": DEFAULT_OBSIDIAN_APPEARANCE,
        obs_dir / "app.json": DEFAULT_OBSIDIAN_APP_CONFIG,
    }
    for path, payload in json_presets.items():
        if not path.exists():
            write_text_atomic(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")

    css_path = obs_dir / "snippets" / "neuro-xray.css"
    if not css_path.exists():
        write_text_atomic(css_path, DEFAULT_NEURO_XRAY_CSS)


def write_vault(
    vault_dir: Path,
    neurons: List[Neuron],
    graph_data: Dict[str, Any],
    *,
    daily_digest_ids: List[str] | None = None,
    digest_date: str | None = None,
    changelog_history: List[Dict[str, Any]] | None = None,
    today_legal_events: List[Dict[str, Any]] | None = None,
) -> Dict[str, int]:
    """Materialize the complete Obsidian Vault and neuro_graph.json."""
    by_id: Dict[str, Neuron] = {n.id: n for n in neurons}

    # Assign vault paths first so neuro_graph.json records exact relative paths
    for n in neurons:
        if n.doc_type == "บทวิเคราะห์และคู่มือ":
            rel_path = Path("02_บทวิเคราะห์และคู่มือ") / f"{n.note_name}.md"
        else:
            rel_path = Path("01_เอกสาร") / n.category / f"{n.note_name}.md"
        n.vault_rel_path = rel_path.as_posix()
        if n.id in graph_data["nodes"]:
            graph_data["nodes"][n.id]["vault_path"] = n.vault_rel_path

    # Write Memory Neurons (preserving any user notes in existing files)
    expected_doc_paths = {n.vault_rel_path for n in neurons}
    docs_root = vault_dir / "01_เอกสาร"
    if docs_root.exists():
        for existing_md in docs_root.rglob("*.md"):
            rel_posix = existing_md.relative_to(vault_dir).as_posix()
            if rel_posix not in expected_doc_paths:
                existing_md.unlink(missing_ok=True)
    guides_root = vault_dir / "02_บทวิเคราะห์และคู่มือ"
    if guides_root.exists():
        for existing_md in guides_root.rglob("*.md"):
            rel_posix = existing_md.relative_to(vault_dir).as_posix()
            if rel_posix not in expected_doc_paths:
                existing_md.unlink(missing_ok=True)

    materialized_sections = set((graph_data.get("hubs") or {}).get("sections", {}).keys())
    for n in neurons:
        target_path = vault_dir / n.vault_rel_path
        user_notes = _extract_existing_user_notes(target_path)
        md_content = _render_memory_neuron(
            n, by_id, user_notes, materialized_sections=materialized_sections
        )
        write_text_atomic(target_path, md_content)

    # Write Cortex & Hub Neurons
    topic_hub_count = _write_topic_hubs(vault_dir, graph_data, by_id)
    section_hub_count = _write_section_hubs(vault_dir, graph_data, by_id)
    year_hub_count = _write_year_hubs(vault_dir, graph_data, by_id)
    _write_brain_map(vault_dir, graph_data, neurons, by_id)
    _write_cancelled_moc(vault_dir, neurons, by_id)
    _write_legal_changelog(vault_dir, changelog_history or [], by_id)
    _write_xray_guide(vault_dir)
    _write_health_report(vault_dir, graph_data, by_id)

    if daily_digest_ids is not None:
        date_label = digest_date or datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d")
        write_daily_digest(
            vault_dir,
            date_label,
            daily_digest_ids,
            graph_data,
            by_id,
            today_legal_events=today_legal_events,
        )

    # Write machine-readable Neuro-Link graph JSON & Interactive Web X-Ray Scanner
    write_text_atomic(
        vault_dir / "99_System" / "neuro_graph.json",
        json.dumps(graph_data, ensure_ascii=False, indent=2) + "\n",
    )
    write_web_scanner(vault_dir, graph_data, changelog_history)

    # Initialize Obsidian X-Ray presets (graph colors, bookmarks, plugins, CSS) ONLY if absent
    _init_obsidian_xray_config(vault_dir)

    return {
        "memory_neurons": len(neurons),
        "topic_hubs": topic_hub_count,
        "section_hubs": section_hub_count,
        "year_hubs": year_hub_count,
    }
