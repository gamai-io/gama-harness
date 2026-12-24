#!/bin/sh
# Debian launcher: run from ~/.gamacodecode when writable, otherwise keep a per-user writable copy.
APP="~/.gamacodecode"
VER="$(cat "${APP}/VERSION" 2>/dev/null || echo unknown)"
if [ -w "${APP}" ]; then
  exec "${APP}/gamacode" "$@"
fi
DATA="${XDG_DATA_HOME:-$HOME/.local/share}/gamacode"
if [ ! -x "${DATA}/gamacode" ] || [ "$(cat "${DATA}/VERSION" 2>/dev/null || echo '')" != "${VER}" ]; then
  mkdir -p "${DATA}"
  cp -a "${APP}/." "${DATA}/"
fi
exec "${DATA}/gamacode" "$@"
