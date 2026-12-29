"""Core data store and search engine for the Neuro-Link Legal Brain.

Reads `99_System/neuro_graph.json` and markdown notes from the `gprocurement-brain`
vault (or local `vault/` directory) with automatic mtime-based hot reload.

Retrieval is 100% deterministic over `.md` + `neuro_graph.json` (no Vector DB):
- Atomic legal reference parsing (`มาตรา XX`, `ข้อ XX`, `ว XXX`) with digit boundaries
- IDF-weighted concept matching with Thai procurement stopwords & synonym expansion
- Clean `.md` body fulltext search (strips YAML frontmatter & AUTO_SYNAPSE blocks)
- Legal Hierarchy tiering (พ.ร.บ. → กฎกระทรวง/ระเบียบ → คู่มือ/ประกาศ → หนังสือเวียน → ข้อหารือ/อุทธรณ์)
"""

from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path
from typing import Any

THAI_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")

STATUS_LABELS = {
    "active": "🟢 มีผลบังคับใช้ (active)",
    "amended": "🟡 มีผลบังคับใช้แต่มีการแก้ไขเพิ่มเติม (amended)",
    "superseded": "🟠 ถูกยกเลิก/แทนที่โดยฉบับใหม่ (superseded)",
    "cancelled": "🔴 ยกเลิกแล้ว (cancelled)",
}

HIERARCHY_TIERS: dict[int, tuple[str, str]] = {
    1: ("1_act", "ลำดับ 1: พระราชบัญญัติ"),
    2: ("2_regulation", "ลำดับ 2: กฎกระทรวง/ระเบียบ"),
    3: ("3_guide_standard", "ลำดับ 3: คู่มือวิเคราะห์หลัก/ประกาศ"),
    4: ("4_circular", "ลำดับ 4: หนังสือเวียน กวจ./กรมบัญชีกลาง"),
    5: ("5_ruling_related", "ลำดับ 5: ข้อหารือ/อุทธรณ์/กฎหมายที่เกี่ยวข้อง"),
}

# Generic Thai legal stopwords that should not match as standalone bare tokens
THAI_STOPWORDS: set[str] = {
    "กรณี",
    "การ",
    "ของ",
    "ที่",
    "ใน",
    "ตาม",
    "ว่าด้วย",
    "เรื่อง",
    "และ",
    "หรือ",
    "เป็น",
    "ได้",
    "มี",
    "ไม่",
    "พ.ศ.",
    "ข้อ",
    "มาตรา",
    "ม.",
    "แห่ง",
    "กับ",
    "เพื่อ",
    "โดย",
    "จาก",
    "ทั้ง",
    "นี้",
    "นั้น",
    "แนวทาง",
    "ปฏิบัติ",
    "แนวทางปฏิบัติ",
    "การดำเนินการ",
    "การจัดซื้อจัดจ้าง",
    "จัดซื้อจัดจ้าง",
    "พัสดุ",
    "ภาครัฐ",
}

# Domain synonym/variant groups for Thai public procurement law
SYNONYM_GROUPS: tuple[tuple[str, ...], ...] = (
    (
        "ผู้ยื่นข้อเสนอรายเดียว",
        "ผู้ยื่นข้อเสนอเพียงรายเดียว",
        "ผู้เสนอราคารายเดียว",
        "ยื่นข้อเสนอเพียงรายเดียว",
        "ยื่นข้อเสนอรายเดียว",
    ),
    ("e-bidding", "ประกวดราคาอิเล็กทรอนิกส์", "วิธีประกวดราคาอิเล็กทรอนิกส์"),
    ("e-market", "ตลาดอิเล็กทรอนิกส์", "วิธีตลาดอิเล็กทรอนิกส์"),
    ("วิธีเฉพาะเจาะจง", "เฉพาะเจาะจง"),
    ("งดหรือลดค่าปรับ", "งดลดค่าปรับ", "ลดค่าปรับ", "งดค่าปรับ"),
    ("ผู้ทิ้งงาน", "ทิ้งงาน"),
    ("ขยายเวลา", "ขยายระยะเวลา"),
    ("แก้ไขสัญญา", "แก้ไขเพิ่มเติมสัญญา"),
    ("ตรวจรับพัสดุ", "ตรวจรับงานจ้าง", "คณะกรรมการตรวจรับ"),
    ("ผู้มีผลประโยชน์ร่วมกัน", "ผลประโยชน์ร่วมกัน"),
    ("ยกเลิกการประกวดราคา", "ยกเลิกการประมูล", "ยกเลิกจัดซื้อจัดจ้าง"),
    ("ระยะเวลาอุทธรณ์", "อุทธรณ์"),
    ("หลักประกันสัญญา", "หลักประกันการเสนอราคา"),
    ("จ้างช่วง", "การจ้างช่วง"),
    ("โอนสิทธิเรียกร้อง", "การโอนสิทธิเรียกร้อง"),
)

_AUTO_SYNAPSE_RE = re.compile(
    r"<!--\s*AUTO_SYNAPSE_START\s*-->.*?<!--\s*AUTO_SYNAPSE_END\s*-->",
    re.DOTALL,
)
_USER_NOTES_RE = re.compile(
    r"##\s*บันทึกส่วนตัว.*?<!--\s*USER_NOTES_END\s*-->",
    re.DOTALL,
)
_FRONTMATTER_RE = re.compile(r"\A---\s*\n.*?\n---\s*\n", re.DOTALL)


def normalize_text(text: str) -> str:
    """Normalize Thai digits, whitespace, and casing for matching."""
    if not text:
        return ""
    s = text.translate(THAI_DIGITS).lower().strip()
    s = re.sub(r"\s+", " ", s)
    return s


def normalize_compact(text: str) -> str:
    """Normalize text and remove spaces/punctuation for doc_no matching (e.g. ว 271 -> ว271)."""
    s = normalize_text(text)
    return re.sub(r"[\s./\-_()\[\]]+", "", s)


def normalize_section_query(section: str) -> str:
    """Normalize section query like '56', 'ม.56', 'มาตรา ๕๖' -> 'มาตรา 56'."""
    s = normalize_text(section)
    m = re.search(r"(\d+(?:/\d+)?)", s)
    if m and not s.startswith("ป.พ.พ.") and not s.startswith("ป.อ."):
        if "มาตรา" in s or "ม." in s or re.fullmatch(r"\d+(?:/\d+)?", s):
            return f"มาตรา {m.group(1)}"
    return s


def normalize_clause_query(clause: str) -> str:
    """Normalize regulation clause query like '56', 'ข้อ ๕๖', 'ข้อ56' -> 'ข้อ 56'."""
    s = normalize_text(clause)
    m = re.search(r"(\d+(?:/\d+)?)", s)
    if m and ("ข้อ" in s or re.fullmatch(r"\d+(?:/\d+)?", s)):
        return f"ข้อ {m.group(1)}"
    return s


def get_hierarchy_info(node: dict[str, Any]) -> tuple[int, str, str]:
    """Return (tier_num, tier_key, tier_label) following Thai procurement legal hierarchy."""
    doc_type = (node.get("doc_type") or "").strip()
    category = (node.get("category") or "").strip()

    if doc_type == "พ.ร.บ." or category == "พระราชบัญญัติ":
        tier = 1
    elif doc_type in ("กฎกระทรวง", "ระเบียบ") or category in ("ministerial_regulations", "ระเบียบ"):
        tier = 2
    elif doc_type in ("บทวิเคราะห์และคู่มือ", "คู่มือ") or category in (
        "02_บทวิเคราะห์และคู่มือ",
        "ประกาศ_ราคากลาง",
    ):
        tier = 3
    elif doc_type == "หนังสือเวียน" or category in ("เวียน_กวจ", "เวียน_กรมบัญชีกลาง"):
        tier = 4
    else:
        tier = 5

    key, label = HIERARCHY_TIERS[tier]
    return tier, key, label


