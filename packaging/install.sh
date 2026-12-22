#!/usr/bin/env bash
# GAMA Harness installer — idempotent.
# Usage:
#   bash packaging/install.sh [--prefix DIR] [--user USER] [--group GROUP] [--port PORT]
#                             [--rootless] [--no-service] [--dry-run] [--render-unit FILE] [--uninstall]
set -euo pipefail

PREFIX="/opt/gama-harness"
RUN_USER="${GAMA_USER:-}"
RUN_GROUP="${GAMA_GROUP:-}"
PORT="7125"
DRY_RUN=0
UNINSTALL=0
PURGE=0
NO_SERVICE=0
ROOTLESS=0
RENDER_UNIT=""

UNIT_NAME="gama-harness.service"
ENV_FILE="${GAMA_ENV_FILE:-/etc/gama-harness.env}"
UNIT_DIR="${GAMA_UNIT_DIR:-/etc/systemd/system}"
CLI_DST="${GAMA_CLI_DST:-/usr/local/bin/gama-harness}"

# systemctl may only touch the real system unit directory. If
# GAMA_UNIT_DIR is overridden (e.g. /tmp in tests), skip systemctl
# so the production service is not touched.
USE_SYSTEMCTL=1
if [ -n "${GAMA_UNIT_DIR:-}" ] && [ "${GAMA_UNIT_DIR}" != "/etc/systemd/system" ]; then
  USE_SYSTEMCTL=0
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
PKG_DIR="${SCRIPT_DIR}"

log() { printf '%s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

# run <cmd...> — print only in dry-run, otherwise execute
run() {
  if [ "${DRY_RUN}" = "1" ]; then
    log "[dry-run] $*"
  else
    log "[run] $*"
    "$@"
  fi
}

usage() {
  cat <<EOF
GAMA Harness installer

  --prefix DIR    install directory (default: ${PREFIX})
  --user USER     systemd service user (default: root; rootless: gama)
  --group GROUP   systemd service group (default: user primary group)
  --rootless      OPT-IN: User/Group=gama + ProtectSystem=strict/PrivateTmp/NoNewPrivileges
                  hardening block in the unit (root install is unchanged without this flag)
  --port PORT     TCP port (default: ${PORT})
  --no-service    copy files and env, but do NOT install/start the systemd unit
  --dry-run       print steps only, change nothing
  --render-unit FILE  render the systemd unit to FILE and exit (no install)
  --uninstall     stop/disable the service and remove the unit (data stays)
  --purge         with --uninstall also remove PREFIX, env file, and CLI
  -h, --help      show this help

Env overrides: GAMA_USER, GAMA_GROUP, GAMA_ENV_FILE, GAMA_UNIT_DIR, GAMA_CLI_DST.
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --prefix) PREFIX="${2:?--prefix requires a value}"; shift 2 ;;
    --user) RUN_USER="${2:?--user requires a value}"; shift 2 ;;
    --group) RUN_GROUP="${2:?--group requires a value}"; shift 2 ;;
    --rootless) ROOTLESS=1; shift ;;
    --port) PORT="${2:?--port requires a value}"; shift 2 ;;
    --no-service) NO_SERVICE=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --render-unit) RENDER_UNIT="${2:?--render-unit requires a value}"; shift 2 ;;
    --uninstall) UNINSTALL=1; shift ;;
    --purge) PURGE=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown argument: $1 (see --help)" ;;
  esac
done

case "${PORT}" in
  ''|*[!0-9]*) die "port must be a number: ${PORT}" ;;
esac
if [ "${PORT}" -lt 1 ] || [ "${PORT}" -gt 65535 ]; then
  die "port out of range 1-65535: ${PORT}"
fi

# --- user/group defaults (rootless is opt-in; root default is unchanged) ---
if [ -z "${RUN_USER}" ]; then
  if [ "${ROOTLESS}" = "1" ]; then
    RUN_USER="gama"
  else
    RUN_USER="root"
  fi
fi
if [ "${ROOTLESS}" = "1" ] && { [ "${RUN_USER}" = "root" ] || [ "${RUN_USER}" = "0" ]; }; then
  die "--rootless requires a non-root user (e.g. --user gama); got: ${RUN_USER}"
