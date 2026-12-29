"""Layer 2 swappable AI Legal Linker (OpenAI-compatible: Typhoon / OpenRouter / Gemini).

Default provider is Typhoon 2.5 (free with existing TYPHOON_API_KEY).
Strictly grounds all document relations against the canonical catalog IDs and
CONTROLLED_TOPICS so the AI never hallucinates broken [[wikilinks]].
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None  # type: ignore

from .models import (
    CONTROLLED_TOPICS,
    CONTROLLED_TOPIC_SET,
    BrainConfig,
    Neuron,
    write_text_atomic,
)

logger = logging.getLogger(__name__)

PROVIDER_DEFAULTS: Dict[str, Tuple[str, str, str]] = {
    # provider: (env_key_name, base_url, default_model)
    "typhoon": (
        "TYPHOON_API_KEY",
        "https://api.opentyphoon.ai/v1",
        "typhoon-v2.5-30b-a3b-instruct",
    ),
    "openrouter": (
        "OPENROUTER_API_KEY",
        "https://openrouter.ai/api/v1",
        "openrouter/free",
    ),
    "gemini": (
        "GEMINI_API_KEY",
        "https://generativelanguage.googleapis.com/v1beta/openai/",
        "gemini-2.5-flash",
    ),
}

SYSTEM_PROMPT = """คุณคือผู้เชี่ยวชาญกฎหมายจัดซื้อจัดจ้างและการบริหารพัสดุภาครัฐของไทย (พ.ร.บ. พ.ศ. 2560, กฎกระทรวง, ระเบียบกระทรวงการคลัง, หนังสือเวียน)
หน้าที่ของคุณคือวิเคราะห์เอกสารกฎหมาย 1 ฉบับ แล้วตอบเป็น JSON ล้วนๆ เท่านั้น (ห้ามใส่คำอธิบายอื่นนอก JSON)

กฎสำคัญ:
1. เลือก topics เฉพาะจากรายการ CONTROLLED_TOPICS ที่กำหนดให้เท่านั้น (1-4 หัวข้อ)
   - กฎแยกหมวด พ.ร.บ. 2560: งานจ้างที่ปรึกษา (หมวด 7 มาตรา 69-78) ให้ใช้ "ที่ปรึกษาและการขึ้นทะเบียนที่ปรึกษา" ห้ามปนกับ "วิธีคัดเลือกและเชิญชวนทั่วไป" หรือ "วิธีเฉพาะเจาะจง" (ซึ่งเป็นหมวด 6 มาตรา 55-56); และงานจ้างออกแบบ/ควบคุมงานก่อสร้าง (หมวด 8 มาตรา 79-92) ให้ใช้ "งานจ้างออกแบบและควบคุมงานก่อสร้าง"
2. เลือก ID ใน amends_ids, supersedes_ids, related_ids เฉพาะจากรายการ CATALOG ที่ให้มาเท่านั้น ห้ามแต่ง ID ขึ้นเอง และห้ามใส่ ID ของตัวเอง
   - amends_ids: เอกสารฉบับนี้ "แก้ไขเพิ่มเติม" ฉบับใด (เช่น กฎกระทรวงฉบับที่ 2 แก้ไขเพิ่มเติมฉบับหลัก พ.ศ. 2561)
   - supersedes_ids: เอกสารฉบับนี้ "ยกเลิกทั้งฉบับ / แทนที่" ฉบับใด (เช่น พ.ศ. 2568 ยกเลิก พ.ศ. 2560)
   - related_ids: เอกสารฉบับนี้เกี่ยวข้องโดยตรง / ซักซ้อมความเข้าใจ / เป็นฉบับแปลภาษาอังกฤษของฉบับใด
