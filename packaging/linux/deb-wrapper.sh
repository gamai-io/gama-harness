#!/bin/sh
# Debian launcher: copy the packaged app into a per-user writable directory on first run/upgrade,
# preserving the user's existing config.env.
set -e
APP="/usr/lib/gamacode"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}/GAMACODE"
VER="$(cat "${APP}/VERSION" 2>/dev/null || echo unknown)"
if [ ! -x "${DATA}/gamacode" ] || [ "$(cat "${DATA}/VERSION" 2>/dev/null || echo '')" != "${VER}" ]; then
  mkdir -p "${DATA}"
  TMP_CFG=""
  if [ -f "${DATA}/config.env" ]; then
    TMP_CFG="$(mktemp)"
    cp -f "${DATA}/config.env" "${TMP_CFG}"
  fi
  cp -a "${APP}/." "${DATA}/"
  if [ -n "${TMP_CFG}" ]; then cp -f "${TMP_CFG}" "${DATA}/config.env"; rm -f "${TMP_CFG}"; fi
fi
exec "${DATA}/gamacode" "$@"
