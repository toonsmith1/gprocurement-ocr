#!/usr/bin/env bash
# =============================================================================
# gprocurement-ocr — Seedhost Deterministic Brain Refresh Worker (0% AI quota)
#
# Pulls Antigravity-authored brain metadata (state/brain_enrichment.json,
# state/legal_overrides.yaml, guides/) read-only, pulls raw OCR .md files from
# Google Drive `gprocurement-ocr/`, runs `build_brain.py --no-ai` (Layer 1-7 +
# Auto-Staleness Radar + 3D WebGL HTML), and uploads `vault/` to the separate
# Google Drive folder `gprocurement-brain/` (strict 2-folder separation).
#
# Never edits tracked files in `state/` so git never hits merge conflicts.
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_DIR}"

export PATH="${HOME}/bin:${HOME}/.local/bin:/usr/local/bin:/usr/bin:/bin:${PATH}"

mkdir -p "${PROJECT_DIR}/logs" "${PROJECT_DIR}/state" "${PROJECT_DIR}/drive_cache"
LOG_FILE="${PROJECT_DIR}/logs/brain_refresh.log"
LOCK_FILE="${PROJECT_DIR}/state/brain_refresh.lock"

if [[ -f "${LOG_FILE}" ]] && [[ $(stat -c%s "${LOG_FILE}" 2>/dev/null || echo 0) -gt 5242880 ]]; then
  mv -f "${LOG_FILE}" "${LOG_FILE}.1"
fi

exec >> "${LOG_FILE}" 2>&1

timestamp() {
  date "+%Y-%m-%d %H:%M:%S %Z"
}

exec 9>"${LOCK_FILE}"
if ! flock -n 9; then
  echo "[$(timestamp)] [SKIP] Another seedhost_brain_refresh.sh instance is already running."
  exit 0
fi

read_env_var() {
  local key="$1"
  local env_file="${PROJECT_DIR}/.env"
  if [[ -f "${env_file}" ]]; then
    grep -E "^[[:space:]]*${key}=" "${env_file}" | tail -n 1 | sed -E "s/^[[:space:]]*${key}=//; s/^[\"']//; s/[\"']$//" || true
  fi
}

RCLONE_DEST="${RCLONE_DEST:-$(read_env_var RCLONE_DEST)}"
RCLONE_DEST="${RCLONE_DEST:-gdrive:gprocurement-ocr}"
RCLONE_BRAIN_DEST="${RCLONE_BRAIN_DEST:-$(read_env_var RCLONE_BRAIN_DEST)}"
RCLONE_BRAIN_DEST="${RCLONE_BRAIN_DEST:-gdrive:gprocurement-brain}"
TYPHOON_SCOUT="${TYPHOON_SCOUT:-$(read_env_var TYPHOON_SCOUT)}"
TYPHOON_SCOUT="${TYPHOON_SCOUT:-false}"
TYPHOON_SCOUT_LIMIT="${TYPHOON_SCOUT_LIMIT:-$(read_env_var TYPHOON_SCOUT_LIMIT)}"
TYPHOON_SCOUT_LIMIT="${TYPHOON_SCOUT_LIMIT:-10}"

PYTHON_BIN="${PROJECT_DIR}/.venv/bin/python"
if [[ ! -x "${PYTHON_BIN}" ]]; then
  echo "[$(timestamp)] [ERROR] Virtualenv python not found at ${PYTHON_BIN}"
  exit 1
fi

RCLONE_BIN="$(command -v rclone || true)"
if [[ -z "${RCLONE_BIN}" ]]; then
  echo "[$(timestamp)] [ERROR] rclone not found in PATH."
  exit 1
fi

echo "========================================================================"
echo "[$(timestamp)] START Seedhost deterministic brain refresh (typhoon_scout=${TYPHOON_SCOUT}, limit=${TYPHOON_SCOUT_LIMIT})"

# Step 1: Safe ff-only git pull for latest guides & enrichment metadata (ignore runtime output/state/urls.txt)
if git diff --quiet -- . ':!output' ':!state/processed.json' ':!urls.txt' && git diff --cached --quiet -- . ':!output' ':!state/processed.json' ':!urls.txt'; then
  git fetch origin main && git pull --ff-only origin main || echo "[$(timestamp)] [WARN] git pull skipped/failed; using local checkout."
else
  echo "[$(timestamp)] [WARN] Skipping git pull because tracked code files have local changes."
fi

# Step 2: Pull raw OCR markdown sources from gprocurement-ocr/ into drive_cache/
echo "[$(timestamp)] [PULL] rclone copy ${RCLONE_DEST} -> drive_cache/"
"${RCLONE_BIN}" copy "${RCLONE_DEST}" "${PROJECT_DIR}/drive_cache/" \
  --exclude "*.tmp" \
  --exclude "*.part" \
  --transfers 4 \
  --checkers 8 \
  --retries 3 \
  --stats-one-line \
  --log-level INFO

# Step 3: Build Brain deterministically ($0.00 / zero AI calls)
echo "[$(timestamp)] [BUILD] build_brain.py --no-ai --output-dir drive_cache"
"${PYTHON_BIN}" "${PROJECT_DIR}/build_brain.py" --no-ai --output-dir "${PROJECT_DIR}/drive_cache"

# Step 3.5: Optional Seedhost + Typhoon preliminary scout -> output/_triage/ -> gprocurement-ocr/_triage/
if [[ "${TYPHOON_SCOUT}" == "true" ]]; then
  echo "[$(timestamp)] [SCOUT] Running seedhost_typhoon_scout.py (limit=${TYPHOON_SCOUT_LIMIT}) ..."
  if "${PYTHON_BIN}" "${PROJECT_DIR}/scripts/seedhost_typhoon_scout.py" \
    --output-dir "${PROJECT_DIR}/drive_cache" \
    --out-dir "${PROJECT_DIR}/output/_triage" \
    --limit "${TYPHOON_SCOUT_LIMIT}"; then
    echo "[$(timestamp)] [PUSH] rclone copy output/_triage/ -> ${RCLONE_DEST}/_triage"
    "${RCLONE_BIN}" copy "${PROJECT_DIR}/output/_triage/" "${RCLONE_DEST}/_triage" \
      --exclude "*.tmp" \
      --transfers 2 \
      --retries 3 \
      --stats-one-line \
      --log-level INFO || echo "[$(timestamp)] [WARN] Failed uploading _triage/ to Drive."
  else
    echo "[$(timestamp)] [WARN] Typhoon pre-scout failed; continuing to upload built Brain vault."
  fi
fi

# Step 4: Upload Obsidian Vault + 3D WebGL HTML to SEPARATE Drive folder gprocurement-brain/
echo "[$(timestamp)] [PUSH] rclone copy vault/ -> ${RCLONE_BRAIN_DEST}"
"${RCLONE_BIN}" copy "${PROJECT_DIR}/vault/" "${RCLONE_BRAIN_DEST}" \
  --exclude "*.tmp" \
  --exclude ".drive_sync_manifest.json" \
  --transfers 4 \
  --checkers 8 \
  --retries 3 \
  --stats-one-line \
  --log-level INFO

echo "[$(timestamp)] [DONE] Seedhost deterministic brain refresh complete."