def _hierarchy_multiplier(node: dict[str, Any]) -> float:
    """Gentle legal-hierarchy tie-breaker applied only after relevance scoring."""
    tier, _, _ = get_hierarchy_info(node)
    category = (node.get("category") or "").strip()
    doc_type = (node.get("doc_type") or "").strip()

    if tier == 1:
        return 1.15
    if tier == 2:
        # Slightly prefer main procurement regulation & ministerial regulations
        title = node.get("title") or ""
        if "เงินเพิ่ม" in title:
            return 0.95
        return 1.12
    if tier == 3:
        return 1.12 if doc_type == "บทวิเคราะห์และคู่มือ" else 1.05
    if tier == 4:
        return 1.06 if category == "เวียน_กวจ" else 1.00
    # Tier 5: ข้อหารือ กวจ. > คำวินิจฉัยอุทธรณ์ > กฎหมายที่เกี่ยวข้อง
    if doc_type == "ข้อหารือ กวจ." or category == "ข้อหารือ_กวจ":
        return 1.02
    if doc_type == "คำวินิจฉัยอุทธรณ์" or category == "การอุทธรณ์_จัดซื้อ":
        return 0.94
    return 0.85


def _strip_vault_boilerplate(raw_markdown: str) -> str:
    """Strip YAML frontmatter, AUTO_SYNAPSE wikilink block, and user-notes placeholder."""
    text = _FRONTMATTER_RE.sub("", raw_markdown)
    text = _AUTO_SYNAPSE_RE.sub("", text)
    text = _USER_NOTES_RE.sub("", text)
    return text


def _parse_query(query: str) -> dict[str, Any]:
    """Parse query into atomic legal references and synonym-expanded concept groups."""
    norm_query = normalize_text(query)
    compact_query = normalize_compact(query)
    residual = norm_query

    # 1. Extract atomic circular references: "ว 271", "ว350"
    circulars: list[str] = []
    for m in re.finditer(r"ว\s*(\d+)", residual):
        tok = f"ว{m.group(1)}"
        if tok not in circulars:
            circulars.append(tok)
    residual = re.sub(r"ว\s*\d+", " ", residual)

    # 2. Extract atomic section references: "มาตรา 56", "ม.56", "ม. 56/1"
    sections: list[str] = []
    for m in re.finditer(r"(?:มาตรา|ม\.)\s*(\d+(?:/\d+)?)", residual):
        tok = f"มาตรา {m.group(1)}"
        if tok not in sections:
            sections.append(tok)
    residual = re.sub(r"(?:มาตรา|ม\.)\s*\d+(?:/\d+)?", " ", residual)

    # 3. Extract atomic clause references: "ข้อ 56", "ข้อ56"
    clauses: list[str] = []
    for m in re.finditer(r"ข้อ\s*(\d+(?:/\d+)?)", residual):
        tok = f"ข้อ {m.group(1)}"
        if tok not in clauses:
            clauses.append(tok)
    residual = re.sub(r"ข้อ\s*\d+(?:/\d+)?", " ", residual)

    # 4. Split remaining text into tokens and drop generic Thai legal stopwords
    raw_tokens = [t for t in re.split(r"[\s,;/()]+", residual) if len(t) >= 2]
    filtered_tokens = [t for t in raw_tokens if t not in THAI_STOPWORDS]
    if not filtered_tokens and raw_tokens and not (circulars or sections or clauses):
        filtered_tokens = raw_tokens

    # 5. Expand each token into a concept group (original + known Thai procurement synonyms)
    concepts: list[tuple[str, ...]] = []
    seen_concepts: set[tuple[str, ...]] = set()
    for tok in filtered_tokens:
        variants: list[str] = [tok]
        for group in SYNONYM_GROUPS:
            if tok in group or any(g in tok or tok in g for g in group if len(g) >= 5 and len(tok) >= 5):
                for g in group:
                    if g not in variants:
                        variants.append(g)
        key = tuple(variants)
        if key not in seen_concepts:
            seen_concepts.add(key)
            concepts.append(key)

    return {
        "norm_query": norm_query,
        "compact_query": compact_query,
        "circulars": circulars,
        "sections": sections,
        "clauses": clauses,
        "concepts": concepts,
    }


def _match_boundary_ref(text: str, prefix: str, number: str) -> int:
    """Find legal reference like 'ข้อ 56' or 'มาตรา 56' with strict digit boundary."""
    pattern = re.compile(rf"{re.escape(prefix)}\s*{re.escape(number)}(?!\d)")
    m = pattern.search(text)
    return m.start() if m else -1


def resolve_brain_dir(explicit_dir: str | Path | None = None) -> Path:
    """Locate the gprocurement-brain vault directory."""
    candidates: list[Path] = []
    if explicit_dir:
        candidates.append(Path(explicit_dir).expanduser())
    env_dir = os.environ.get("BRAIN_DIR") or os.environ.get("GPROCUREMENT_BRAIN_DIR")
    if env_dir:
        candidates.append(Path(env_dir).expanduser())

    repo_root = Path(__file__).resolve().parent.parent
    candidates.extend(
        [
            repo_root.parent / "gprocurement-brain",
            repo_root / "vault",
            Path.cwd() / "gprocurement-brain",
            Path.cwd() / "vault",
        ]
    )

    for cand in candidates:
        graph_file = cand / "99_System" / "neuro_graph.json"
        if graph_file.is_file():
            return cand.resolve()

    searched = ", ".join(str(c) for c in candidates)
    raise FileNotFoundError(
        f"Could not locate 99_System/neuro_graph.json. Set BRAIN_DIR or pass --brain-dir. "
        f"Searched: {searched}"
    )


