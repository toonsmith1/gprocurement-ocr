#!/usr/bin/env bash
# =============================================================================
# gprocurement-ocr — Idempotent Automated Cron Installer for Seedhost.eu
#
# Installs a managed crontab block automatically converted from Asia/Bangkok (+0700)
# to the Seedhost server's local timezone so all laborer jobs run unattended:
#   - 02:30 BKK daily : Core laws/circulars crawl + Typhoon OCR + rclone
#   - 03:30 BKK daily : ข้อหารือ กวจ. Typhoon title triage + OCR batch + rclone
#   - 04:45 BKK daily : Deterministic brain refresh (--no-ai) + Typhoon pre-scout + rclone
#
# Usage:
#   bash scripts/seedhost_install_cron.sh --dry-run    # Preview entries without changing crontab
#   bash scripts/seedhost_install_cron.sh              # Install / update managed cron block
#   bash scripts/seedhost_install_cron.sh --uninstall  # Remove managed cron block cleanly
# =============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
MODE="install"

for arg in "$@"; do
  case "${arg}" in
    --dry-run) MODE="dry-run" ;;
    --uninstall) MODE="uninstall" ;;
    -h|--help)
      sed -n '2,15p' "$0"
      exit 0
      ;;
    *)
      echo "Unknown flag: ${arg}" >&2
      exit 2
      ;;
  esac
done

MARKER_START="# >>> gprocurement-ocr managed cron >>>"
MARKER_END="# <<< gprocurement-ocr managed cron <<<"

LOCAL_OFFSET="$(date +%z)"
SERVER_TZ="$(date +%Z)"

compute_block() {
  local py_bin="${PROJECT_DIR}/.venv/bin/python"
  if [[ ! -x "${py_bin}" ]]; then
    py_bin="$(command -v python3)"
  fi
  "${py_bin}" - "${PROJECT_DIR}" "${LOCAL_OFFSET}" "${SERVER_TZ}" "${MARKER_START}" "${MARKER_END}" <<'PY'
import sys

project_dir, offset_str, server_tz, m_start, m_end = sys.argv[1:6]

# Parse +HHMM or -HHMM into minutes from UTC
sign = -1 if offset_str.startswith("-") else 1
off_hh = int(offset_str[1:3])
off_mm = int(offset_str[3:5])
server_offset_min = sign * (off_hh * 60 + off_mm)
bkk_offset_min = 7 * 60  # Asia/Bangkok is always UTC+07:00 (no DST)

def to_server_hhmm(bkk_h: int, bkk_m: int) -> tuple[int, int]:
    total_utc = (bkk_h * 60 + bkk_m) - bkk_offset_min
    total_srv = (total_utc + server_offset_min) % (24 * 60)
    return total_srv // 60, total_srv % 60

h1, m1 = to_server_hhmm(2, 30)
h2, m2 = to_server_hhmm(3, 30)
h3, m3 = to_server_hhmm(4, 45)

print(m_start)
print(f"# Server timezone detected: {server_tz} (UTC{offset_str}) — converted from Asia/Bangkok (UTC+0700)")
print(f"{m1} {h1} * * * AUTO_GIT_PULL=true /bin/bash {project_dir}/scripts/seedhost_auto.sh")
print(f"{m2} {h2} * * * AUTO_GIT_PULL=true CONSULT_RUN_LIMIT=15 /bin/bash {project_dir}/scripts/seedhost_consultations.sh")
print(f"{m3} {h3} * * * TYPHOON_SCOUT=true TYPHOON_SCOUT_LIMIT=10 /bin/bash {project_dir}/scripts/seedhost_brain_refresh.sh")
print(m_end)
PY
}

filter_existing() {
  local raw="$1"
  awk -v s="${MARKER_START}" -v e="${MARKER_END}" '
    $0 == s { skip=1; next }
    $0 == e { skip=0; next }
    !skip { print }
  ' <<< "${raw}"
}

BLOCK="$(compute_block)"

if [[ "${MODE}" == "dry-run" ]]; then
  echo "[DRY-RUN] Managed crontab block for ${PROJECT_DIR}:"
  echo "${BLOCK}"
  exit 0
fi

if ! command -v crontab >/dev/null 2>&1; then
  echo "[ERROR] crontab command not found on this machine." >&2
  exit 1
fi

EXISTING="$(crontab -l 2>/dev/null || true)"
CLEANED="$(filter_existing "${EXISTING}")"

if [[ "${MODE}" == "uninstall" ]]; then
  if [[ -n "${CLEANED}" ]]; then
    printf "%s\n" "${CLEANED}" | crontab -
  else
    crontab -r 2>/dev/null || true
  fi
  echo "[OK] Removed gprocurement-ocr managed cron block."
  exit 0
fi

{
  if [[ -n "${CLEANED}" ]]; then
    printf "%s\n\n" "${CLEANED}"
  fi
  printf "%s\n" "${BLOCK}"
} | crontab -

echo "[OK] Installed gprocurement-ocr managed cron jobs on $(hostname) (${SERVER_TZ}, UTC${LOCAL_OFFSET}):"
echo "${BLOCK}"
