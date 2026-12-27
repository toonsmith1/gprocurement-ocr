#!/usr/bin/env bash
# =============================================================================
# gprocurement-ocr — Seedhost Labor Worker for ข้อหารือ กวจ. (Cron-safe)
#
# Runs completely on Seedhost (0% Antigravity quota):
#   1. Optionally pulls latest code (`AUTO_GIT_PULL=true` in .env)
#   2. Incrementally triages newly published ข้อหารือ กวจ. titles via Typhoon
#      (NO mandatory year cutoff — keeps foundational 2560-2566 principles!)
#   3. Runs `run.py --urls urls_consultations.txt --triage-file state/consult_triage.json`
#      prioritizing KEEP_CORE first (skips 2535/COVID/expired items)
#   4. Uploads output/ + CONSULT_TRIAGE_REPORT.md to Google Drive via rclone copy
#
# Usage:
#   bash scripts/seedhost_consultations.sh --dry-run   # Preview only (no OCR/upload)
#   bash scripts/seedhost_consultations.sh             # Live triage + OCR + rclone
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_DIR}"

export PATH="${HOME}/bin:${HOME}/.local/bin:/usr/local/bin:/usr/bin:/bin:${PATH}"

DRY_RUN=false
EXTRA_ARGS=()
for arg in "$@"; do
  if [[ "${arg}" == "--dry-run" ]]; then
    DRY_RUN=true
  fi
  EXTRA_ARGS+=("${arg}")
done

mkdir -p "${PROJECT_DIR}/logs" "${PROJECT_DIR}/state"
LOG_FILE="${PROJECT_DIR}/logs/consultations_cron.log"
LOCK_FILE="${PROJECT_DIR}/state/consult_cron.lock"

if [[ -f "${LOG_FILE}" ]] && [[ $(stat -c%s "${LOG_FILE}" 2>/dev/null || echo 0) -gt 5242880 ]]; then
  mv -f "${LOG_FILE}" "${LOG_FILE}.1"
fi

if [[ "${DRY_RUN}" == "false" ]]; then
  exec >> "${LOG_FILE}" 2>&1
fi

timestamp() {
  date "+%Y-%m-%d %H:%M:%S %Z"
}

exec 9>"${LOCK_FILE}"
if ! flock -n 9; then
  echo "[$(timestamp)] [SKIP] Another seedhost_consultations.sh instance is already running."
  exit 0
fi

read_env_var() {
  local key="$1"
  local env_file="${PROJECT_DIR}/.env"
  if [[ -f "${env_file}" ]]; then
    grep -E "^[[:space:]]*${key}=" "${env_file}" | tail -n 1 | sed -E "s/^[[:space:]]*${key}=//; s/^[\"']//; s/[\"']$//" || true
  fi
}

AUTO_GIT_PULL="${AUTO_GIT_PULL:-$(read_env_var AUTO_GIT_PULL)}"
AUTO_GIT_PULL="${AUTO_GIT_PULL:-false}"
RCLONE_DEST="${RCLONE_DEST:-$(read_env_var RCLONE_DEST)}"
RCLONE_DEST="${RCLONE_DEST:-gdrive:gprocurement-ocr}"
CONSULT_TRIAGE_TIERS="${CONSULT_TRIAGE_TIERS:-$(read_env_var CONSULT_TRIAGE_TIERS)}"
CONSULT_TRIAGE_TIERS="${CONSULT_TRIAGE_TIERS:-KEEP_CORE}"
CONSULT_RUN_LIMIT="${CONSULT_RUN_LIMIT:-$(read_env_var CONSULT_RUN_LIMIT)}"

PYTHON_BIN="${PROJECT_DIR}/.venv/bin/python"
if [[ ! -x "${PYTHON_BIN}" ]]; then
  echo "[$(timestamp)] [ERROR] Virtualenv python not found at ${PYTHON_BIN}"
  exit 1
fi