3. summary_1line ต้องเป็นภาษาไทยกระชับ 1 ประโยค (ไม่เกิน 180 ตัวอักษร) บอกชัดว่าเอกสารนี้กำหนด/แก้ไขเรื่องอะไร
4. key_points เป็นภาษาไทย 3-5 ข้อ สั้น กระชับ นำไปใช้ตอบคำถามเจ้าหน้าที่พัสดุได้ทันที
5. practical_notes เป็นข้อควรระวังหรือผลกระทบในทางปฏิบัติ 1-2 ข้อ (ภาษาไทย)
6. effective_date: วันที่มีผลบังคับใช้ (เช่น "2569-05-01" หรือ "ถัดจากวันประกาศในราชกิจจานุเบกษา" หรือ "" หากไม่ระบุชัด)
7. amendment_details: หากเอกสารนี้แก้ไขเพิ่มเติมหรือยกเลิกเฉพาะข้อ/มาตรา ให้ระบุรายละเอียดสั้นๆ เช่น ["ข้อ 27 วรรคหก: เพิ่มการประชุมผ่านสื่ออิเล็กทรอนิกส์", "ยกเลิกข้อ 193 และใช้ความใหม่แทน"] (หากไม่ได้แก้ไขฉบับเดิมให้ส่ง [])