class BrainStore:
    """In-memory indexed reader for `neuro_graph.json` and vault markdown files."""

    def __init__(self, brain_dir: str | Path | None = None) -> None:
        self.brain_dir: Path = resolve_brain_dir(brain_dir)
        self.graph_path: Path = self.brain_dir / "99_System" / "neuro_graph.json"
        self._mtime: float = -1.0
        self._graph: dict[str, Any] = {}
        self._nodes: dict[str, dict[str, Any]] = {}
        self._doc_no_index: dict[str, list[str]] = {}
        self._note_name_index: dict[str, str] = {}
        self._uuid_index: dict[str, str] = {}
        self._clause_index: dict[str, list[str]] = {}
        self._search_fields: dict[str, dict[str, Any]] = {}
        self._clean_body_cache: dict[str, str] = {}
        self._reload_if_needed(force=True)

    def _reload_if_needed(self, force: bool = False) -> None:
        """Reload `neuro_graph.json` automatically if the file on disk changed."""
        try:
            current_mtime = self.graph_path.stat().st_mtime
        except FileNotFoundError:
            if not self._graph:
                raise
            return

        if not force and current_mtime == self._mtime:
            return

        with self.graph_path.open("r", encoding="utf-8") as f:
            self._graph = json.load(f)

        self._nodes = self._graph.get("nodes", {})
        self._doc_no_index = {}
        self._note_name_index = {}
        self._uuid_index = {}
        self._clause_index = {}
        self._search_fields = {}
        self._clean_body_cache = {}

        for nid, node in self._nodes.items():
            uuid_val = (node.get("uuid") or "").lower()
            if uuid_val:
                self._uuid_index[uuid_val] = nid
                if len(uuid_val) >= 6:
                    self._uuid_index[uuid_val[:6]] = nid

            note_name = node.get("note_name") or ""
            if note_name:
                self._note_name_index[normalize_text(note_name)] = nid

            doc_no = node.get("doc_no") or ""
            if doc_no:
                compact = normalize_compact(doc_no)
                self._doc_no_index.setdefault(compact, []).append(nid)
                for m in re.finditer(r"ว\s*([0-9๐-๙]+)", doc_no):
                    short_key = f"ว{m.group(1).translate(THAI_DIGITS)}"
                    self._doc_no_index.setdefault(short_key, []).append(nid)

            norm_sections = {
                normalize_section_query(s) for s in (node.get("cites_sections") or []) if s
            }
            norm_clauses = {
                normalize_clause_query(c) for c in (node.get("cites_clauses") or []) if c
            }
            for cl in norm_clauses:
                self._clause_index.setdefault(cl, []).append(nid)

            title_norm = normalize_text(node.get("title") or "")
            summary_norm = normalize_text(node.get("summary_1line") or "")
            extra_norm = normalize_text(
                " ".join(
                    [
                        " ".join(node.get("key_points") or []),
                        " ".join(node.get("practical_notes") or []),
                        " ".join(node.get("topics") or []),
                        " ".join(node.get("cites_circulars") or []),
                    ]
                )
            )
            full_meta_norm = f"{title_norm} {summary_norm} {extra_norm}".strip()
            compact_blob = normalize_compact(f"{nid} {doc_no} {node.get('title') or ''}")

            self._search_fields[nid] = {
                "title": title_norm,
                "summary": summary_norm,
                "extra": extra_norm,
                "meta": full_meta_norm,
                "compact": compact_blob,
                "doc_no_compact": normalize_compact(doc_no),
                "sections": norm_sections,
                "clauses": norm_clauses,
            }

        self._mtime = current_mtime

    def _get_clean_body(self, nid: str) -> str:
        """Lazily load and cache normalized `.md` body with frontmatter & AUTO_SYNAPSE stripped."""
        if nid in self._clean_body_cache:
            return self._clean_body_cache[nid]

        node = self._nodes.get(nid)
        if not node:
            self._clean_body_cache[nid] = ""
            return ""

        fpath = self._safe_vault_file(node.get("vault_path") or "")
        if not fpath:
            self._clean_body_cache[nid] = ""
            return ""

        try:
            raw_text = fpath.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            self._clean_body_cache[nid] = ""
            return ""

        cleaned = normalize_text(_strip_vault_boilerplate(raw_text))
        self._clean_body_cache[nid] = cleaned
        return cleaned

    @property
    def graph(self) -> dict[str, Any]:
        self._reload_if_needed()
        return self._graph

    @property
    def nodes(self) -> dict[str, dict[str, Any]]:
        self._reload_if_needed()
        return self._nodes

    def _safe_vault_file(self, rel_path: str) -> Path | None:
        """Resolve a relative vault path safely within `self.brain_dir`."""
        if not rel_path:
            return None
        candidate = (self.brain_dir / rel_path).resolve()
        try:
            candidate.relative_to(self.brain_dir)
        except ValueError:
            return None
        return candidate if candidate.is_file() else None

    def _format_node_brief(self, node: dict[str, Any], score: float | None = None) -> dict[str, Any]:
        status = node.get("status") or "active"
        tier, tier_key, tier_label = get_hierarchy_info(node)
        item: dict[str, Any] = {
            "id": node.get("id"),
            "title": node.get("title"),
            "doc_no": node.get("doc_no") or "",
            "doc_type": node.get("doc_type") or "",
            "category": node.get("category") or "",
            "hierarchy_tier": tier,
            "hierarchy_key": tier_key,
            "hierarchy_label": tier_label,
            "year_be": node.get("year_be"),
            "doc_date": node.get("doc_date") or "",
            "effective_date": node.get("effective_date") or "",
            "status": status,
            "status_label": STATUS_LABELS.get(status, status),
            "summary_1line": node.get("summary_1line") or "",
            "topics": node.get("topics") or [],
            "vault_path": node.get("vault_path") or "",
            "source_url": node.get("source_url") or "",
        }
        if score is not None:
            item["score"] = round(score, 2)

        warnings: list[str] = []
        if status == "cancelled":
            reason = node.get("cancelled_reason") or "เอกสารนี้ถูกยกเลิกแล้ว"
            warnings.append(f"ยกเลิกแล้ว: {reason}")
        elif status == "superseded":
            by = node.get("superseded_by") or []
            warnings.append(f"ถูกแทนที่โดย: {', '.join(by)}" if by else "ถูกแทนที่โดยฉบับใหม่")
        elif status == "amended":
            by = node.get("amended_by") or []
            warnings.append(f"มีการแก้ไขเพิ่มเติมโดย: {', '.join(by)}" if by else "มีการแก้ไขเพิ่มเติม")

        if node.get("stale_warnings"):
            warnings.extend(node["stale_warnings"])
        if node.get("override_reason"):
            warnings.append(f"Legal Override: {node['override_reason']}")

        if warnings:
            item["warnings"] = warnings
        return item

    def resolve_node_id(self, identifier: str) -> str | None:
        """Resolve an ID, UUID/prefix, doc_no (e.g. 'ว 271'), note_name, or title substring to a node ID."""
        self._reload_if_needed()
        raw = (identifier or "").strip()
        if not raw:
            return None

        # 1. Exact ID match
        if raw in self._nodes:
            return raw
        upper = raw.upper()
        for nid in self._nodes:
            if nid.upper() == upper:
                return nid

        # 2. UUID or 6-char UUID prefix
        low = raw.lower()
        if low in self._uuid_index:
            return self._uuid_index[low]

        # 3. Exact note_name
        norm = normalize_text(raw)
        if norm in self._note_name_index:
            return self._note_name_index[norm]

        # 4. Compact doc_no match (e.g. "ว 271", "กค 0433.4/ว 719")
        compact = normalize_compact(raw)
        if compact in self._doc_no_index:
            matches = self._doc_no_index[compact]
            matches_sorted = sorted(
                matches,
                key=lambda x: (
                    0 if self._nodes[x].get("status") in ("active", "amended") else 1,
                    -(self._nodes[x].get("year_be") or 0),
                ),
            )
            return matches_sorted[0]

        # 5. Substring match on doc_no or title
        candidates: list[tuple[int, str]] = []
        for nid, node in self._nodes.items():
            title_norm = normalize_text(node.get("title") or "")
            doc_no_compact = normalize_compact(node.get("doc_no") or "")
            if compact and compact in doc_no_compact:
                candidates.append((100, nid))
            elif norm in title_norm:
                candidates.append((60, nid))
        if candidates:
            candidates.sort(
                key=lambda item: (
                    -item[0],
                    0 if self._nodes[item[1]].get("status") in ("active", "amended") else 1,
                    -(self._nodes[item[1]].get("year_be") or 0),
                )
            )
            return candidates[0][1]

        return None

    def _compute_concept_idfs(
        self, candidate_ids: list[str], concepts: list[tuple[str, ...]]
    ) -> list[float]:
        """Compute smooth IDF weights for each concept across candidate nodes' metadata."""
        n_docs = max(1, len(candidate_ids))
        idfs: list[float] = []
        for variants in concepts:
            df = 0
            for nid in candidate_ids:
                meta = self._search_fields[nid]["meta"]
                if any(v in meta for v in variants):
                    df += 1
            idf = math.log((n_docs + 1.0) / (df + 1.0)) + 1.0
            idfs.append(idf)
        return idfs

    def _score_node(
        self,
        nid: str,
        parsed: dict[str, Any],
        concept_idfs: list[float],
        *,
        use_body: bool,
    ) -> tuple[float, float, str | None]:
        """Score a single node. Returns (final_score, coverage_ratio, snippet)."""
        node = self._nodes[nid]
        fields = self._search_fields[nid]
        title_norm: str = fields["title"]
        summary_norm: str = fields["summary"]
        extra_norm: str = fields["extra"]
        compact_blob: str = fields["compact"]
        doc_no_compact: str = fields["doc_no_compact"]
        node_sections: set[str] = fields["sections"]
        node_clauses: set[str] = fields["clauses"]

        norm_query: str = parsed["norm_query"]
        compact_query: str = parsed["compact_query"]
        circulars: list[str] = parsed["circulars"]
        sections: list[str] = parsed["sections"]
        clauses: list[str] = parsed["clauses"]
        concepts: list[tuple[str, ...]] = parsed["concepts"]

        body_norm = self._get_clean_body(nid) if use_body else ""
        score = 0.0
        snippet: str | None = None
        first_body_hit = -1
        exact_id_or_doc_hit = False

        # 1. Exact ID or doc_no match
        if compact_query:
            if compact_query == normalize_compact(nid):
                score += 140.0
                exact_id_or_doc_hit = True
            elif doc_no_compact and compact_query == doc_no_compact:
                score += 130.0
                exact_id_or_doc_hit = True
            elif len(compact_query) >= 4 and compact_query in doc_no_compact:
                score += 80.0
                exact_id_or_doc_hit = True

        # 2. Atomic circular numbers (e.g. "ว271", "ว453")
        total_weight = 0.0
        matched_weight = 0.0

        for ctok in circulars:
            w = 4.5
            total_weight += w
            # Strict digit boundary for circular number
            cnum = ctok[1:]
            pat = re.compile(rf"ว{re.escape(cnum)}(?!\d)")
            if doc_no_compact and pat.search(doc_no_compact):
                score += 95.0
                matched_weight += w
                exact_id_or_doc_hit = True
            elif pat.search(compact_blob):
                score += 55.0
                matched_weight += w
            elif body_norm:
                pos = _match_boundary_ref(body_norm, "ว", cnum)
                if pos != -1:
                    score += 18.0
                    matched_weight += w
                    if first_body_hit == -1:
                        first_body_hit = pos

        # 3. Atomic section references ("มาตรา 56")
        for sec in sections:
            w = 3.5
            total_weight += w
            sec_num = sec.split(" ", 1)[1]
            in_title = _match_boundary_ref(title_norm, "มาตรา", sec_num) != -1
            in_meta = sec in node_sections
            if in_title:
                score += 42.0
                matched_weight += w
            elif in_meta:
                score += 22.0
                matched_weight += w
            elif body_norm:
                pos = _match_boundary_ref(body_norm, "มาตรา", sec_num)
                if pos != -1:
                    score += 14.0
                    matched_weight += w
                    if first_body_hit == -1:
                        first_body_hit = pos

        # 4. Atomic clause references ("ข้อ 56")
        for cl in clauses:
            w = 3.5
            total_weight += w
            cl_num = cl.split(" ", 1)[1]
            in_title = _match_boundary_ref(title_norm, "ข้อ", cl_num) != -1
            in_summary = _match_boundary_ref(summary_norm, "ข้อ", cl_num) != -1
            in_meta = cl in node_clauses
            if in_title:
                score += 48.0
                matched_weight += w
            elif in_summary:
                score += 34.0
                matched_weight += w
            elif in_meta:
                score += 20.0
                matched_weight += w
            elif body_norm:
                pos = _match_boundary_ref(body_norm, "ข้อ", cl_num)
                if pos != -1:
                    score += 15.0
                    matched_weight += w
                    if first_body_hit == -1:
                        first_body_hit = pos

        # 5. IDF-weighted concept matching (no title+summary double-dipping)
        for variants, idf in zip(concepts, concept_idfs):
            total_weight += idf
            in_title = any(v in title_norm for v in variants)
            in_summary = any(v in summary_norm for v in variants)
            in_extra = any(v in extra_norm for v in variants)

            field_scores: list[float] = []
            if in_title:
                # Primary subject in title gets extra weight when the concept is rare (high IDF)
                title_mult = 22.0 if idf >= 3.0 else 15.0
                field_scores.append(title_mult * idf)
            if in_summary:
                field_scores.append(12.0 * idf)
            if in_extra:
                field_scores.append(6.5 * idf)

            if field_scores:
                best = max(field_scores)
                corroboration = 0.20 * (sum(field_scores) - best)
                score += best + corroboration
                matched_weight += idf
            elif body_norm:
                hit_pos = -1
                hit_count = 0
                for v in variants:
                    pos = body_norm.find(v)
                    if pos != -1:
                        if hit_pos == -1 or pos < hit_pos:
                            hit_pos = pos
                        hit_count += body_norm.count(v)
                if hit_pos != -1:
                    # Logarithmic TF boost rewards documents where the concept is central, not incidental
                    tf_boost = 1.0 + 0.40 * math.log1p(min(hit_count, 12))
                    score += 8.0 * idf * tf_boost
                    matched_weight += idf
                    if first_body_hit == -1:
                        first_body_hit = hit_pos

        # 6. Full exact phrase bonus (only when query has no stripped refs or phrase actually matches)
        if norm_query and len(norm_query) >= 4:
            if norm_query in title_norm:
                score += 45.0
            elif norm_query in summary_norm:
                score += 30.0
            elif body_norm and norm_query in body_norm:
                pos = body_norm.find(norm_query)
                score += 20.0
                if first_body_hit == -1:
                    first_body_hit = pos

        if score <= 0.0:
            return 0.0, 0.0, None

        # 7. Coverage ratio: reward documents matching ALL / high-IDF concepts, penalize partial noise
        if exact_id_or_doc_hit:
            coverage = 1.0
        elif total_weight > 0:
            coverage = min(1.0, matched_weight / total_weight)
        else:
            coverage = 1.0

        num_units = len(circulars) + len(sections) + len(clauses) + len(concepts)
        if num_units >= 2:
            if coverage >= 0.99:
                score *= 1.35
            else:
                # Smooth penalty so a single generic token like "e-bidding" cannot outrank the rare legal concept
                score *= 0.25 + 0.75 * (coverage ** 1.6)

        # 8. Status & Legal Hierarchy adjustments (applied only after relevance)
        node_status = node.get("status") or "active"
        if node_status == "active":
            score *= 1.15
        elif node_status == "amended":
            score *= 1.08
        elif node_status in ("cancelled", "superseded"):
            score *= 0.65

        score *= _hierarchy_multiplier(node)

        # 9. Extract clean body snippet if body matched
        if first_body_hit != -1 and body_norm:
            start = max(0, first_body_hit - 120)
            end = min(len(body_norm), first_body_hit + 240)
            snippet = body_norm[start:end].strip()
            if start > 0:
                snippet = "..." + snippet
            if end < len(body_norm):
                snippet = snippet + "..."

        return score, coverage, snippet

    def search_docs(
        self,
        query: str,
        *,
        status: str | None = None,
        category: str | None = None,
        doc_type: str | None = None,
        year_be: int | None = None,
        include_fulltext: bool = False,
        group_by_hierarchy: bool = False,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Search legal documents with IDF weighting, atomic legal refs, clean `.md` fulltext, and legal hierarchy."""
        self._reload_if_needed()
        limit = max(1, min(limit, 30))
        parsed = _parse_query(query)

        # Filter candidate nodes first
        candidate_ids: list[str] = []
        for nid, node in self._nodes.items():
            if status and (node.get("status") or "").lower() != status.lower():
                continue
            if category and normalize_text(node.get("category") or "") != normalize_text(category):
                continue
            if doc_type and normalize_text(node.get("doc_type") or "") != normalize_text(doc_type):
                continue
            if year_be is not None and node.get("year_be") != year_be:
                continue
            candidate_ids.append(nid)

        concept_idfs = self._compute_concept_idfs(candidate_ids, parsed["concepts"])

        # Pass 1: Metadata (or direct clean fulltext if requested)
        scored: list[tuple[float, float, str, str | None]] = []
        for nid in candidate_ids:
            sc, cov, snip = self._score_node(nid, parsed, concept_idfs, use_body=include_fulltext)
            if sc > 0:
                scored.append((sc, cov, nid, snip))

        # Auto-fallback to clean `.md` body search when metadata yields < 3 high-coverage hits
        # (e.g. "e-bidding ผู้ยื่นข้อเสนอรายเดียว" where ระเบียบฯ ข้อ 56 and ว 350 carry the phrase in body text)
        auto_fulltext_used = False
        high_cov_count = sum(1 for _, cov, _, _ in scored if cov >= 0.75)
        if not include_fulltext and high_cov_count < 3 and (
            parsed["concepts"] or parsed["clauses"] or parsed["sections"]
        ):
            auto_fulltext_used = True
            scored = []
            for nid in candidate_ids:
                sc, cov, snip = self._score_node(nid, parsed, concept_idfs, use_body=True)
                if sc > 0:
                    scored.append((sc, cov, nid, snip))

        # Relevance Gate: when strong multi-concept matches exist, prune low-coverage generic noise
        num_units = (
            len(parsed["circulars"])
            + len(parsed["sections"])
            + len(parsed["clauses"])
            + len(parsed["concepts"])
        )
        if num_units >= 2 and scored:
            max_cov = max(cov for _, cov, _, _ in scored)
            if max_cov >= 0.80:
                pruned = [item for item in scored if item[1] >= 0.45]
                if pruned:
                    scored = pruned

        scored.sort(
            key=lambda x: (
                -x[0],
                get_hierarchy_info(self._nodes[x[2]])[0],
                -(self._nodes[x[2]].get("year_be") or 0),
                x[2],
            )
        )

        results = []
        for sc, cov, nid, snippet in scored[:limit]:
            entry = self._format_node_brief(self._nodes[nid], score=sc)
            entry["match_coverage"] = round(cov, 2)
            if snippet:
                entry["fulltext_snippet"] = snippet
            results.append(entry)

        payload: dict[str, Any] = {
            "query": query,
            "parsed_refs": {
                "circulars": parsed["circulars"],
                "sections": parsed["sections"],
                "clauses": parsed["clauses"],
                "concepts": [c[0] for c in parsed["concepts"]],
            },
            "total_matches": len(scored),
            "returned": len(results),
            "auto_fulltext_fallback": auto_fulltext_used,
            "filters": {
                "status": status,
                "category": category,
                "doc_type": doc_type,
                "year_be": year_be,
                "include_fulltext": include_fulltext,
                "group_by_hierarchy": group_by_hierarchy,
            },
            "results": results,
        }

        if group_by_hierarchy:
            grouped: dict[str, list[dict[str, Any]]] = {}
            for tier_num in sorted(HIERARCHY_TIERS):
                tkey, _ = HIERARCHY_TIERS[tier_num]
                tier_items = [r for r in results if r["hierarchy_tier"] == tier_num]
                if tier_items:
                    grouped[tkey] = tier_items
            payload["by_hierarchy"] = grouped

        return payload

    def get_document(
        self,
        identifier: str,
        *,
        offset: int = 0,
        max_chars: int = 12000,
    ) -> dict[str, Any]:
        """Read full metadata and paginated markdown content of a document."""
        nid = self.resolve_node_id(identifier)
        if not nid:
            return {
                "found": False,
                "error": f"ไม่พบเอกสารที่ตรงกับ '{identifier}' กรุณาลองใช้ search_legal_docs เพื่อค้นหา ID ก่อน",
            }

        node = self._nodes[nid]
        fpath = self._safe_vault_file(node.get("vault_path") or "")
        content = ""
        total_chars = 0
        has_more = False
        next_offset = None

        if fpath:
            full_text = fpath.read_text(encoding="utf-8", errors="ignore")
            total_chars = len(full_text)
            safe_offset = max(0, min(offset, total_chars))
            safe_max = max(500, min(max_chars, 40000))
            content = full_text[safe_offset : safe_offset + safe_max]
            if safe_offset + safe_max < total_chars:
                has_more = True
                next_offset = safe_offset + safe_max

        result = self._format_node_brief(node)
        result.update(
            {
                "found": True,
                "key_points": node.get("key_points") or [],
                "practical_notes": node.get("practical_notes") or [],
                "cites_sections": node.get("cites_sections") or [],
                "cites_clauses": node.get("cites_clauses") or [],
                "cites_circulars": node.get("cites_circulars") or [],
                "amends": node.get("amends") or [],
                "amended_by": node.get("amended_by") or [],
                "amendment_details": node.get("amendment_details") or [],
                "supersedes": node.get("supersedes") or [],
                "superseded_by": node.get("superseded_by") or [],
                "related": node.get("related") or [],
                "content_pagination": {
                    "offset": offset,
                    "returned_chars": len(content),
                    "total_chars": total_chars,
                    "has_more": has_more,
                    "next_offset": next_offset,
                },
                "content": content,
            }
        )
        return result

    def check_legal_status(self, identifier_or_query: str) -> dict[str, Any]:
        """Check whether a law/circular is active, amended, superseded, or cancelled, with full chain."""
        self._reload_if_needed()
        nid = self.resolve_node_id(identifier_or_query)
        matched_ids: list[str] = []
        if nid:
            matched_ids.append(nid)
        else:
            search_res = self.search_docs(identifier_or_query, limit=3)
            matched_ids = [r["id"] for r in search_res["results"]]

        if not matched_ids:
            return {
                "found": False,
                "query": identifier_or_query,
                "message": "ไม่พบเอกสารที่ตรงกับคำค้นในคลังกฎหมาย",
            }

        def summarize_ref(ref_id: str) -> dict[str, Any]:
            n = self._nodes.get(ref_id)
            if not n:
                return {"id": ref_id, "title": "(ไม่พบโหนดในกราฟ)"}
            return {
                "id": ref_id,
                "title": n.get("title"),
                "doc_no": n.get("doc_no") or "",
                "year_be": n.get("year_be"),
                "effective_date": n.get("effective_date") or "",
                "status": n.get("status"),
                "amendment_details": n.get("amendment_details") or [],
            }

        reports = []
        for mid in matched_ids:
            node = self._nodes[mid]
            status = node.get("status") or "active"
            amended_by = [summarize_ref(x) for x in (node.get("amended_by") or [])]
            superseded_by = [summarize_ref(x) for x in (node.get("superseded_by") or [])]
            amends = [summarize_ref(x) for x in (node.get("amends") or [])]
            supersedes = [summarize_ref(x) for x in (node.get("supersedes") or [])]

            verdict = "ใช้บังคับได้ตามปกติ"
            if status == "cancelled":
                verdict = "ห้ามนำไปอ้างอิงเป็นกฎหมายปัจจุบัน — เอกสารนี้ถูกยกเลิกแล้ว"
            elif status == "superseded":
                verdict = "ถูกแทนที่โดยฉบับใหม่แล้ว — ต้องอ้างอิงฉบับที่แทนที่"
            elif status == "amended":
                verdict = "ยังมีผลบังคับใช้ แต่ต้องอ่านควบคู่กับฉบับแก้ไขเพิ่มเติม"

            reports.append(
                {
                    "id": mid,
                    "title": node.get("title"),
                    "doc_no": node.get("doc_no") or "",
                    "year_be": node.get("year_be"),
                    "effective_date": node.get("effective_date") or "",
                    "status": status,
                    "status_label": STATUS_LABELS.get(status, status),
                    "verdict": verdict,
                    "cancelled_reason": node.get("cancelled_reason") or "",
                    "override_applied": bool(node.get("override_applied")),
                    "override_reason": node.get("override_reason") or "",
                    "stale_warnings": node.get("stale_warnings") or [],
                    "amended_by": amended_by,
                    "superseded_by": superseded_by,
                    "amends": amends,
                    "supersedes": supersedes,
                }
            )

        return {
            "found": True,
            "query": identifier_or_query,
            "reports": reports,
        }

    def search_by_section(
        self, section: str, *, include_inactive: bool = False, limit: int = 25
    ) -> dict[str, Any]:
        """Find all documents citing a specific section of the Procurement Act, sorted by legal hierarchy."""
        self._reload_if_needed()
        limit = max(1, min(limit, 50))
        norm_sec = normalize_section_query(section)
        sections_hub: dict[str, dict[str, list[str]]] = self._graph.get("hubs", {}).get(
            "sections", {}
        )

        matched_key: str | None = None
        for k in sections_hub:
            if normalize_text(k) == norm_sec or normalize_compact(k) == normalize_compact(norm_sec):
                matched_key = k
                break

        if not matched_key:
            suggestions = [k for k in sections_hub if norm_sec in normalize_text(k)][:10]
            return {
                "found": False,
                "section_query": section,
                "normalized": norm_sec,
                "suggestions": suggestions,
            }

        bucket = sections_hub[matched_key]
        active_ids = [nid for nid in bucket.get("active", []) if nid in self._nodes]
        inactive_ids = [nid for nid in bucket.get("inactive", []) if nid in self._nodes]

        def _hier_sort(nid: str) -> tuple[int, int, str]:
            n = self._nodes[nid]
            return (get_hierarchy_info(n)[0], -(n.get("year_be") or 0), nid)

        active_ids.sort(key=_hier_sort)
        inactive_ids.sort(key=_hier_sort)

        return {
            "found": True,
            "section": matched_key,
            "active_count": len(active_ids),
            "inactive_count": len(inactive_ids),
            "active_docs": [self._format_node_brief(self._nodes[nid]) for nid in active_ids[:limit]],
            "inactive_docs": (
                [self._format_node_brief(self._nodes[nid]) for nid in inactive_ids[:limit]]
                if include_inactive
                else []
            ),
        }

    def search_by_clause(
        self, clause: str, *, include_inactive: bool = False, limit: int = 25
    ) -> dict[str, Any]:
        """Find all documents citing a specific clause of the 2560 Procurement Regulation (e.g. ข้อ 56)."""
        self._reload_if_needed()
        limit = max(1, min(limit, 50))
        norm_cl = normalize_clause_query(clause)
        matched_ids = self._clause_index.get(norm_cl, [])

        if not matched_ids:
            suggestions = sorted(
                k for k in self._clause_index if norm_cl in k or normalize_text(clause) in k
            )[:10]
            return {
                "found": False,
                "clause_query": clause,
                "normalized": norm_cl,
                "suggestions": suggestions,
            }

        active_ids: list[str] = []
        inactive_ids: list[str] = []
        for nid in matched_ids:
            node = self._nodes[nid]
            if (node.get("status") or "active") in ("active", "amended"):
                active_ids.append(nid)
            else:
                inactive_ids.append(nid)

        def _hier_sort(nid: str) -> tuple[int, int, str]:
            n = self._nodes[nid]
            return (get_hierarchy_info(n)[0], -(n.get("year_be") or 0), nid)

        active_ids.sort(key=_hier_sort)
        inactive_ids.sort(key=_hier_sort)

        return {
            "found": True,
            "clause": norm_cl,
            "active_count": len(active_ids),
            "inactive_count": len(inactive_ids),
            "active_docs": [self._format_node_brief(self._nodes[nid]) for nid in active_ids[:limit]],
            "inactive_docs": (
                [self._format_node_brief(self._nodes[nid]) for nid in inactive_ids[:limit]]
                if include_inactive
                else []
            ),
        }

    def search_by_topic(
        self, topic: str | None = None, *, include_inactive: bool = False, limit: int = 20
    ) -> dict[str, Any]:
        """List all topic hubs or retrieve documents under a specific topic."""
        self._reload_if_needed()
        topics_hub: dict[str, dict[str, list[str]]] = self._graph.get("hubs", {}).get(
            "topics", {}
        )

        if not topic or not topic.strip():
            summary = [
                {
                    "topic": k,
                    "active_count": len(v.get("active", [])),
                    "inactive_count": len(v.get("inactive", [])),
                }
                for k, v in sorted(
                    topics_hub.items(),
                    key=lambda kv: -len(kv[1].get("active", [])),
                )
            ]
            return {"total_topics": len(summary), "topics": summary}

        norm_q = normalize_text(topic)
        matched_keys = [k for k in topics_hub if norm_q == normalize_text(k)]
        if not matched_keys:
            matched_keys = [k for k in topics_hub if norm_q in normalize_text(k)]

        if not matched_keys:
            return {
                "found": False,
                "topic_query": topic,
                "available_topics": list(topics_hub.keys()),
            }

        key = matched_keys[0]
        bucket = topics_hub[key]
        active_ids = [nid for nid in bucket.get("active", []) if nid in self._nodes]
        inactive_ids = [nid for nid in bucket.get("inactive", []) if nid in self._nodes]
        limit = max(1, min(limit, 50))

        def _hier_sort(nid: str) -> tuple[int, int, str]:
            n = self._nodes[nid]
            return (get_hierarchy_info(n)[0], -(n.get("year_be") or 0), nid)

        active_ids.sort(key=_hier_sort)
        inactive_ids.sort(key=_hier_sort)

        return {
            "found": True,
            "topic": key,
            "other_matching_topics": matched_keys[1:],
            "active_count": len(active_ids),
            "inactive_count": len(inactive_ids),
            "active_docs": [self._format_node_brief(self._nodes[nid]) for nid in active_ids[:limit]],
            "inactive_docs": (
                [self._format_node_brief(self._nodes[nid]) for nid in inactive_ids[:limit]]
                if include_inactive
                else []
            ),
        }

    def get_related_docs(
        self,
        identifier: str,
        *,
        query: str | None = None,
        include_inactive: bool = False,
        limit: int = 8,
    ) -> dict[str, Any]:
        """Traverse legal synapses with optional query-guided ranking, inactive pruning, and stop hints."""
        self._reload_if_needed()
        limit = max(1, min(limit, 30))
        nid = self.resolve_node_id(identifier)
        if not nid:
            return {"found": False, "error": f"ไม่พบเอกสาร '{identifier}'"}

        node = self._nodes[nid]

        def resolve_list(ids: list[str]) -> list[dict[str, Any]]:
            out = []
            for ref in ids:
                if ref in self._nodes:
                    out.append(self._format_node_brief(self._nodes[ref]))
                else:
                    out.append({"id": ref, "title": "(external/unresolved)"})
            return out

        amends = resolve_list(node.get("amends") or [])
        amended_by = resolve_list(node.get("amended_by") or [])
        supersedes = resolve_list(node.get("supersedes") or [])
        superseded_by = resolve_list(node.get("superseded_by") or [])

        raw_related: list[str] = list(dict.fromkeys(node.get("related") or []))
        related_total = len(raw_related)
        resolved_related_ids: list[str] = []
        unresolved_related: list[dict[str, Any]] = []
        hidden_inactive = 0

        for ref in raw_related:
            if ref in self._nodes:
                st = (self._nodes[ref].get("status") or "active").lower()
                if not include_inactive and st in ("cancelled", "superseded"):
                    hidden_inactive += 1
                    continue
                resolved_related_ids.append(ref)
            else:
                unresolved_related.append({"id": ref, "title": "(external/unresolved)"})

        related_items: list[dict[str, Any]] = []
        related_matched_count = 0
        q_clean = (query or "").strip()

        if q_clean and resolved_related_ids:
            parsed = _parse_query(q_clean)
            concept_idfs = self._compute_concept_idfs(resolved_related_ids, parsed["concepts"])
            scored: list[tuple[float, float, str, str | None]] = []
            for ref in resolved_related_ids:
                sc, cov, snip = self._score_node(ref, parsed, concept_idfs, use_body=False)
                scored.append((sc, cov, ref, snip))

            positive_count = sum(1 for sc, _, _, _ in scored if sc > 0)
            if positive_count < min(3, len(resolved_related_ids)) and (
                parsed["concepts"] or parsed["clauses"] or parsed["sections"]
            ):
                scored = []
                for ref in resolved_related_ids:
                    sc, cov, snip = self._score_node(ref, parsed, concept_idfs, use_body=True)
                    scored.append((sc, cov, ref, snip))

            scored.sort(
                key=lambda x: (
                    -x[0],
                    0 if (self._nodes[x[2]].get("status") or "active") in ("active", "amended") else 1,
                    get_hierarchy_info(self._nodes[x[2]])[0],
                    -(self._nodes[x[2]].get("year_be") or 0),
                    x[2],
                )
            )
            related_matched_count = sum(1 for sc, _, _, _ in scored if sc > 0)
            for sc, _cov, ref, snip in scored[:limit]:
                item = self._format_node_brief(self._nodes[ref], score=sc if sc > 0 else None)
                if snip:
                    item["snippet"] = snip
                related_items.append(item)
        else:
            resolved_related_ids.sort(
                key=lambda ref: (
                    0 if (self._nodes[ref].get("status") or "active") in ("active", "amended") else 1,
                    get_hierarchy_info(self._nodes[ref])[0],
                    -(self._nodes[ref].get("year_be") or 0),
                    ref,
                )
            )
            for ref in resolved_related_ids[:limit]:
                related_items.append(self._format_node_brief(self._nodes[ref]))

        if len(related_items) < limit and unresolved_related:
            related_items.extend(unresolved_related[: limit - len(related_items)])

        recommended_next: list[dict[str, Any]] = []
        for item in superseded_by:
            recommended_next.append(
                {
                    "id": item["id"],
                    "title": item.get("title", ""),
                    "priority": "mandatory_supersession",
                    "reason": "เอกสารถูกยกเลิก/แทนที่ ต้องตามไปอ่านฉบับที่แทนที่",
                }
            )
        for item in amended_by:
            recommended_next.append(
                {
                    "id": item["id"],
                    "title": item.get("title", ""),
                    "priority": "mandatory_amendment",
                    "reason": "เอกสารถูกแก้ไขเพิ่มเติม ต้องอ่านควบคู่กับฉบับแก้ไข",
                }
            )
        if q_clean:
            for item in related_items:
                if item.get("score") and item.get("status") in ("active", "amended"):
                    recommended_next.append(
                        {
                            "id": item["id"],
                            "title": item.get("title", ""),
                            "priority": "query_matched_related",
                            "score": item["score"],
                            "reason": "เอกสารเกี่ยวข้องที่ตรงกับคำถาม",
                        }
                    )
                    if sum(1 for r in recommended_next if r["priority"] == "query_matched_related") >= 3:
                        break

        if superseded_by or amended_by:
            stop_hint = "แนะนำให้เรียก resolve_legal_chain เพื่อไล่สายการแก้ไข/ยกเลิกให้จบในครั้งเดียว"
        elif q_clean and related_matched_count == 0:
            stop_hint = "ไม่พบเอกสารเกี่ยวข้องที่ตรงกับคำถามเพิ่มเติม — สามารถหยุดการไล่สายจากโหนดนี้ได้"
        else:
            stop_hint = "เอกสารนี้ไม่มีฉบับแก้ไข/ยกเลิกต่อ หากได้หลักกฎหมายและแนวปฏิบัติครบแล้วให้หยุดการไล่สาย"

        return {
            "found": True,
            "source": self._format_node_brief(node),
            "query": q_clean or None,
            "amends": amends,
            "amended_by": amended_by,
            "supersedes": supersedes,
            "superseded_by": superseded_by,
            "related_total": related_total,
            "related_returned": len(related_items),
            "related_hidden_inactive": hidden_inactive,
            "related_matched_count": related_matched_count if q_clean else None,
            "related": related_items,
            "recommended_next": recommended_next,
            "stop_hint": stop_hint,
            "cites_sections": node.get("cites_sections") or [],
            "cites_circulars": node.get("cites_circulars") or [],
        }

    def resolve_legal_chain(
        self,
        identifier: str,
        *,
        max_depth: int = 5,
    ) -> dict[str, Any]:
        """Deterministically traverse forward lifecycle edges (superseded_by, amended_by) with cycle protection.

        Solves the full amendment/supersession chain in one bounded call so the AI does not hop blindly.
        """
        self._reload_if_needed()
        max_depth = max(1, min(max_depth, 10))
        start_id = self.resolve_node_id(identifier)
        if not start_id:
            return {"found": False, "error": f"ไม่พบเอกสาร '{identifier}'"}

        source_node = self._nodes[start_id]
        visited: set[str] = {start_id}
        cycle_detected = False
        truncated = False
        max_depth_reached = 0
        traversal_steps: list[dict[str, Any]] = []

        # BFS over forward lifecycle edges: superseded_by first, then amended_by
        queue: list[tuple[str, int]] = [(start_id, 0)]
        supersession_ids: list[str] = [start_id]
        supersession_terminal_ids: list[str] = []
        amendment_records: list[dict[str, Any]] = []
        seen_amendment_pairs: set[tuple[str, str]] = set()

        while queue:
            curr_id, depth = queue.pop(0)
            curr_node = self._nodes.get(curr_id)
            if not curr_node:
                continue

            sup_targets = [x for x in (curr_node.get("superseded_by") or []) if x in self._nodes]
            amd_targets = [x for x in (curr_node.get("amended_by") or []) if x in self._nodes]

            if not sup_targets and curr_id in supersession_ids:
                if curr_id not in supersession_terminal_ids:
                    supersession_terminal_ids.append(curr_id)

            if depth >= max_depth:
                if sup_targets or amd_targets:
                    truncated = True
                if curr_id in supersession_ids and curr_id not in supersession_terminal_ids:
                    supersession_terminal_ids.append(curr_id)
                continue

            for target_id in sup_targets:
                t_node = self._nodes[target_id]
                traversal_steps.append(
                    {
                        "from_id": curr_id,
                        "relation": "superseded_by",
                        "to_id": target_id,
                        "depth": depth + 1,
                        "to_status": t_node.get("status") or "active",
                        "to_title": t_node.get("title") or "",
                        "to_doc_no": t_node.get("doc_no") or "",
                        "effective_date": t_node.get("effective_date") or "",
                    }
                )
                if target_id in visited:
                    cycle_detected = True
                    continue
                visited.add(target_id)
                max_depth_reached = max(max_depth_reached, depth + 1)
                if target_id not in supersession_ids:
                    supersession_ids.append(target_id)
                queue.append((target_id, depth + 1))

            for target_id in amd_targets:
                t_node = self._nodes[target_id]
                traversal_steps.append(
                    {
                        "from_id": curr_id,
                        "relation": "amended_by",
                        "to_id": target_id,
                        "depth": depth + 1,
                        "to_status": t_node.get("status") or "active",
                        "to_title": t_node.get("title") or "",
                        "to_doc_no": t_node.get("doc_no") or "",
                        "effective_date": t_node.get("effective_date") or "",
                        "amendment_details": t_node.get("amendment_details") or [],
                    }
                )
                pair = (curr_id, target_id)
                if pair not in seen_amendment_pairs:
                    seen_amendment_pairs.add(pair)
                    brief = self._format_node_brief(t_node)
                    brief["amends_target"] = curr_id
                    brief["amendment_details"] = t_node.get("amendment_details") or []
                    amendment_records.append(brief)
                if target_id in visited:
                    cycle_detected = True
                    continue
                visited.add(target_id)
                max_depth_reached = max(max_depth_reached, depth + 1)
                queue.append((target_id, depth + 1))

        # Determine effective_current_docs: active/amended terminal base docs + their active/amended amendments
        effective_ids: list[str] = []
        active_bases = [
            tid
            for tid in supersession_terminal_ids
            if (self._nodes[tid].get("status") or "active") in ("active", "amended")
        ]
        for bid in active_bases:
            if bid not in effective_ids:
                effective_ids.append(bid)

        # Include active/amended amendments reachable from active bases (or from start if start is active/amended)
        if active_bases:
            amd_queue = list(active_bases)
            amd_seen = set(active_bases)
            while amd_queue:
                cid = amd_queue.pop(0)
                cnode = self._nodes.get(cid)
                if not cnode:
                    continue
                for aid in cnode.get("amended_by") or []:
                    if aid not in self._nodes or aid in amd_seen:
                        continue
                    amd_seen.add(aid)
                    ast = (self._nodes[aid].get("status") or "active").lower()
                    if ast in ("active", "amended"):
                        if aid not in effective_ids:
                            effective_ids.append(aid)
                        amd_queue.append(aid)
                    elif ast == "superseded":
                        # Follow superseded amendment to its replacement if active
                        for rep in self._nodes[aid].get("superseded_by") or []:
                            if rep in self._nodes and rep not in amd_seen:
                                amd_seen.add(rep)
                                if (self._nodes[rep].get("status") or "active") in ("active", "amended"):
                                    if rep not in effective_ids:
                                        effective_ids.append(rep)
                                    amd_queue.append(rep)

        effective_current_docs = []
        for eid in effective_ids:
            enode = self._nodes[eid]
            brief = self._format_node_brief(enode)
            brief["amendment_details"] = enode.get("amendment_details") or []
            effective_current_docs.append(brief)

        supersession_path = [self._format_node_brief(self._nodes[sid]) for sid in supersession_ids]
        amendment_records.sort(key=lambda r: (r.get("year_be") or 0, r.get("id") or ""))

        source_status = (source_node.get("status") or "active").lower()
        is_source_still_effective = source_status in ("active", "amended")

        if source_status == "cancelled" and not effective_current_docs:
            verdict = "ห้ามนำไปอ้างอิงเป็นกฎหมายปัจจุบัน — เอกสารถูกยกเลิกแล้วและไม่มีฉบับแทนที่"
        elif source_status in ("superseded", "cancelled") and effective_current_docs:
            verdict = "เอกสารถูกยกเลิก/แทนที่แล้ว — ให้ใช้อ้างอิงเอกสารใน effective_current_docs แทน"
        elif source_status == "amended" and len(effective_current_docs) > 1:
            verdict = "เอกสารยังมีผลบังคับใช้แต่มีการแก้ไขเพิ่มเติม — ต้องอ่านควบคู่กับฉบับแก้ไขทั้งหมดใน effective_current_docs"
        else:
            verdict = "เอกสารมีผลบังคับใช้เป็นปัจจุบันสมบูรณ์ — ไม่มีการแก้ไขหรือยกเลิกต่อ"

        if truncated:
            stop_reason = f"หยุดที่ความลึกสูงสุด max_depth={max_depth} (อาจมีสายเชื่อมโยงต่ออีก)"
        elif cycle_detected:
            stop_reason = "หยุดอัตโนมัติเนื่องจากตรวจพบการอ้างอิงวนซ้ำ (cycle protection)"
        else:
            stop_reason = "ถึงโหนดปลายทางที่มีผลบังคับใช้ครบถ้วนแล้ว — ไม่ต้องไล่สายสถานะกฎหมายต่อ"

        return {
            "found": True,
            "source": self._format_node_brief(source_node),
            "verdict": verdict,
            "is_source_still_effective": is_source_still_effective,
            "effective_current_docs": effective_current_docs,
            "supersession_path": supersession_path,
            "amendments": amendment_records,
            "traversal_steps": traversal_steps,
            "stats": {
                "max_depth": max_depth,
                "max_depth_reached": max_depth_reached,
                "nodes_visited": len(visited),
                "cycle_detected": cycle_detected,
                "truncated": truncated,
            },
            "stop_reason": stop_reason,
        }

    def list_guides(self) -> dict[str, Any]:
        """List all curated Master Guides in `02_บทวิเคราะห์และคู่มือ`."""
        self._reload_if_needed()
        guides = [
            self._format_node_brief(node)
            for node in self._nodes.values()
            if node.get("doc_type") == "บทวิเคราะห์และคู่มือ"
            or node.get("category") == "02_บทวิเคราะห์และคู่มือ"
        ]
        guides.sort(key=lambda g: (-(g.get("year_be") or 0), g.get("title") or ""))
        return {
            "total_guides": len(guides),
            "guides": guides,
        }

    def get_brain_status(self, *, changelog_lines: int = 15) -> dict[str, Any]:
        """Return brain metadata, document counts, and recent legal changelog entries."""
        self._reload_if_needed()
        statuses: dict[str, int] = {}
        doc_types: dict[str, int] = {}
        categories: dict[str, int] = {}
        for node in self._nodes.values():
            st = node.get("status") or "active"
            dt = node.get("doc_type") or "unknown"
            cat = node.get("category") or "unknown"
            statuses[st] = statuses.get(st, 0) + 1
            doc_types[dt] = doc_types.get(dt, 0) + 1
            categories[cat] = categories.get(cat, 0) + 1

        changelog_excerpt = ""
        changelog_path = self._safe_vault_file("00_MOC/LEGAL_CHANGELOG.md")
        if changelog_path:
            lines = changelog_path.read_text(encoding="utf-8", errors="ignore").splitlines()
            table_rows = [ln for ln in lines if ln.startswith("| `")]
            changelog_excerpt = "\n".join(table_rows[: max(1, min(changelog_lines, 50))])

        return {
            "brain_dir": str(self.brain_dir),
            "version": self._graph.get("version"),
            "built_at": self._graph.get("built_at"),
            "total_nodes": len(self._nodes),
            "by_status": statuses,
            "by_doc_type": doc_types,
            "by_category": categories,
            "amendment_chains_count": len(self._graph.get("chains", {}).get("amendments", [])),
            "supersession_chains_count": len(
                self._graph.get("chains", {}).get("supersessions", [])
            ),
            "recent_changelog": changelog_excerpt,
        }
