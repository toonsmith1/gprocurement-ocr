#!/usr/bin/env bash
# =============================================================================
# gprocurement-ocr — Safe Seedhost Code & Python Environment Updater
#
# Usage on Seedhost:
#   bash scripts/seedhost_update.sh
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_DIR}"

echo "========================================================================"
echo "[UPDATE] gprocurement-ocr @ ${PROJECT_DIR}"
echo "[PYTHON] system: $(command -v python3 || echo missing) ($(python3 --version 2>&1 || true))"

PYTHON_BIN="${PROJECT_DIR}/.venv/bin/python"
if [[ -x "${PYTHON_BIN}" ]]; then
  echo "[PYTHON] venv  : ${PYTHON_BIN} ($("${PYTHON_BIN}" --version 2>&1 || true))"
else
  echo "[WARN] .venv not found at ${PYTHON_BIN}; creating virtualenv..."
  python3 -m venv "${PROJECT_DIR}/.venv"
  PYTHON_BIN="${PROJECT_DIR}/.venv/bin/python"
fi

# Never force-overwrite local edits to code/config files (ignore Seedhost runtime output/state/urls.txt)
if ! git diff --quiet -- . ':!output' ':!state/processed.json' ':!urls.txt' || ! git diff --cached --quiet -- . ':!output' ':!state/processed.json' ':!urls.txt'; then
  echo "[ERROR] Local uncommitted changes detected in tracked code files."
  echo "        Run 'git status' and stash/commit them before updating."
  exit 1
fi

echo "[GIT] Fetching origin/main ..."
git fetch origin main
git pull --ff-only origin main
echo "[GIT] Now at commit: $(git rev-parse --short HEAD) — $(git log -1 --pretty=%s)"

echo "[PIP] Syncing dependencies from requirements.txt ..."
"${PYTHON_BIN}" -m pip install -q --upgrade pip
"${PYTHON_BIN}" -m pip install -q -r "${PROJECT_DIR}/requirements.txt"

echo "[CHECK] Running py_compile smoke check ..."
"${PYTHON_BIN}" -m py_compile \
  run.py \
  build_brain.py \
  src/urls_loader.py \
  src/exclude.py \
  src/crawler.py \
  src/config.py \
  scripts/seedhost_consult_triage.py \
  scripts/seedhost_typhoon_scout.py \
  src/brain/extractor.py \
  src/brain/graph.py \
  src/brain/vault_writer.py \
  src/brain/web_scanner.py

echo "[OK] Seedhost Python codebase updated successfully!"
echo "Next steps:"
echo "  1) Install/update automated Seedhost cron jobs (labor + Typhoon scout):"
echo "     bash scripts/seedhost_install_cron.sh"
echo "  2) Triage all ข้อหารือ กวจ. titles via Typhoon (no year cutoff):"
echo "     .venv/bin/python scripts/seedhost_consult_triage.py"
echo "  3) Preview prioritized KEEP_CORE queue:"
echo "     bash scripts/seedhost_consultations.sh --dry-run"
echo "========================================================================"
