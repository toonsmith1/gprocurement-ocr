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
echo "[$(timestamp)] START Seedhost deterministic brain refresh"

# Step 1: Safe ff-only git pull for latest guides & enrichment metadata
if git diff --quiet && git diff --cached --quiet; then
  git fetch origin main && git pull --ff-only origin main || echo "[$(timestamp)] [WARN] git pull skipped/failed; using local checkout."
else
  echo "[$(timestamp)] [WARN] Skipping git pull because tracked files have local changes."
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