fi
case "${RUN_USER}" in
  *[!A-Za-z0-9_.-]*) die "invalid --user/GAMA_USER: ${RUN_USER}" ;;
esac
if [ -z "${RUN_GROUP}" ]; then
  if RUN_GROUP="$(id -gn "${RUN_USER}" 2>/dev/null)"; then
    :
  else
    RUN_GROUP="${RUN_USER}"
  fi
fi
case "${RUN_GROUP}" in
  *[!A-Za-z0-9_.-]*) die "invalid --group/GAMA_GROUP: ${RUN_GROUP}" ;;
esac

# render_unit_content — replaces placeholders in the unit template.
# Root mode strips the ROOTLESS_ONLY block; --rootless keeps it.
render_unit_content() {
  local tpl="${PKG_DIR}/gama-harness.service.template"
  [ -f "${tpl}" ] || die "template not found: ${tpl}"
  if [ "${ROOTLESS}" = "1" ]; then
    sed -e '/^# ROOTLESS_ONLY_BEGIN$/d' \
        -e '/^# ROOTLESS_ONLY_END$/d' \
        -e "s|@PREFIX@|${PREFIX}|g" \
        -e "s|@PORT@|${PORT}|g" \
        -e "s|@USER@|${RUN_USER}|g" \
        -e "s|@GROUP@|${RUN_GROUP}|g" \
        -e "s|@ENVFILE@|${ENV_FILE}|g" \
        "${tpl}"
  else
    sed -e '/^# ROOTLESS_ONLY_BEGIN$/,/^# ROOTLESS_ONLY_END$/d' \
        -e "s|@PREFIX@|${PREFIX}|g" \
        -e "s|@PORT@|${PORT}|g" \
        -e "s|@USER@|${RUN_USER}|g" \
        -e "s|@GROUP@|${RUN_GROUP}|g" \
        -e "s|@ENVFILE@|${ENV_FILE}|g" \
        "${tpl}"
  fi
}

if [ -n "${RENDER_UNIT}" ]; then
  RENDER_DIR="$(dirname "${RENDER_UNIT}")"
  mkdir -p "${RENDER_DIR}"
  RENDER_TMP="$(mktemp "${RENDER_DIR}/.gama-unit.XXXXXX")"
  render_unit_content > "${RENDER_TMP}"
  chmod 644 "${RENDER_TMP}"
  mv -f "${RENDER_TMP}" "${RENDER_UNIT}"
  log "[ok] unit rendered: ${RENDER_UNIT} (user=${RUN_USER} group=${RUN_GROUP} rootless=${ROOTLESS})"
  exit 0
fi

log "GAMA Harness installer"
log "  prefix : ${PREFIX}"
log "  user   : ${RUN_USER}"
log "  group  : ${RUN_GROUP}"
log "  port   : ${PORT}"
log "  env    : ${ENV_FILE}"
log "  unit   : ${UNIT_DIR}/${UNIT_NAME}"
log "  cli    : ${CLI_DST}"
if [ "${ROOTLESS}" = "1" ]; then
  log "  mode   : rootless (opt-in hardening block enabled)"
else
  log "  mode   : normal (root-compatible, no rootless block)"
fi
if [ "${DRY_RUN}" = "1" ]; then log "  mode   : dry-run (nothing is changed)"; fi
if [ "${NO_SERVICE}" = "1" ]; then log "  service: skipped (--no-service)"; fi

# --- Python check (read-only, runs in dry-run too) ---
if ! command -v python3 >/dev/null 2>&1; then
  die "python3 is not installed"
fi
if ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
  die "python3 >= 3.10 is required (found: $(python3 -V 2>&1))"
fi
log "[ok] python3 $(python3 -V 2>&1 | awk '{print $2}')"

