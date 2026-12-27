#!/usr/bin/env bash
# =============================================================================
# gprocurement-ocr — Seedhost Full Automation Runner (Cron-safe)
#
# What it does:
#   1. Acquires a non-blocking lock (prevents overlapping cron runs)
#   2. Runs `python run.py` (skips done/cancelled/excluded, OCRs only new PDFs,
#      detects retroactive site cancellations)
#   3. Uploads new/updated .md files + CANCELLED_INDEX.md to Google Drive
#      via `rclone copy` (never deletes existing Drive files)
#   4. Antigravity's 07:00 Asia/Bangkok daily trigger then builds the Brain
#      and updates Drive (gprocurement-brain/) + 3D Web Scanner automatically!
#
# Usage (manual test):
#   bash scripts/seedhost_auto.sh
#
# Example crontab on Seedhost (runs every day at 03:00 Thailand time;
# Seedhost EU server is typically UTC+1/+2, so adjust hour after checking `date`):
#   0 21 * * * /home1/toonsmith/gprocurement-ocr/scripts/seedhost_auto.sh
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_DIR}"

# Cron has a minimal PATH; include common user-local binary locations on Seedhost
export PATH="${HOME}/bin:${HOME}/.local/bin:/usr/local/bin:/usr/bin:/bin:${PATH}"

mkdir -p "${PROJECT_DIR}/logs" "${PROJECT_DIR}/state"
LOG_FILE="${PROJECT_DIR}/logs/auto_cron.log"
LOCK_FILE="${PROJECT_DIR}/state/auto_cron.lock"

# Rotate log if larger than 5 MB to keep Seedhost disk clean
if [[ -f "${LOG_FILE}" ]] && [[ $(stat -c%s "${LOG_FILE}" 2>/dev/null || echo 0) -gt 5242880 ]]; then
  mv -f "${LOG_FILE}" "${LOG_FILE}.1"
fi

exec >> "${LOG_FILE}" 2>&1

timestamp() {
  date "+%Y-%m-%d %H:%M:%S %Z"
}

# Prevent overlapping runs
exec 9>"${LOCK_FILE}"
if ! flock -n 9; then
  echo "[$(timestamp)] [SKIP] Another seedhost_auto.sh instance is already running."
  exit 0
fi

# Safely read selected optional settings from .env without eval'ing arbitrary shell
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
AUTO_RUN_LIMIT="${AUTO_RUN_LIMIT:-$(read_env_var AUTO_RUN_LIMIT)}"
REQ_TIMEOUT="${REQUEST_TIMEOUT:-$(read_env_var REQUEST_TIMEOUT)}"
REQ_TIMEOUT="${REQ_TIMEOUT:-90}"
RETRIES="${MAX_RETRIES:-$(read_env_var MAX_RETRIES)}"
RETRIES="${RETRIES:-5}"

PYTHON_BIN="${PROJECT_DIR}/.venv/bin/python"
if [[ ! -x "${PYTHON_BIN}" ]]; then
  echo "[$(timestamp)] [ERROR] Virtualenv python not found at ${PYTHON_BIN}"
  exit 1
fi

echo "========================================================================"
echo "[$(timestamp)] START Seedhost automation (timeout=${REQ_TIMEOUT}s, retries=${RETRIES}, auto_pull=${AUTO_GIT_PULL}, dest=${RCLONE_DEST})"

if [[ "${AUTO_GIT_PULL}" == "true" ]]; then
  if git diff --quiet -- . ':!output' ':!state/processed.json' ':!urls.txt' && git diff --cached --quiet -- . ':!output' ':!state/processed.json' ':!urls.txt'; then
    echo "[$(timestamp)] [GIT] Pulling latest origin/main (--ff-only) ..."
    git fetch origin main && git pull --ff-only origin main || echo "[$(timestamp)] [WARN] git pull failed; continuing with local code."
  else
    echo "[$(timestamp)] [WARN] Skipping AUTO_GIT_PULL because tracked code files have local changes."
  fi
fi

# Step 1: Crawl + OCR new PDFs (pass --no-sync since Step 2 below handles rclone logging)
RUN_ARGS=(--no-sync)
if [[ -n "${AUTO_RUN_LIMIT}" ]]; then
  RUN_ARGS+=(--limit "${AUTO_RUN_LIMIT}")
fi

RUN_RC=0
REQUEST_TIMEOUT="${REQ_TIMEOUT}" MAX_RETRIES="${RETRIES}" \
  "${PYTHON_BIN}" "${PROJECT_DIR}/run.py" "${RUN_ARGS[@]}" || RUN_RC=$?

if [[ ${RUN_RC} -eq 0 ]]; then
  echo "[$(timestamp)] [OK] run.py completed cleanly."
elif [[ ${RUN_RC} -eq 1 ]]; then
  echo "[$(timestamp)] [WARN] run.py finished with some OCR failures (exit=1); proceeding to sync successful files."
else
  echo "[$(timestamp)] [ERROR] run.py exited with code ${RUN_RC}; skipping rclone sync."
  exit "${RUN_RC}"
fi

# Step 2: Sync output/ to Google Drive (gprocurement-ocr/) via rclone copy (safe: never deletes remote files)
RCLONE_BIN="$(command -v rclone || true)"
if [[ -z "${RCLONE_BIN}" ]]; then
  echo "[$(timestamp)] [WARN] rclone not found in PATH (${PATH}); skipping Google Drive upload."
  exit 0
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

echo "[$(timestamp)] [DONE] Seedhost automation finished (run.py exit=${RUN_RC})."
exit "${RUN_RC}"
