# syntax=docker/dockerfile:1.7
# ==========================================================
# GAMA Harness — slim, non-root, secret-free image
# Build (iz korijena repozitorija):
#   docker build -t gama-harness:test -f packaging/Dockerfile .
# Kontekst filtrira root .dockerignore (vrijedi i za legacy builder).
# ==========================================================

# ---------- stage 1: prepare + fail-closed secret check ----------
FROM python:3.12-slim AS app

WORKDIR /src
COPY . /src

# Defense-in-depth: remove anything that could leak past .dockerignore,
# then fail the build if a secret or forbidden config is still found.
RUN set -eu; \
    find /src -maxdepth 3 -type f \( \
        -name 'providers.json' -o -name 'providers.json.*' -o \
        -name 'openrouter_free.json' -o \
        -name 'litellm_config.yaml' -o -name 'litellm_config.yaml.*' -o \
        -name 'hosts.json' -o -name 'harness.json' -o -name 'harness.json.*' -o \
        -name 'test_providers.json' -o -name 'tokens.json' -o \
        -name 'sigil_control_token' -o -name '.claude_web_token' -o \
        -name '.deepseek_web_token' -o -name '*.pem' -o -name '*.key' -o \
        -name '*.bak*' -o -name '.env' -o -name '.env.*' \
    \) -delete; \
    rm -rf /src/.git /src/.venv /src/research /src/tests /src/lsp \
           /src/_gtl_keys /src/_journal /src/checkpoints /src/snapshots \
           /src/out /src/dist /src/node_modules; \
    echo '[security] scanning staged tree for secrets...'; \
    if grep -rIlE '(\bsk-[A-Za-z0-9_-]{20,}|\bsk-ant-[A-Za-z0-9_-]{20,}|\bsk-or-v1-[A-Za-z0-9]{40,}|\bgsk_[A-Za-z0-9]{20,}|\bcsk-[A-Za-z0-9]{20,}|\bnvapi-[A-Za-z0-9_-]{20,}|\bxai-[A-Za-z0-9]{20,}|\bhf_[A-Za-z0-9]{20,}|\bAIza[0-9A-Za-z_-]{30,}|\bGOCSPX-[A-Za-z0-9_-]{20,}|\bAKIA[0-9A-Z]{16}|\bghp_[A-Za-z0-9]{30,}|-----BEGIN (RSA|OPENSSH|PRIVATE))' /src > /tmp/leaks.txt 2>/dev/null; then \
        echo '[security] SECRET LEAK DETECTED — build aborted:'; \
        sed 's#^#  - #' /tmp/leaks.txt; \
        exit 1; \
    fi; \
    echo '[security] OK: 0 secrets in staged tree'

# ---------- stage 2: runtime (slim, non-root) ----------
FROM python:3.12-slim AS runtime

LABEL org.opencontainers.image.title="gama-harness" \
      org.opencontainers.image.description="GAMA Harness — smart agent HTTP server (:7125)" \
      org.opencontainers.image.version="1.62.85"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/opt/gama-harness \
    GAMA_HARNESS_PORT=7125 \
    HARNESS_PORT=7125 \
    GAMA_HOST=0.0.0.0 \
    HOME=/opt/gama-harness

# ----------------------------------------------------------
# Runtime ENV (set with `docker run`/`--env-file`; NEVER bake into the image):
#   HARNESS_LLM_BASE   e.g. https://api.openai.com/v1  (required for LLM calls in the container;
#                      bez njega default je interni http://127.0.0.1:8070/v1 koji
#                      reachable from the container)
#   HARNESS_LLM_KEY    provider API key (or mount a providers.json — not included here)
#   HARNESS_MODEL      e.g. your-model-name (must exist on the provider)
#   GAMA_HARNESS_TOKEN Bearer/X-Token auth token (empty = auth disabled)
#   GAMA_AUTH_TOKENS=1 enable multi-token auth (GAMA_AUTH_TOKENS_PATH)
#
# SQL Server (optional gama_sql / pymssql) — environment names:
#   GAMA_SQL_TS_HOST   host (Tailscale IP, npr. 127.0.0.1)
#   GAMA_SQL_USER      database user (default: sa)
#   GAMA_SQL_PASSWORD  database password (required to enable SQL tools)
#   GAMA_SQL_TIMEOUT_S / GAMA_SQL_QUERY_TIMEOUT / GAMA_SQL_LOGIN_TIMEOUT (optional)
# Entrypoint also accepts GAMA_SQL_HOST and GAMA_SQL_PORT
# and maps them to GAMA_SQL_TS_HOST ("host:port" — supported by pymssql).
#
# Note: SQL and fleet tools need network access. Recommended:
# `--network host` (see packaging/docker-compose.yml); bridge mode works
# kroz NAT hosta uz `--add-host=host.docker.internal:host-gateway`.
# ----------------------------------------------------------

WORKDIR /opt/gama-harness

COPY --from=app /src /opt/gama-harness

# Runtime dependencies:
#   requests - LLM/HTTP put (pyproject [http])
#   pymssql  - gama_sql / SQL Server put (LOCAL_SQL_V1); bez njega SQL alat pada
# Ostali third-party importi u gama_harness.py (PyYAML, psutil, Pillow, pypdf...)
# are optional and lazy/guarded — install only what you use.
RUN pip install --no-cache-dir "requests>=2.31" "pymssql>=2.2"

# Entrypoint mapira GAMA_SQL_HOST/GAMA_SQL_PORT -> GAMA_SQL_TS_HOST i
# GAMA_LLM_* -> HARNESS_LLM_* (bez izmjene gama_harness.py).
COPY packaging/docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod 0755 /usr/local/bin/docker-entrypoint.sh

# non-root korisnik; WORKDIR mora biti writable (runtime stanje harnessa)
RUN useradd --system --uid 10001 --home-dir /opt/gama-harness \
            --shell /usr/sbin/nologin gama \
 && chown -R 10001:0 /opt/gama-harness \
 && chmod 0775 /opt/gama-harness

USER 10001

EXPOSE 7125

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python3", "-c", "import os,urllib.request,sys; p=os.environ.get('HARNESS_PORT') or os.environ.get('GAMA_HARNESS_PORT') or '7125'; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:%s/health' % p, timeout=3).status == 200 else 1)"]

ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
CMD ["python3", "gama_harness.py"]
