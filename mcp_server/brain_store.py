"""Core data store and search engine for the Neuro-Link Legal Brain.

Reads `99_System/neuro_graph.json` and markdown notes from the `gprocurement-brain`
vault (or local `vault/` directory) with automatic mtime-based hot reload.
"""

from __future__ import annotations

import json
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
        self._search_blobs: dict[str, tuple[str, str]] = {}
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
        self._search_blobs = {}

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
                # Also index short circular numbers like "ว271", "ว719"
                for m in re.finditer(r"ว\s*([0-9๐-๙]+)", doc_no):
                    short_key = f"ว{m.group(1).translate(THAI_DIGITS)}"
                    self._doc_no_index.setdefault(short_key, []).append(nid)

            meta_parts = [
                nid,
                doc_no,
                node.get("title") or "",
                node.get("summary_1line") or "",
                " ".join(node.get("key_points") or []),
                " ".join(node.get("practical_notes") or []),
                " ".join(node.get("topics") or []),
                " ".join(node.get("cites_sections") or []),
                " ".join(node.get("cites_clauses") or []),
                " ".join(node.get("cites_circulars") or []),
            ]
            norm_blob = normalize_text(" ".join(meta_parts))
            compact_blob = normalize_compact(f"{nid} {doc_no} {node.get('title') or ''}")
            self._search_blobs[nid] = (norm_blob, compact_blob)

        self._mtime = current_mtime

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
        item: dict[str, Any] = {
            "id": node.get("id"),
            "title": node.get("title"),
            "doc_no": node.get("doc_no") or "",
            "doc_type": node.get("doc_type") or "",
            "category": node.get("category") or "",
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
            # Prefer active/amended over cancelled/superseded, and newest year_be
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

    def search_docs(
        self,
        query: str,
        *,
        status: str | None = None,
        category: str | None = None,
        doc_type: str | None = None,
        year_be: int | None = None,
        include_fulltext: bool = False,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Search legal documents across metadata (and optionally full markdown text)."""
        self._reload_if_needed()
        limit = max(1, min(limit, 30))
        norm_query = normalize_text(query)
        compact_query = normalize_compact(query)
        tokens = [t for t in re.split(r"[\s,;/]+", norm_query) if len(t) >= 2]
        if not tokens and norm_query:
            tokens = [norm_query]

        # Extract circular pattern if present (e.g. "ว 271" -> "ว271")
        circular_tokens = [
            f"ว{m.group(1)}" for m in re.finditer(r"ว\s*(\d+)", norm_query)
        ]

        scored: list[tuple[float, str, str | None]] = []

        for nid, node in self._nodes.items():
            if status and (node.get("status") or "").lower() != status.lower():
                continue
            if category and normalize_text(node.get("category") or "") != normalize_text(category):
                continue
            if doc_type and normalize_text(node.get("doc_type") or "") != normalize_text(doc_type):
                continue
            if year_be is not None and node.get("year_be") != year_be:
                continue

            score = 0.0
            snippet: str | None = None
            norm_blob, compact_blob = self._search_blobs[nid]

            # Exact ID or doc_no match
            if compact_query:
                doc_no_compact = normalize_compact(node.get("doc_no") or "")
                if compact_query == normalize_compact(nid):
                    score += 120.0
                elif doc_no_compact and compact_query == doc_no_compact:
                    score += 110.0
                elif compact_query in compact_blob:
                    score += 45.0

            # Circular number match (e.g. "ว271")
            for ctok in circular_tokens:
                if ctok in compact_blob:
                    score += 60.0

            # Full phrase match
            title_norm = normalize_text(node.get("title") or "")
            summary_norm = normalize_text(node.get("summary_1line") or "")
            if norm_query:
                if norm_query in title_norm:
                    score += 50.0
                if norm_query in summary_norm:
                    score += 35.0
                elif norm_query in norm_blob:
                    score += 20.0

            # Token matching
            if tokens:
                matched_tokens = 0
                for tok in tokens:
                    tok_hit = False
                    if tok in title_norm:
                        score += 14.0
                        tok_hit = True
                    if tok in summary_norm:
                        score += 10.0
                        tok_hit = True
                    if not tok_hit and tok in norm_blob:
                        score += 5.0
                        tok_hit = True
                    if tok_hit:
                        matched_tokens += 1
                if matched_tokens == len(tokens) and len(tokens) > 1:
                    score += 15.0

            # Optional full-text search
            if include_fulltext and (score == 0.0 or len(scored) < limit * 2):
                ft_score, ft_snippet = self._search_fulltext(node, norm_query, tokens)
                if ft_score > 0:
                    score += ft_score
                    snippet = ft_snippet

            if score <= 0:
                continue

            # Ranking adjustments: prefer active/amended & curated guides
            node_status = node.get("status") or "active"
            if node_status == "active":
                score *= 1.15
            elif node_status == "amended":
                score *= 1.05
            elif node_status in ("cancelled", "superseded"):
                score *= 0.70

            if node.get("doc_type") == "บทวิเคราะห์และคู่มือ":
                score *= 1.12

            scored.append((score, nid, snippet))

        scored.sort(
            key=lambda x: (-x[0], -(self._nodes[x[1]].get("year_be") or 0), x[1])
        )

        results = []
        for sc, nid, snippet in scored[:limit]:
            entry = self._format_node_brief(self._nodes[nid], score=sc)
            if snippet:
                entry["fulltext_snippet"] = snippet
            results.append(entry)

        return {
            "query": query,
            "total_matches": len(scored),
            "returned": len(results),
            "filters": {
                "status": status,
                "category": category,
                "doc_type": doc_type,
                "year_be": year_be,
                "include_fulltext": include_fulltext,
            },
            "results": results,
        }

    def _search_fulltext(
        self, node: dict[str, Any], norm_query: str, tokens: list[str]
    ) -> tuple[float, str | None]:
        fpath = self._safe_vault_file(node.get("vault_path") or "")
        if not fpath:
            return 0.0, None
        try:
            raw_text = fpath.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return 0.0, None

        norm_body = normalize_text(raw_text)
        score = 0.0
        hit_pos = -1

        if norm_query and norm_query in norm_body:
            score += 18.0
            hit_pos = norm_body.find(norm_query)
        else:
            hits = 0
            for tok in tokens:
                pos = norm_body.find(tok)
                if pos != -1:
                    hits += 1
                    if hit_pos == -1:
                        hit_pos = pos
            if tokens and hits == len(tokens):
                score += 10.0 + hits * 2.0
            elif hits >= max(1, (len(tokens) + 1) // 2):
                score += hits * 2.5

        if score <= 0 or hit_pos == -1:
            return 0.0, None

        start = max(0, hit_pos - 120)
        end = min(len(norm_body), hit_pos + 240)
        snippet = norm_body[start:end].strip()
        if start > 0:
            snippet = "..." + snippet
        if end < len(norm_body):
            snippet = snippet + "..."
        return score, snippet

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
        """Find all documents citing a specific section of the Procurement Act."""
        self._reload_if_needed()
        limit = max(1, min(limit, 50))
        norm_sec = normalize_section_query(section)
        sections_hub: dict[str, dict[str, list[str]]] = self._graph.get("hubs", {}).get(
            "sections", {}
        )

        # Match exact or normalized key
        matched_key: str | None = None
        for k in sections_hub:
            if normalize_text(k) == norm_sec or normalize_compact(k) == normalize_compact(norm_sec):
                matched_key = k
                break

        if not matched_key:
            # Suggest close matches
            suggestions = [
                k for k in sections_hub if norm_sec in normalize_text(k)
            ][:10]
            return {
                "found": False,
                "section_query": section,
                "normalized": norm_sec,
                "suggestions": suggestions,
            }

        bucket = sections_hub[matched_key]
        active_ids = bucket.get("active", [])
        inactive_ids = bucket.get("inactive", [])

        active_docs = [
            self._format_node_brief(self._nodes[nid])
            for nid in active_ids[:limit]
            if nid in self._nodes
        ]
        inactive_docs = (
            [
                self._format_node_brief(self._nodes[nid])
                for nid in inactive_ids[:limit]
                if nid in self._nodes
            ]
            if include_inactive
            else []
        )

        return {
            "found": True,
            "section": matched_key,
            "active_count": len(active_ids),
            "inactive_count": len(inactive_ids),
            "active_docs": active_docs,
            "inactive_docs": inactive_docs,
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
        active_ids = bucket.get("active", [])
        inactive_ids = bucket.get("inactive", [])
        limit = max(1, min(limit, 50))

        return {
            "found": True,
            "topic": key,
            "other_matching_topics": matched_keys[1:],
            "active_count": len(active_ids),
            "inactive_count": len(inactive_ids),
            "active_docs": [
                self._format_node_brief(self._nodes[nid])
                for nid in active_ids[:limit]
                if nid in self._nodes
            ],
            "inactive_docs": (
                [
                    self._format_node_brief(self._nodes[nid])
                    for nid in inactive_ids[:limit]
                    if nid in self._nodes
                ]
                if include_inactive
                else []
            ),
        }

    def get_related_docs(self, identifier: str) -> dict[str, Any]:
        """Traverse legal synapses (amends, amended_by, supersedes, superseded_by, related)."""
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

        return {
            "found": True,
            "source": self._format_node_brief(node),
            "amends": resolve_list(node.get("amends") or []),
            "amended_by": resolve_list(node.get("amended_by") or []),
            "supersedes": resolve_list(node.get("supersedes") or []),
            "superseded_by": resolve_list(node.get("superseded_by") or []),
            "related": resolve_list(node.get("related") or []),
            "cites_sections": node.get("cites_sections") or [],
            "cites_circulars": node.get("cites_circulars") or [],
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