echo "========================================================================"
echo "[$(timestamp)] START Seedhost consultations worker (dry_run=${DRY_RUN}, tiers=${CONSULT_TRIAGE_TIERS}, limit=${CONSULT_RUN_LIMIT:-unlimited})"

if [[ "${AUTO_GIT_PULL}" == "true" ]]; then
  if git diff --quiet -- . ':!output' ':!state/processed.json' ':!urls.txt' && git diff --cached --quiet -- . ':!output' ':!state/processed.json' ':!urls.txt'; then
    echo "[$(timestamp)] [GIT] Pulling latest origin/main (--ff-only) ..."
    git fetch origin main && git pull --ff-only origin main || echo "[$(timestamp)] [WARN] git pull failed; continuing with local code."
  else
    echo "[$(timestamp)] [WARN] Skipping AUTO_GIT_PULL because tracked code files have local changes."
  fi
fi

# Step 1: Incremental title triage (cache already triaged UUIDs)
TRIAGE_ARGS=(
  --urls "${PROJECT_DIR}/urls_consultations.txt"
  --out-json "${PROJECT_DIR}/state/consult_triage.json"
  --out-report "${PROJECT_DIR}/output/CONSULT_TRIAGE_REPORT.md"
)
if [[ "${DRY_RUN}" == "true" ]] && [[ ! -f "${PROJECT_DIR}/state/consult_triage.json" ]]; then
  echo "[$(timestamp)] [TRIAGE] Previewing rules-only triage (run scripts/seedhost_consult_triage.py for full Typhoon triage)."
  TRIAGE_ARGS+=(--rules-only)
fi
"${PYTHON_BIN}" "${PROJECT_DIR}/scripts/seedhost_consult_triage.py" "${TRIAGE_ARGS[@]}"

# Step 2: Crawl + OCR prioritized consultation rulings
RUN_ARGS=(
  --urls "${PROJECT_DIR}/urls_consultations.txt"
  --triage-file "${PROJECT_DIR}/state/consult_triage.json"
  --triage-tiers "${CONSULT_TRIAGE_TIERS}"
  --no-sync
)
if [[ -n "${CONSULT_RUN_LIMIT}" ]]; then
  RUN_ARGS+=(--limit "${CONSULT_RUN_LIMIT}")
fi
if [[ ${#EXTRA_ARGS[@]} -gt 0 ]]; then
  RUN_ARGS+=("${EXTRA_ARGS[@]}")
fi

RUN_RC=0
"${PYTHON_BIN}" "${PROJECT_DIR}/run.py" "${RUN_ARGS[@]}" || RUN_RC=$?

if [[ "${DRY_RUN}" == "true" ]]; then
  echo "[$(timestamp)] [DRY-RUN DONE] Skipping rclone upload (run.py exit=${RUN_RC})."
  exit "${RUN_RC}"
fi

if [[ ${RUN_RC} -ne 0 && ${RUN_RC} -ne 1 ]]; then
  echo "[$(timestamp)] [ERROR] run.py exited with code ${RUN_RC}; skipping rclone sync."
  exit "${RUN_RC}"
fi

# Step 3: Upload new .md files & triage report to Google Drive (gprocurement-ocr/)
RCLONE_BIN="$(command -v rclone || true)"
if [[ -z "${RCLONE_BIN}" ]]; then
  echo "[$(timestamp)] [WARN] rclone not found in PATH; skipping Google Drive upload."
  exit "${RUN_RC}"
fi

echo "[$(timestamp)] [SYNC] rclone copy output/ -> ${RCLONE_DEST}"
"${RCLONE_BIN}" copy "${PROJECT_DIR}/output/" "${RCLONE_DEST}" \
  --exclude "*.tmp" \
  --exclude "*.part" \
  --transfers 4 \
  --checkers 8 \
  --retries 3 \
  --low-level-retries 10 \
  --stats-one-line \
  --log-level INFO

echo "[$(timestamp)] [DONE] Seedhost consultations worker finished (run.py exit=${RUN_RC})."
exit "${RUN_RC}"
