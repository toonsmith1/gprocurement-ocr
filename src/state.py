"""State persistence (state/processed.json) and CANCELLED_INDEX.md generator."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _escape_md_cell(value: str) -> str:
    text = (value or "").replace("\r", " ").replace("\n", " ").strip()
    return text.replace("|", "\\|")


class StateStore:
    """Atomic JSON state store keyed by gprocurement WCM UUID."""

    def __init__(self, state_file: Path) -> None:
        self.state_file = state_file
        self.data: Dict[str, Any] = {
            "version": 1,
            "updated_at": None,
            "items": {},
        }
        self._load()

    def _load(self) -> None:
        if not self.state_file.exists():
            return
        raw = self.state_file.read_text(encoding="utf-8").strip()
        if not raw:
            return
        loaded = json.loads(raw)
        if isinstance(loaded, dict) and isinstance(loaded.get("items"), dict):
            self.data = loaded
        elif isinstance(loaded, dict):
            # Support legacy flat dict format if ever encountered
            self.data = {"version": 1, "updated_at": _now_iso(), "items": loaded}

    def save(self) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.data["updated_at"] = _now_iso()
        tmp_path = self.state_file.with_suffix(self.state_file.suffix + ".tmp")
        tmp_path.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(tmp_path, self.state_file)

    def get(self, uuid: str) -> Optional[Dict[str, Any]]:
        return self.data["items"].get(uuid)

    def get_status(self, uuid: str) -> Optional[str]:
        entry = self.get(uuid)
        return entry.get("status") if isinstance(entry, dict) else None

    def is_handled(self, uuid: str, *, include_excluded: bool = True) -> bool:
        """Return True if UUID is already completed or recorded as cancelled/revoked/excluded."""
        handled = {"done", "skipped_cancelled", "revoked_after_ocr"}
        if include_excluded:
            handled.add("skipped_excluded")
        return self.get_status(uuid) in handled

    def mark_done(
        self,
        *,
        uuid: str,
        category: str,
        title: str,
        doc_no: str,
        doc_date: str,
        filename: str,
        pdf_url: str,
        md_path: str,
        pages: int,
        ocr_model: str,
    ) -> None:
        self.data["items"][uuid] = {
            "uuid": uuid,
            "status": "done",
            "category": category,
            "title": title,
            "doc_no": doc_no,
            "doc_date": doc_date,
            "filename": filename,
            "pdf_url": pdf_url,
            "md_path": md_path,
            "pages": pages,
            "ocr_model": ocr_model,
            "processed_at": _now_iso(),
        }
        self.save()

    def mark_skipped_cancelled(
        self,
        *,
        uuid: str,
        category: str,
        title: str,
        doc_no: str,
        doc_date: str,
        filename: str,
        pdf_url: str,
        reason: str,
    ) -> None:
        existing = self.get(uuid) or {}
        detected_at = existing.get("detected_at") or _now_iso()
        self.data["items"][uuid] = {
            "uuid": uuid,
            "status": "skipped_cancelled",
            "category": category,
            "title": title,
            "doc_no": doc_no,
            "doc_date": doc_date,
            "filename": filename,
            "pdf_url": pdf_url,
            "reason": reason,
            "detected_at": detected_at,
        }
        self.save()

    def mark_skipped_excluded(
        self,
        *,
        uuid: str,
        category: str,
        title: str,
        doc_no: str,
        doc_date: str,
        filename: str,
        pdf_url: str,
        reason: str,
    ) -> None:
        """Record a non-legal/routine notice skipped by the exclusion filter."""
        existing = self.get(uuid) or {}
        detected_at = existing.get("detected_at") or _now_iso()
        self.data["items"][uuid] = {
            "uuid": uuid,
            "status": "skipped_excluded",
            "category": category,
            "title": title,
            "doc_no": doc_no,
            "doc_date": doc_date,
            "filename": filename,
            "pdf_url": pdf_url,
            "reason": reason,
            "detected_at": detected_at,
        }
        self.save()

    def mark_revoked_after_ocr(
        self,
        *,
        uuid: str,
        category: str,
        title: str,
        doc_no: str,
        doc_date: str,
        filename: str,
        pdf_url: str,
        reason: str,
    ) -> None:
        """Transition a previously OCR'd ('done') item to 'revoked_after_ocr'.

        Preserves existing md_path, pages, and processed_at so historical text stays intact
        for auditing old contracts while flagging the document as cancelled in CANCELLED_INDEX.md.
        """
        existing = self.get(uuid) or {}
        now = _now_iso()
        updated = dict(existing)
        if existing.get("title") and existing.get("title") != title:
            updated.setdefault("original_title", existing["title"])
        updated.update(
            {
                "uuid": uuid,
                "status": "revoked_after_ocr",
                "category": category or existing.get("category", ""),
                "title": title,
                "doc_no": doc_no or existing.get("doc_no", ""),
                "doc_date": doc_date or existing.get("doc_date", ""),
                "filename": filename or existing.get("filename", ""),
                "pdf_url": pdf_url or existing.get("pdf_url", ""),
                "reason": reason,
                "detected_at": existing.get("detected_at") or now,
                "revoked_detected_at": now,
            }
        )
        self.data["items"][uuid] = updated
        self.save()

    def mark_failed(
        self,
        *,
        uuid: str,
        category: str,
        title: str,
        doc_no: str,
        doc_date: str,
        filename: str,
        pdf_url: str,
        error: str,
    ) -> None:
        existing = self.get(uuid) or {}
        attempts = int(existing.get("attempts", 0)) + 1
        self.data["items"][uuid] = {
            "uuid": uuid,
            "status": "failed",
            "category": category,
            "title": title,
            "doc_no": doc_no,
            "doc_date": doc_date,
            "filename": filename,
            "pdf_url": pdf_url,
            "error": error,
            "attempts": attempts,
            "last_attempt_at": _now_iso(),
        }
        self.save()

    def get_cancelled_items(self) -> List[Dict[str, Any]]:
        items = [
            entry
            for entry in self.data["items"].values()
            if isinstance(entry, dict)
            and entry.get("status") in {"skipped_cancelled", "revoked_after_ocr"}
        ]
        items.sort(
            key=lambda x: (
                x.get("category", ""),
                x.get("detected_at", ""),
                x.get("title", ""),
                x.get("uuid", ""),
            )
        )
        return items

    def get_excluded_items(self) -> List[Dict[str, Any]]:
        items = [
            entry
            for entry in self.data["items"].values()
            if isinstance(entry, dict) and entry.get("status") == "skipped_excluded"
        ]
        items.sort(
            key=lambda x: (
                x.get("category", ""),
                x.get("detected_at", ""),
                x.get("title", ""),
                x.get("uuid", ""),
            )
        )
        return items

    def write_cancelled_index(self, output_path: Path) -> int:
        """Regenerate output/CANCELLED_INDEX.md from all cancelled and retroactively revoked entries."""
        cancelled = self.get_cancelled_items()
        output_path.parent.mkdir(parents=True, exist_ok=True)

        revoked_count = sum(1 for item in cancelled if item.get("status") == "revoked_after_ocr")
        lines = [
            "# รายการเอกสารที่ยกเลิก (Cancelled Documents Index)",
            "",
            f"- อัปเดตล่าสุด: `{_now_iso()}`",
            f"- จำนวนรายการที่ยกเลิกทั้งหมด: **{len(cancelled)}** รายการ (ข้ามตั้งแต่แรก {len(cancelled) - revoked_count}, ยกเลิกย้อนหลังหลัง OCR แล้ว {revoked_count})",
            "",
        ]

        if not cancelled:
            lines.append("_ยังไม่มีรายการเอกสารที่ยกเลิกในระบบ_")
            lines.append("")
        else:
            lines.extend(
                [
                    "| # | วันที่พบ | สถานะ | หมวด | ชื่อเรื่อง | เหตุผลที่ข้าม | UUID | ลิงก์ PDF ต้นฉบับ |",
                    "|---:|---|---|---|---|---|---|---|",
                ]
            )
            for idx, item in enumerate(cancelled, start=1):
                detected = _escape_md_cell(str(item.get("detected_at", ""))[:10])
                status_label = _escape_md_cell(str(item.get("status", "skipped_cancelled")))
                category = _escape_md_cell(str(item.get("category", "")))
                title = _escape_md_cell(str(item.get("title", "")))
                reason = _escape_md_cell(str(item.get("reason", "")))
                uuid_cell = _escape_md_cell(str(item.get("uuid", "")))
                pdf_url = str(item.get("pdf_url", "")).strip()
                link_cell = f"[PDF]({pdf_url})" if pdf_url else "-"
                lines.append(
                    f"| {idx} | {detected} | `{status_label}` | {category} | {title} | {reason} | `{uuid_cell}` | {link_cell} |"
                )
            lines.append("")

        tmp_path = output_path.with_suffix(output_path.suffix + ".tmp")
        tmp_path.write_text("\n".join(lines), encoding="utf-8")
        os.replace(tmp_path, output_path)
        return len(cancelled)

    def write_excluded_index(self, output_path: Path) -> int:
        """Regenerate output/EXCLUDED_INDEX.md from routine non-legal notices skipped by filter."""
        excluded = self.get_excluded_items()
        output_path.parent.mkdir(parents=True, exist_ok=True)

        lines = [
            "# รายการเอกสารที่กรองข้าม (Excluded Routine Notices Index)",
            "",
            "> รายการต่อไปนี้เป็นหนังสือแจ้งเวียนทั่วไปที่ไม่ใช่หลักเกณฑ์/กฎระเบียบ (เช่น ขอเชิญฝึกอบรม, Focus Group, บันทึกสินค้า e-catalog, หรือคำสั่งผู้ทิ้งงาน/เพิกถอนผู้ทิ้งงานรายกรณี) จึงถูกข้ามก่อนดาวน์โหลดและ OCR เพื่อประหยัดโควต้าและไม่ให้รบกวน Legal Brain",
            "",
            f"- อัปเดตล่าสุด: `{_now_iso()}`",
            f"- จำนวนรายการที่กรองข้ามทั้งหมด: **{len(excluded)}** รายการ",
            "",
        ]

        if not excluded:
            lines.append("_ยังไม่มีรายการที่ถูกกรองข้ามในระบบ_")
            lines.append("")
        else:
            lines.extend(
                [
                    "| # | วันที่พบ | หมวด | ชื่อเรื่อง | เหตุผลที่กรองข้าม | UUID | ลิงก์ PDF ต้นฉบับ |",
                    "|---:|---|---|---|---|---|---|",
                ]
            )
            for idx, item in enumerate(excluded, start=1):
                detected = _escape_md_cell(str(item.get("detected_at", ""))[:10])
                category = _escape_md_cell(str(item.get("category", "")))
                title = _escape_md_cell(str(item.get("title", "")))
                reason = _escape_md_cell(str(item.get("reason", "")))
                uuid_cell = _escape_md_cell(str(item.get("uuid", "")))
                pdf_url = str(item.get("pdf_url", "")).strip()
                link_cell = f"[PDF]({pdf_url})" if pdf_url else "-"
                lines.append(
                    f"| {idx} | {detected} | {category} | {title} | {reason} | `{uuid_cell}` | {link_cell} |"
                )
            lines.append("")

        tmp_path = output_path.with_suffix(output_path.suffix + ".tmp")
        tmp_path.write_text("\n".join(lines), encoding="utf-8")
        os.replace(tmp_path, output_path)
        return len(excluded)
