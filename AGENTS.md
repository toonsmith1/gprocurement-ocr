# AGENTS.md — gprocurement-ocr / Neuro-Link Legal Brain Operating Rule

> **Mandatory Principle:** **Seedhost.eu + Typhoon = Laborer (0% Antigravity quota) | Antigravity = Legal Brain.**

1. **Routine Labor (Seedhost.eu + Typhoon):**
   - Crawling & downloading PDFs (`run.py`, `scripts/seedhost_auto.sh` — `02:30` BKK)
   - Consultation title triage without year cutoff (`scripts/seedhost_consult_triage.py`, `scripts/seedhost_consultations.sh` — `03:30` BKK)
   - Scanned PDF OCR strictly via **Typhoon OCR** (`TYPHOON_API_KEY`; NEVER use `tesseract-ocr`)
   - Preliminary Typhoon 2.5 legal scouting & draft summaries (`scripts/seedhost_typhoon_scout.py` → `output/_triage/typhoon_prescout.json` & `TYPHOON_PRESCOUT_REPORT.md`; never mutates `state/brain_enrichment.json`)
   - Deterministic brain rebuild & Drive sync (`scripts/seedhost_brain_refresh.sh` — `04:45` BKK: `build_brain.py --no-ai` → `gdrive:gprocurement-brain` + `_triage/` → `gdrive:gprocurement-ocr/_triage`)
   - Install/update all Seedhost cron jobs with `bash scripts/seedhost_update.sh && bash scripts/seedhost_install_cron.sh`.

2. **High-Value Legal Reasoning (Antigravity):**
   - Always inspect `drive_cache/_triage/typhoon_prescout.json` (Seedhost+Typhoon draft) first before doing full-text enrichment or synapse hunting.
   - Verify legal citations, temporal rules, anti-2535 distinctions, `state/legal_overrides.yaml`, Master Guides (`guides/`), and complex user Q&A.
   - Improve Seedhost automation scripts and WebGL UI architecture rather than performing repetitive bulk labor inside Antigravity turns.

3. **Safety & Separation:**
   - Strict 2-folder Google Drive separation: `gprocurement-ocr/` (read-only raw `.md` + `_triage/`) vs `gprocurement-brain/` (built Obsidian Vault + 3D WebGL HTML).
   - Never commit `drive_cache/`, `vault/`, `.env`, `state/consult_triage.json`, or `output/_triage/` to `toonsmith1/gprocurement-ocr`.
