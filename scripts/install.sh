#!/usr/bin/env bash
# scripts/install.sh — simple entry point for GAMACODE / GAMA Harness installation.
#
#   ./scripts/install.sh [--prefix /opt/gama-harness] [--no-service] [--port 7125]
#                        [--user root] [--dry-run] [--uninstall] [--purge]
#
# Thin wrapper around packaging/install.sh (copy, env+token, systemd unit,
# idempotent). Details: bash packaging/install.sh --help
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${HERE}/.." && pwd)"
INSTALLER="${ROOT}/packaging/install.sh"

if [ ! -f "${INSTALLER}" ]; then
  echo "ERROR: missing ${INSTALLER} (run from an unpacked release archive)" >&2
  exit 1
fi

# --uninstall redirects to a separate script (or passes through).
for a in "$@"; do
  if [ "$a" = "--uninstall" ]; then
    exec bash "${HERE}/uninstall.sh" "${@/--uninstall/}"
  fi
done

exec bash "${INSTALLER}" "$@"
