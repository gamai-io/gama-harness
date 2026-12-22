#!/bin/sh
# GAMA Harness container entrypoint (packaging only; gama_harness.py nije mijenjan).
#
# Cilj: prihvatiti standardna GAMA_SQL_* imena bez hardkodiranja u kodu.
# gama_harness.py cita GAMA_SQL_TS_HOST (Tailscale host) i fiksni port 1433,
# pa ovdje mapiramo GAMA_SQL_HOST/GAMA_SQL_PORT u taj oblik.
# pymssql prihvata "host:port" u server argumentu (provjereno 2026-11-12).
set -eu

if [ -n "${GAMA_SQL_HOST:-}" ]; then
    if [ -n "${GAMA_SQL_PORT:-}" ]; then
        export GAMA_SQL_TS_HOST="${GAMA_SQL_HOST}:${GAMA_SQL_PORT}"
    else
        export GAMA_SQL_TS_HOST="${GAMA_SQL_HOST}"
    fi
fi

# LLM aliasi (neke masine/instalateri koriste GAMA_LLM_* umjesto HARNESS_LLM_*)
if [ -z "${HARNESS_LLM_KEY:-}" ] && [ -n "${GAMA_LLM_KEY:-}" ]; then
    export HARNESS_LLM_KEY="${GAMA_LLM_KEY}"
fi
if [ -z "${HARNESS_LLM_BASE:-}" ] && [ -n "${GAMA_LLM_BASE:-}" ]; then
    export HARNESS_LLM_BASE="${GAMA_LLM_BASE}"
fi

# Vidljivost konfiguracije bez ikakvog ispisivanja tajni.
if [ -z "${GAMA_SQL_PASSWORD:-}" ]; then
    echo "[entrypoint] INFO: GAMA_SQL_PASSWORD nije postavljen - gama_sql alat je nedostupan." >&2
fi

exec "$@"
