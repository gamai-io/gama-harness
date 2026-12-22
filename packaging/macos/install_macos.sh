#!/usr/bin/env bash
# install_macos.sh — GAMACODE / GAMA Harness installer for macOS (launchd).
#
#   sudo ./install_macos.sh [--prefix /opt/gama-harness] [--port 7125] [--uninstall]
#
# Installs code, generates a token, writes a launchd plist
# (/Library/LaunchDaemons/com.gama.harness.plist), and starts the service.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
PREFIX="/opt/gama-harness"
PORT="7125"
UNINSTALL=0
LABEL="com.gama.harness"
PLIST="/Library/LaunchDaemons/${LABEL}.plist"
ENV_FILE="/etc/gama-harness.env"

log() { printf '%s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --prefix) PREFIX="${2:?}"; shift 2 ;;
    --port) PORT="${2:?}"; shift 2 ;;
    --uninstall) UNINSTALL=1; shift ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) die "unknown argument: $1" ;;
  esac
done

if [ "${UNINSTALL}" = "1" ]; then
  [ "$(id -u)" -eq 0 ] || die "--uninstall requires root (sudo)"
  launchctl bootout system "${PLIST}" 2>/dev/null || true
  rm -f "${PLIST}"
  log "[ok] service removed; data kept (${PREFIX}, ${ENV_FILE})"
  exit 0
fi

[ "$(id -u)" -eq 0 ] || die "installation requires root (sudo)"
python3 -c 'import sys; raise SystemExit(0 if sys.version_info>=(3,10) else 1)' \
  || die "python3 >= 3.10 is required"
PY="$(command -v python3)"
log "[ok] $(${PY} -V)"

log "[1/5] copying to ${PREFIX}"
mkdir -p "${PREFIX}"
if command -v rsync >/dev/null 2>&1; then
  rsync -a --exclude '.git/' --exclude '__pycache__/' --exclude '.venv/' \
    --exclude 'dist/' --exclude 'out/' --exclude 'reports/' \
    --exclude 'checkpoints/' --exclude 'snapshots/' --exclude '_rewind/' \
    --exclude '_journal/' --exclude '*.bak*' \
    "${ROOT}/" "${PREFIX}/"
else
  cp -a "${ROOT}/." "${PREFIX}/"
fi

log "[2/5] token + env"
if [ ! -f "${ENV_FILE}" ]; then
  if [ -f "${ROOT}/packaging/gama-harness.env.example" ]; then
    install -m 600 "${ROOT}/packaging/gama-harness.env.example" "${ENV_FILE}"
  else
    : > "${ENV_FILE}"; chmod 600 "${ENV_FILE}"
  fi
fi
TOKEN="$(grep -E '^GAMA_HARNESS_TOKEN=' "${ENV_FILE}" 2>/dev/null | head -n1 | cut -d= -f2- || true)"
if [ -z "${TOKEN}" ] || [ "${TOKEN}" = "promijeni-me" ] || [ "${TOKEN}" = "replace-with-a-long-random-token" ]; then
  TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
  python3 - "${ENV_FILE}" "${TOKEN}" <<'PY'
import re, sys
p, t = sys.argv[1], sys.argv[2]
s = open(p, encoding="utf-8").read()
s = re.sub(r"(?m)^GAMA_HARNESS_TOKEN=.*$", "GAMA_HARNESS_TOKEN=" + t, s) if re.search(r"(?m)^GAMA_HARNESS_TOKEN=", s) else s.rstrip("\n") + "\nGAMA_HARNESS_TOKEN=" + t + "\n"
open(p, "w", encoding="utf-8").write(s)
PY
  chmod 600 "${ENV_FILE}"
  log "[ok] token generated"
else
  log "[skip] token already exists"
fi

log "[3/5] launchd plist"
sed -e "s|@PYTHON@|${PY}|g" \
    -e "s|@PREFIX@|${PREFIX}|g" \
    -e "s|@PORT@|${PORT}|g" \
    -e "s|@ENV_FILE@|${ENV_FILE}|g" \
    "${HERE}/com.gama.harness.plist" > "${PLIST}"
chmod 644 "${PLIST}"
chown root:wheel "${PLIST}"

log "[4/5] loading service"
launchctl bootout system "${PLIST}" 2>/dev/null || true
launchctl bootstrap system "${PLIST}"
launchctl enable "system/${LABEL}" 2>/dev/null || true

log "[5/5] health check :${PORT}"
ok=0
for _ in $(seq 1 20); do
  if curl -fsS --max-time 2 "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then ok=1; break; fi
  sleep 1
done
if [ "${ok}" = "1" ]; then
  log "[ok] health check passed — GAMACODE is running on :${PORT}"
else
  log "[warn] health check failed; inspect: tail -f ${PREFIX}/harness.log"
fi
log "Installed: ${PREFIX}  |  token: ${ENV_FILE}"