if [ "${UNINSTALL}" = "1" ]; then
  if [ "${DRY_RUN}" != "1" ] && [ "$(id -u)" -ne 0 ]; then
    die "--uninstall requires root (or --dry-run)"
  fi
  if [ "${USE_SYSTEMCTL}" = "1" ] && command -v systemctl >/dev/null 2>&1; then
    run systemctl disable --now "${UNIT_NAME}" || true
  fi
  if [ -f "${UNIT_DIR}/${UNIT_NAME}" ]; then
    run rm -f "${UNIT_DIR}/${UNIT_NAME}"
  fi
  if [ "${USE_SYSTEMCTL}" = "1" ] && command -v systemctl >/dev/null 2>&1; then
    run systemctl daemon-reload || true
  fi
  if [ "${PURGE}" = "1" ]; then
    run rm -rf "${PREFIX}"
    run rm -f "${ENV_FILE}" "${CLI_DST}"
  fi
  log "Uninstall complete (data kept: ${PREFIX}, ${ENV_FILE})"
  exit 0
fi

if [ "${DRY_RUN}" != "1" ] && [ "$(id -u)" -ne 0 ]; then
  die "installation requires root (or use --dry-run)"
fi

# In a real rootless install the user/group must exist (dry-run/render checks are skipped).
if [ "${ROOTLESS}" = "1" ] && [ "${DRY_RUN}" != "1" ]; then
  id -u "${RUN_USER}" >/dev/null 2>&1 || die "rootless user does not exist: ${RUN_USER}"
  getent group "${RUN_GROUP}" >/dev/null 2>&1 || die "rootless group does not exist: ${RUN_GROUP}"
fi

# --- 1) copy files ---
SRC_REAL="$(readlink -f "${SRC_DIR}" 2>/dev/null || printf '%s' "${SRC_DIR}")"
PREFIX_REAL="$(readlink -f "${PREFIX}" 2>/dev/null || printf '%s' "${PREFIX}")"
if [ "${SRC_REAL}" = "${PREFIX_REAL}" ]; then
  log "[skip] source is already the install directory (${PREFIX}) — copy skipped"
else
  run mkdir -p "${PREFIX}"
  if command -v rsync >/dev/null 2>&1; then
    run rsync -a \
      --exclude 'tests/' --exclude '__pycache__/' --exclude 'snapshots/' \
      --exclude '*.bak*' --exclude '.git/' --exclude '.pytest_cache/' \
      --exclude '.ruff_cache/' --exclude '.coverage' --exclude '.serena/' \
      "${SRC_DIR}/" "${PREFIX}/"
  else
    run cp -a "${SRC_DIR}/." "${PREFIX}/"
    run find "${PREFIX}" -name '__pycache__' -type d -prune -exec rm -rf {} +
    run find "${PREFIX}" -name '*.bak*' -type f -delete
  fi
fi

# --- 1b) check: all gama_*.py were copied (including new modules) ---
if [ "${DRY_RUN}" != "1" ]; then
  MISSING_PY=0
  COPIED_PY=0
  for src in "${SRC_DIR}"/gama_*.py; do
    [ -e "${src}" ] || continue
    base="$(basename "${src}")"
    if [ -f "${PREFIX}/${base}" ]; then
      COPIED_PY=$((COPIED_PY + 1))
    else
      log "[warn] not copied: ${base}"
      MISSING_PY=$((MISSING_PY + 1))
    fi
  done
  if [ "${MISSING_PY}" -eq 0 ]; then
    log "[ok] gama_*.py copied (${COPIED_PY})"
  else
    die "${MISSING_PY} gama_*.py files were not copied to ${PREFIX}"
  fi
fi

# --- 2) env file + token ---
NEED_TOKEN=0
if [ ! -f "${ENV_FILE}" ]; then
  run mkdir -p "$(dirname "${ENV_FILE}")"
  run install -m 600 "${PKG_DIR}/gama-harness.env.example" "${ENV_FILE}"
  NEED_TOKEN=1
else
  CUR_TOKEN="$(grep -E '^GAMA_HARNESS_TOKEN=' "${ENV_FILE}" 2>/dev/null | head -n1 | cut -d= -f2- || true)"
  if [ -z "${CUR_TOKEN}" ] || [ "${CUR_TOKEN}" = "promijeni-me" ] || [ "${CUR_TOKEN}" = "replace-with-a-long-random-token" ]; then
    NEED_TOKEN=1
  fi
  run chmod 600 "${ENV_FILE}"
fi
if [ "${NEED_TOKEN}" = "1" ]; then
  NEW_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
  if [ "${DRY_RUN}" = "1" ]; then
    log "[dry-run] set GAMA_HARNESS_TOKEN=<random 32B token> in ${ENV_FILE}"
  else
    python3 - "${ENV_FILE}" "${NEW_TOKEN}" <<'PY'