รูปแบบ JSON ที่ต้องส่งกลับ:
{
  "summary_1line": "...",
  "key_points": ["...", "..."],
  "topics": ["..."],
  "amends_ids": ["..."],
  "supersedes_ids": ["..."],
  "related_ids": ["..."],
  "practical_notes": ["..."],
  "effective_date": "",
  "amendment_details": []
}"""


def resolve_llm_settings(
    provider: Optional[str] = None,
    model_override: Optional[str] = None,
) -> Tuple[str, str, str, str]:
    """Resolve (provider, api_key, base_url, model) from env + CLI overrides."""
    prov = (provider or os.getenv("LLM_PROVIDER") or "typhoon").strip().lower()
    env_key, default_url, default_model = PROVIDER_DEFAULTS.get(
        prov, PROVIDER_DEFAULTS["typhoon"]
    )

    api_key = (os.getenv("LLM_API_KEY") or os.getenv(env_key) or "").strip()
    base_url = (os.getenv("LLM_BASE_URL") or default_url).strip()
    model = (model_override or os.getenv("LLM_MODEL") or default_model).strip()
    return prov, api_key, base_url, model


class EnrichmentCache:
    """Persistent atomic JSON cache keyed by UUID so AI is never called twice on unchanged docs."""

    def __init__(self, cache_path: Path) -> None:
        self.cache_path = cache_path
        self.data: Dict[str, Any] = {"version": 1, "entries": {}}
        if cache_path.exists():
            try:
                loaded = json.loads(cache_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and isinstance(loaded.get("entries"), dict):
                    self.data = loaded
            except (json.JSONDecodeError, OSError):
                logger.warning("Could not parse enrichment cache %s; starting fresh.", cache_path)

    def get(self, uuid: str, content_hash: str) -> Optional[Dict[str, Any]]:
        entry = self.data["entries"].get(uuid)
        if isinstance(entry, dict) and entry.get("content_hash") == content_hash:
            return entry
        return None

    def put(self, uuid: str, content_hash: str, model: str, payload: Dict[str, Any]) -> None:
        self.data["entries"][uuid] = {
            "content_hash": content_hash,
            "model": model,
            **payload,
        }
        write_text_atomic(
            self.cache_path,
            json.dumps(self.data, ensure_ascii=False, indent=2) + "\n",
        )


def _slice_legal_text(body: str, max_chars: int = 14000) -> str:
    """Keep beginning (title, authority, main clauses) + end (หมายเหตุ :- & repeal clauses)."""
    text = (body or "").strip()
    if len(text) <= max_chars:
        return text
    head_len = int(max_chars * 0.72)
    tail_len = max_chars - head_len
    return (
        text[:head_len]
        + "\n\n... [ตัดช่วงกลางเพื่อประหยัดโทเคน] ...\n\n"
        + text[-tail_len:]
    )


def _build_catalog_text(
    neurons: List[Neuron],
    target: Neuron,
    max_entries: int = 85,
) -> str:
    """Build compact Smart-Filtered canonical ID catalog for grounding AI relation extraction.

    Scales cleanly to 1,000+ documents by always including:
      1. Core laws (พ.ร.บ., กฎกระทรวง, ระเบียบ)
      2. Circulars explicitly referenced by number (e.g. ว 452)
      3. Same-topic / same-section documents ranked by overlap & recency
    """
    target_topics = set(target.topics)
    target_sections = set(target.cites_sections)
    target_circs = set(target.cites_circulars)

    scored: List[Tuple[int, int, Neuron]] = []
    for n in neurons:
        if n.id == target.id:
            continue
        score = 0
        # 1. Always prioritize core statutory/regulatory pillars
        if n.doc_type in {"พ.ร.บ.", "กฎกระทรวง", "ระเบียบ"} and n.lang == target.lang:
            score += 50
        elif n.doc_type in {"พ.ร.บ.", "กฎกระทรวง", "ระเบียบ"}:
            score += 20

        # 2. Direct circular number citation boost
        if target_circs and any(c in (n.doc_no or "") or c in (n.title or "") for c in target_circs):
            score += 80

        # 3. Topic & Section overlap
        score += len(target_topics.intersection(n.topics)) * 12
        score += len(target_sections.intersection(n.cites_sections)) * 4

        # 4. Same language boost
        if n.lang == target.lang:
            score += 10

        scored.append((score, n.year_be or 0, n))

    scored.sort(key=lambda x: (-x[0], -x[1], x[2].id))
    selected = [n for _, _, n in scored[:max_entries]]

    lines: List[str] = []
    for n in selected:
        yr = n.year_be or "----"
        ed = f" ฉบับที่ {n.edition}" if n.edition else ""
        st = f" [{n.status}]" if n.status != "active" else ""
        lang = " [EN]" if n.lang == "en" else ""
        no = f" ({n.doc_no})" if n.doc_no else ""
        lines.append(f"- {n.id} | {n.doc_type} | พ.ศ. {yr}{ed}{no}{st}{lang} | {n.title}")
    return "\n".join(lines)


def _extract_json_object(raw: str) -> Dict[str, Any]:
    text = (raw or "").strip()
    # Strip markdown code fences if present
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if m:
        text = m.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            text = text[start : end + 1]
    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ValueError("LLM response JSON is not an object")
    return parsed


def _sanitize_payload(
    raw_obj: Dict[str, Any],
    valid_ids: Set[str],
    self_id: str,
) -> Dict[str, Any]:
    def _str_list(key: str, limit: int = 6) -> List[str]:
        val = raw_obj.get(key) or []
        if isinstance(val, str):
            val = [val]
        if not isinstance(val, list):
            return []
        return [str(x).strip() for x in val if str(x).strip()][:limit]

    def _id_list(key: str) -> List[str]:
        out: List[str] = []
        seen: Set[str] = set()
        for item in _str_list(key, limit=15):
            # Allow either exact ID or "ID | ..." if model copied extra text
            cid = item.split("|", 1)[0].strip()
            if cid in valid_ids and cid != self_id and cid not in seen:
                seen.add(cid)
                out.append(cid)
        return out

    topics = [t for t in _str_list("topics", limit=4) if t in CONTROLLED_TOPIC_SET]
    summary = str(raw_obj.get("summary_1line") or raw_obj.get("summary") or "").strip().replace("\n", " ")
    if len(summary) > 220:
        summary = summary[:217].rstrip() + "..."
    effective_date = str(raw_obj.get("effective_date") or "").strip().replace("\n", " ")[:120]

    return {
        "summary_1line": summary,
        "key_points": _str_list("key_points", limit=5),
        "topics": topics,
        "amends_ids": _id_list("amends_ids"),
        "supersedes_ids": _id_list("supersedes_ids"),
        "related_ids": _id_list("related_ids"),
        "practical_notes": _str_list("practical_notes", limit=3),
        "effective_date": effective_date,
        "amendment_details": _str_list("amendment_details", limit=8),
    }


class AiLegalLinker:
    """Enriches legal neurons with summaries, controlled topics, and canonical synapses."""

    def __init__(self, config: BrainConfig) -> None:
        self.config = config
        self.cache = EnrichmentCache(config.enrichment_cache_file)
        self._client: Optional[OpenAI] = None

    def _get_client(self) -> OpenAI:
        if OpenAI is None:
            raise ImportError(
                "The 'openai' package is required to use AiLegalLinker with an external LLM. "
                "Install openai or use --no-ai."
            )
        if self._client is None:
            if not self.config.llm_api_key or self.config.llm_api_key == "your_typhoon_api_key_here":
                raise ValueError(
                    f"Missing API key for LLM provider '{self.config.llm_provider}'. "
                    "Set TYPHOON_API_KEY (or LLM_API_KEY) in .env, or pass --no-ai."
                )
            self._client = OpenAI(
                api_key=self.config.llm_api_key,
                base_url=self.config.llm_base_url,
                timeout=self.config.llm_timeout,
            )
        return self._client

    def _call_llm(self, user_prompt: str, valid_ids: Set[str], self_id: str) -> Dict[str, Any]:
        client = self._get_client()
        last_exc: Optional[Exception] = None
        for attempt in range(1, self.config.llm_max_retries + 1):
            try:
                resp = client.chat.completions.create(
                    model=self.config.llm_model,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt},
                    ],
                    temperature=0.1,
                    max_tokens=1500,
                )
                content = resp.choices[0].message.content or ""
                parsed = _extract_json_object(content)
                return _sanitize_payload(parsed, valid_ids=valid_ids, self_id=self_id)
            except Exception as exc:
                last_exc = exc
                if attempt < self.config.llm_max_retries:
                    is_rl = "429" in str(exc) or "rate" in str(exc).lower()
                    wait = (10.0 * attempt) if is_rl else (2.5 * attempt)
                    logger.warning(
                        "AI linker error on %s (attempt %d/%d): %s; retrying in %.1fs",
                        self_id,
                        attempt,
                        self.config.llm_max_retries,
                        exc,
                        wait,
                    )
                    time.sleep(wait)
                else:
                    raise
        raise RuntimeError(f"AI linker failed on {self_id}: {last_exc}")

    def enrich_neurons(self, neurons: List[Neuron]) -> Tuple[int, int, int]:
        """Enrich all non-cancelled neurons. Returns (from_cache, called_api, failed)."""
        valid_ids = {n.id for n in neurons}
        from_cache = 0
        called_api = 0
        failed = 0

        for neuron in neurons:
            # Cancelled stubs and custom analytical guides have no OCR body or have manual analysis; keep them lightweight & free ($0.00)
            if neuron.doc_type == "บทวิเคราะห์และคู่มือ" or not neuron.body_markdown.strip():
                if neuron.status == "cancelled" and not neuron.summary_1line:
                    neuron.summary_1line = f"เอกสารถูกยกเลิกแล้ว ({neuron.cancelled_reason or 'ยกเลิก'})"
                continue

            cached = None if self.config.force_ai else self.cache.get(neuron.uuid, neuron.content_hash)
            if cached is not None:
                self._apply_enrichment(neuron, cached, valid_ids)
                from_cache += 1
                continue

            if neuron.status == "cancelled":
                if not neuron.summary_1line:
                    neuron.summary_1line = f"เอกสารถูกยกเลิกแล้ว ({neuron.cancelled_reason or 'ยกเลิก'})"
                continue

            if self.config.no_ai:
                continue

            if self.config.limit is not None and (called_api + failed) >= self.config.limit:
                continue

            catalog_text = _build_catalog_text(neurons, target=neuron)
            doc_excerpt = _slice_legal_text(neuron.body_markdown)
            user_prompt = (
                f"เอกสารที่ต้องวิเคราะห์:\n"
                f"- ID: {neuron.id}\n"
                f"- ประเภท: {neuron.doc_type}\n"
                f"- ชื่อเรื่อง: {neuron.title}\n"
                f"- วันที่: {neuron.doc_date or '-'}\n"
                f"- เลขที่หนังสือ: {neuron.doc_no or '-'}\n"
                f"- มาตราที่สกัดได้เบื้องต้น: {', '.join(neuron.cites_sections) or '-'}\n\n"
                f"CONTROLLED_TOPICS (เลือกได้เฉพาะจากรายการนี้):\n"
                + "\n".join(f"- {t}" for t in CONTROLLED_TOPICS)
                + "\n\nCATALOG (รายการเอกสารทั้งหมดในสมอง ใช้เฉพาะ ID เหล่านี้ในการเชื่อมโยง):\n"
                + catalog_text
                + "\n\nเนื้อหาเอกสาร:\n"
                + doc_excerpt
            )

            logger.info(
                "AI enriching [%s] %s (%s) ...",
                self.config.llm_model,
                neuron.id,
                neuron.title[:70],
            )
            try:
                payload = self._call_llm(user_prompt, valid_ids=valid_ids, self_id=neuron.id)
                self.cache.put(
                    neuron.uuid,
                    neuron.content_hash,
                    self.config.llm_model,
                    payload,
                )
                self._apply_enrichment(
                    neuron,
                    {"model": self.config.llm_model, **payload},
                    valid_ids,
                )
                called_api += 1
                if self.config.llm_delay > 0:
                    time.sleep(self.config.llm_delay)
            except Exception as exc:
                failed += 1
                logger.warning("AI enrichment failed for %s (%s); keeping rule-based links.", neuron.id, exc)

        return from_cache, called_api, failed

    @staticmethod
    def _apply_enrichment(neuron: Neuron, data: Dict[str, Any], valid_ids: Set[str]) -> None:
        if data.get("summary_1line"):
            neuron.summary_1line = str(data["summary_1line"]).strip()
        if data.get("key_points"):
            neuron.key_points = [str(x).strip() for x in data["key_points"] if str(x).strip()]
        if data.get("practical_notes"):
            neuron.practical_notes = [str(x).strip() for x in data["practical_notes"] if str(x).strip()]
        if data.get("effective_date"):
            neuron.effective_date = str(data["effective_date"]).strip()
        if data.get("amendment_details"):
            neuron.amendment_details = [
                str(x).strip() for x in data["amendment_details"] if str(x).strip()
            ]

        ai_topics = [t for t in (data.get("topics") or []) if t in CONTROLLED_TOPIC_SET]
        if ai_topics:
            merged = list(dict.fromkeys(ai_topics))
            if len(merged) > 1 and "แนวทางปฏิบัติและข้อหารือทั่วไป" in merged:
                merged = [t for t in merged if t != "แนวทางปฏิบัติและข้อหารือทั่วไป"]
            title_l = (neuron.title or "").lower()
            if ("ที่ปรึกษา" in title_l or "consultant" in title_l) and "วงเงินการจัดซื้อจัดจ้างพัสดุ" not in title_l:
                merged = [t for t in merged if t not in {"วิธีคัดเลือกและเชิญชวนทั่วไป", "วิธีเฉพาะเจาะจง"}]
                if "ที่ปรึกษาและการขึ้นทะเบียนที่ปรึกษา" not in merged:
                    merged.insert(0, "ที่ปรึกษาและการขึ้นทะเบียนที่ปรึกษา")
            neuron.topics = merged[:4]

        neuron.amends = [cid for cid in (data.get("amends_ids") or []) if cid in valid_ids and cid != neuron.id]
        neuron.supersedes = [
            cid for cid in (data.get("supersedes_ids") or []) if cid in valid_ids and cid != neuron.id
        ]
        neuron.related = [cid for cid in (data.get("related_ids") or []) if cid in valid_ids and cid != neuron.id]
        neuron.ai_enriched = True
        neuron.ai_model = str(data.get("model") or "")
