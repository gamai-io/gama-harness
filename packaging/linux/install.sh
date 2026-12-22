#!/usr/bin/env bash
# GAMACODE Linux desktop installer (per-user, self-contained bundle).
# Usage: ./install.sh [--prefix DIR] [--port 7125] [--no-start]
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${HOME}/.local/share/GAMACODE"
PORT="7125"
START=1
while [ $# -gt 0 ]; do
  case "$1" in
    --prefix) PREFIX="${2:?}"; shift 2 ;;
    --port) PORT="${2:?}"; shift 2 ;;
    --no-start) START=0; shift ;;
    -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
    *) echo "ERROR: unknown argument: $1" >&2; exit 1 ;;
  esac
done
case "$PORT" in ''|*[!0-9]*) echo "ERROR: port must be numeric" >&2; exit 1 ;; esac
SRC="${HERE}/GAMACODE"
[ -x "${SRC}/gamacode" ] || { echo "ERROR: bundle not found at ${SRC}" >&2; exit 1; }
if [ ! -w "$(dirname "$PREFIX")" ] && [ ! -d "$PREFIX" ]; then mkdir -p "$PREFIX" 2>/dev/null || true; fi
echo "[1/4] Installing GAMACODE to ${PREFIX}"
mkdir -p "${PREFIX}"
# Preserve existing user config/providers if upgrading in place.
TMP_CFG=""
if [ -f "${PREFIX}/config.env" ]; then TMP_CFG="$(mktemp)"; cp -f "${PREFIX}/config.env" "$TMP_CFG"; fi
cp -a "${SRC}/." "${PREFIX}/"
if [ -n "$TMP_CFG" ] && [ -f "$TMP_CFG" ]; then cp -f "$TMP_CFG" "${PREFIX}/config.env"; rm -f "$TMP_CFG"; fi
# Ensure config.env exists with the requested port (created on first run too, but set port now).
if [ ! -f "${PREFIX}/config.env" ]; then
  TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))' 2>/dev/null || head -c 32 /dev/urandom | base64 | tr -dc 'A-Za-z0-9_-')"
  cat > "${PREFIX}/config.env" <<EOF
# GAMACODE / GAMA Harness configuration (keep private)
HARNESS_PORT=${PORT}
GAMA_HARNESS_PORT=${PORT}
GAMA_HOST=127.0.0.1
GAMA_PROFILE=external
GAMA_HARNESS_TOKEN=${TOKEN}
GAMA_REQUIRE_TOKEN_LOOPBACK=1
GAMA_AUTH_TOKENS=1
GAMA_SESS_ISOLATION=1
GAMA_APPROVALS_FLOW=1
GAMA_REDACT_OUT=1
GAMA_FASTPATH=0
HARNESS_LLM_BASE=https://api.openai.com/v1
HARNESS_LLM_KEY=replace-with-your-api-key
HARNESS_MODEL=gpt-4o-mini
GAMA_EXTRA_MCP=
EOF
  chmod 600 "${PREFIX}/config.env"
else
  sed -i -E "s/^HARNESS_PORT=.*/HARNESS_PORT=${PORT}/; s/^GAMA_HARNESS_PORT=.*/GAMA_HARNESS_PORT=${PORT}/" "${PREFIX}/config.env" || true
fi
echo "[2/4] Creating launcher + desktop entry"
BIN_DIR="${HOME}/.local/bin"; mkdir -p "$BIN_DIR"
cat > "${BIN_DIR}/gamacode" <<EOF
#!/bin/sh
exec "${PREFIX}/gamacode" "\$@"
EOF
chmod +x "${BIN_DIR}/gamacode"
APPS_DIR="${HOME}/.local/share/applications"; mkdir -p "$APPS_DIR"
cat > "${APPS_DIR}/gamacode.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=GAMACODE
Comment=Self-hosted BYOK AI agent workbench
Exec=${BIN_DIR}/gamacode
Terminal=false
Categories=Development;Utility;
StartupNotify=true
EOF
echo "[3/4] Done: ${BIN_DIR}/gamacode"
if [ "$START" = "1" ]; then
  echo "[4/4] Starting GAMACODE on port ${PORT}"
  (cd "${PREFIX}" && GAMACODE_OPEN_BROWSER=1 nohup "${PREFIX}/gamacode" >/dev/null 2>&1 &)
  for _ in $(seq 1 30); do
    if curl -fsS --max-time 2 "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then
      echo "[ok] GAMACODE is running: http://127.0.0.1:${PORT}/ui"
      echo "     Add your API key in Settings (gear) -> AI provider & API key."
      exit 0
    fi
    sleep 0.5
  done
  echo "[warn] Server did not become healthy yet; run '${BIN_DIR}/gamacode' and check ${PREFIX}/harness.log"
else
  echo "Start with: ${BIN_DIR}/gamacode"
  echo "Then open:  http://127.0.0.1:${PORT}/ui"
fi