import re, sys
path, tok = sys.argv[1], sys.argv[2]
with open(path, "r", encoding="utf-8") as f:
    txt = f.read()
if re.search(r"(?m)^GAMA_HARNESS_TOKEN=", txt):
    txt = re.sub(r"(?m)^GAMA_HARNESS_TOKEN=.*$", "GAMA_HARNESS_TOKEN=" + tok, txt)
else:
    txt = txt.rstrip("\n") + "\nGAMA_HARNESS_TOKEN=" + tok + "\n"
with open(path, "w", encoding="utf-8") as f:
    f.write(txt)
PY
    chmod 600 "${ENV_FILE}"
    log "[ok] generated GAMA_HARNESS_TOKEN"
  fi
else
  log "[skip] token already exists in ${ENV_FILE}"
fi

# In rootless mode the service (User=gama) must read the env file but not write it:
# 0640 root:<group>. Root mode stays 0600 root:root as before.
if [ "${ROOTLESS}" = "1" ]; then
  if [ "${DRY_RUN}" = "1" ]; then
    log "[dry-run] chown root:${RUN_GROUP} ${ENV_FILE}; chmod 640 ${ENV_FILE}"
  else
    chown "root:${RUN_GROUP}" "${ENV_FILE}"
    chmod 640 "${ENV_FILE}"
    log "[ok] env file 0640 root:${RUN_GROUP} (rootless)"
  fi
fi

# --- 3) CLI wrapper ---
if [ -f "${PKG_DIR}/gama-harness" ]; then
  run mkdir -p "$(dirname "${CLI_DST}")"
  run install -m 755 "${PKG_DIR}/gama-harness" "${CLI_DST}"
else
  log "[warn] ${PKG_DIR}/gama-harness not found — CLI skipped"
fi

# --- 4) systemd unit from template ---
if [ "${NO_SERVICE}" = "1" ]; then
  log "[skip] --no-service: systemd unit not installed (${UNIT_DIR}/${UNIT_NAME})"
else
  TPL="${PKG_DIR}/gama-harness.service.template"
  [ -f "${TPL}" ] || die "template not found: ${TPL}"
  if [ "${DRY_RUN}" = "1" ]; then
    if [ "${ROOTLESS}" = "1" ]; then
      log "[dry-run] render @PREFIX@/@PORT@/@USER@/@GROUP@/@ENVFILE@ + rootless hardening -> ${UNIT_DIR}/${UNIT_NAME}"
    else
      log "[dry-run] render @PREFIX@/@PORT@/@USER@/@GROUP@/@ENVFILE@ (no rootless block) -> ${UNIT_DIR}/${UNIT_NAME}"
    fi
  else
    mkdir -p "${UNIT_DIR}"
    UNIT_TMP="$(mktemp "${UNIT_DIR}/.${UNIT_NAME}.XXXXXX")"
    render_unit_content > "${UNIT_TMP}"
    chmod 644 "${UNIT_TMP}"
    mv -f "${UNIT_TMP}" "${UNIT_DIR}/${UNIT_NAME}"
    log "[ok] unit installed: ${UNIT_DIR}/${UNIT_NAME}"
  fi
fi

# --- 5) systemd reload/enable ---
if [ "${NO_SERVICE}" = "1" ]; then
  log "[skip] --no-service: systemd daemon-reload/enable skipped"
elif [ "${USE_SYSTEMCTL}" = "1" ] && command -v systemctl >/dev/null 2>&1; then
  run systemctl daemon-reload
  run systemctl enable --now "${UNIT_NAME}"
else
  log "[warn] systemctl skipped (not available or GAMA_UNIT_DIR overridden)"
fi

if [ "${DRY_RUN}" = "1" ]; then
  log "dry-run complete — nothing was changed."
elif [ "${NO_SERVICE}" = "1" ]; then
  log "Installation complete (no service). Run manually: GAMA_HARNESS_PORT=${PORT} HARNESS_PORT=${PORT} python3 ${PREFIX}/gama_harness.py"
else
  log "Installation complete. Verify: systemctl status ${UNIT_NAME} && gama-harness doctor"
fi
