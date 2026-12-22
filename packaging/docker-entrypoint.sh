#!/bin/sh
# GAMACODE / GAMA Harness container entrypoint.
# Maps common environment aliases and never prints secrets.
set -eu

# Optional SQL aliases: gama_harness reads GAMA_SQL_TS_HOST.
if [ -n "${GAMA_SQL_HOST:-}" ]; then
    if [ -n "${GAMA_SQL_PORT:-}" ]; then
        export GAMA_SQL_TS_HOST="${GAMA_SQL_HOST}:${GAMA_SQL_PORT}"
    else
        export GAMA_SQL_TS_HOST="${GAMA_SQL_HOST}"
    fi
fi

# LLM aliases: GAMA_LLM_* -> HARNESS_LLM_*.
if [ -z "${HARNESS_LLM_KEY:-}" ] && [ -n "${GAMA_LLM_KEY:-}" ]; then
    export HARNESS_LLM_KEY="${GAMA_LLM_KEY}"
fi
if [ -z "${HARNESS_LLM_BASE:-}" ] && [ -n "${GAMA_LLM_BASE:-}" ]; then
    export HARNESS_LLM_BASE="${GAMA_LLM_BASE}"
fi

if [ -z "${GAMA_SQL_PASSWORD:-}" ]; then
    echo "[entrypoint] INFO: GAMA_SQL_PASSWORD is not set - SQL tools are unavailable." >&2
fi

exec "$@"
