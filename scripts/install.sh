#!/usr/bin/env bash
# scripts/install.sh — jednostavan ulaz za instalaciju GAMA Harness-a.
#
#   ./scripts/install.sh [--prefix /opt/gama-harness] [--no-service] [--port 7125]
#                        [--user root] [--dry-run] [--uninstall] [--purge]
#
# Tanki wrapper oko packaging/install.sh (kanonska logika: kopiranje, env+token,
# systemd unit, idempotentno). Detalji: bash packaging/install.sh --help
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${HERE}/.." && pwd)"
INSTALLER="${ROOT}/packaging/install.sh"

if [ ! -f "${INSTALLER}" ]; then
  echo "GRESKA: nema ${INSTALLER} (pokreni iz raspakovanog release tara)" >&2
  exit 1
fi

# --uninstall preusmjeri na zaseban skript (ili proslijedi instalateru).
for a in "$@"; do
  if [ "$a" = "--uninstall" ]; then
    exec bash "${HERE}/uninstall.sh" "${@/--uninstall/}"
  fi
done

exec bash "${INSTALLER}" "$@"
