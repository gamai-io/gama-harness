#!/usr/bin/env bash
# Test pakovanja: dry-run ne smije nista mijenjati, skripte moraju biti sintaksno ispravne.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${HERE}/.." && pwd)"
FAILS=0

pass() { printf '[PASS] %s\n' "$*"; }
fail() { printf '[FAIL] %s\n' "$*"; FAILS=$((FAILS+1)); }

check_rc()      { if [ "$1" -eq 0 ]; then pass "$2"; else fail "$2 (rc=$1)"; fi; }
check_contains(){ case "$1" in *"$2"*) pass "$3" ;; *) fail "$3 (missing: $2)" ;; esac; }
check_file()    { if [ -f "$1" ]; then pass "$2"; else fail "$2 (missing $1)"; fi; }

TMP="$(mktemp -d /tmp/gama-pack-test.XXXXXX)"
SERVER_PID=""
cleanup() {
  if [ -n "${SERVER_PID}" ]; then kill "${SERVER_PID}" 2>/dev/null || true; fi
  rm -rf "${TMP}"
}
trap cleanup EXIT

PREFIX="${TMP}/opt/gama-harness"
ENV_FILE="${TMP}/etc/gama-harness.env"
UNIT_DIR="${TMP}/systemd"
CLI_DST="${TMP}/bin/gama-harness"

OUT="$(
  GAMA_ENV_FILE="${ENV_FILE}" \
  GAMA_UNIT_DIR="${UNIT_DIR}" \
  GAMA_CLI_DST="${CLI_DST}" \
  bash "${HERE}/install.sh" --dry-run --prefix "${PREFIX}" --user root --port 7126 2>&1
)"
RC=$?
check_rc "${RC}" "install.sh --dry-run rc=0"
check_contains "${OUT}" "dry-run" "output contains 'dry-run'"

if [ ! -e "${PREFIX}" ]; then pass "prefix not created in dry-run"; else fail "prefix was created: ${PREFIX}"; fi
if [ ! -e "${ENV_FILE}" ]; then pass "env file not created in dry-run"; else fail "env file was created: ${ENV_FILE}"; fi
if [ ! -e "${UNIT_DIR}/gama-harness.service" ]; then pass "unit not created in dry-run"; else fail "unit was created"; fi
if [ ! -e "${CLI_DST}" ]; then pass "CLI not created in dry-run"; else fail "CLI was created: ${CLI_DST}"; fi

LEFT="$(find "${TMP}" -mindepth 1 2>/dev/null | wc -l)"
if [ "${LEFT}" -eq 0 ]; then pass "temp directory is clean (nothing outside it)"; else fail "temp has ${LEFT} new entries"; fi

for s in "${HERE}/install.sh" "${HERE}/gama-harness" "${HERE}/test_packaging.sh"; do
  if bash -n "$s" 2>/dev/null; then pass "bash -n $(basename "$s")"; else fail "bash -n $(basename "$s")"; fi
done

# ---------- REAL INSTALL TEST (no Docker) ----------
# Actually installs into a temp prefix with --no-service, starts the harness and checks /health + /ui.
if [ "$(id -u)" -ne 0 ]; then
  echo "[SKIP] real install test requires root (skipped)"
else
  R_BASE="${TMP}/real"
  R_PREFIX="${R_BASE}/opt/gama-harness"
  R_ENV="${R_BASE}/etc/gama-harness.env"
  R_UNIT_DIR="${R_BASE}/systemd"
  R_CLI="${R_BASE}/bin/gama-harness"

  ROUT="$(
    GAMA_ENV_FILE="${R_ENV}" GAMA_UNIT_DIR="${R_UNIT_DIR}" GAMA_CLI_DST="${R_CLI}" \
    bash "${HERE}/install.sh" --prefix "${R_PREFIX}" --port 7199 --no-service 2>&1
  )"
  RC=$?
  check_rc "${RC}" "real install (--no-service) rc=0"
  check_contains "${ROUT}" "systemd unit not installed" "--no-service skips the unit"
  check_file "${R_PREFIX}/gama_harness.py" "gama_harness.py copied"
  check_file "${R_PREFIX}/ui/index.html" "ui/index.html copied"
  check_file "${R_ENV}" "env file created"
  check_file "${R_CLI}" "CLI copied (and parent dir created)"
  if [ ! -d "${R_PREFIX}/tests" ]; then pass "tests/ excluded by installer"; else fail "tests/ was copied"; fi
  if [ ! -e "${R_UNIT_DIR}/gama-harness.service" ]; then pass "unit not created (--no-service)"; else fail "unit was created"; fi

  # New independent modules: check copying only if present in the source.
  for m in gama_eval.py gama_acp.py gama_tui.py; do
    if [ -f "${ROOT}/${m}" ]; then
      check_file "${R_PREFIX}/${m}" "${m} copied"
    else
      echo "[SKIP] ${m} not in source yet (work in progress)"
    fi
  done

  # CLI must expose eval/tui/acp commands.
  for c in eval tui acp; do
    if grep -qE "^[[:space:]]*${c}\)" "${R_CLI}" 2>/dev/null; then
      pass "CLI has command '${c}'"
    else
      fail "CLI missing command '${c}'"
    fi
  done

  MODE="$(stat -c '%a' "${R_ENV}" 2>/dev/null || echo '?')"
  if [ "${MODE}" = "600" ]; then pass "env file mode 600"; else fail "env mode=${MODE} (expected 600)"; fi

  RPORT="$(python3 - <<'PY'
import socket
s = socket.socket()
s.bind(("127.0.0.1", 0))
print(s.getsockname()[1])
s.close()
PY
)"
  # HARNESS_PORT is the env var the harness reads (GAMA_HARNESS_PORT is only an example in the env file).
  GAMA_HARNESS_TOKEN=testtoken GAMA_HARNESS_PORT="${RPORT}" HARNESS_PORT="${RPORT}" \
    python3 "${R_PREFIX}/gama_harness.py" >"${R_BASE}/gh.log" 2>&1 &
  SERVER_PID=$!

  HEALTH=""
  for _ in $(seq 1 40); do
    HEALTH="$(curl -s -m 2 "http://127.0.0.1:${RPORT}/health" 2>/dev/null || true)"
    case "${HEALTH}" in *'"ok": true'*) break ;; esac
    sleep 0.5
  done
  check_contains "${HEALTH}" '"ok": true' "instalirani harness /health ok (port ${RPORT})"
  UI_CODE="$(curl -s -o /dev/null -w '%{http_code}' -m 5 "http://127.0.0.1:${RPORT}/ui" 2>/dev/null || echo 000)"
  if [ "${UI_CODE}" = "200" ]; then pass "/ui vraca 200"; else fail "/ui vraca ${UI_CODE}"; fi

  if [ -n "${SERVER_PID}" ]; then
    kill "${SERVER_PID}" 2>/dev/null || true
    wait "${SERVER_PID}" 2>/dev/null || true
  fi
  SERVER_PID=""
  sleep 1
  if curl -s -m 2 "http://127.0.0.1:${RPORT}/health" >/dev/null 2>&1; then
    fail "test server still listening after kill"
  else
    pass "test server stopped (killed only its PID)"
  fi
fi

TPL="${HERE}/gama-harness.service.template"
check_file "${TPL}" "service template exists"
if grep -q '@PREFIX@' "${TPL}" && grep -q '@PORT@' "${TPL}"; then
  pass "template contains @PREFIX@ and @PORT@"
else
  fail "template does not contain @PREFIX@/@PORT@"
fi
if grep -q '@USER@' "${TPL}" && grep -q 'Restart=always' "${TPL}"; then
  pass "template contains @USER@ and Restart=always"
else
  fail "template does not contain @USER@/Restart=always"
fi

ENVEX="${HERE}/gama-harness.env.example"
check_file "${ENVEX}" "env example exists"
if grep -q '^GAMA_HARNESS_TOKEN=' "${ENVEX}"; then pass "env example has GAMA_HARNESS_TOKEN"; else fail "env example has no token"; fi

DOCKER="${HERE}/Dockerfile"
check_file "${DOCKER}" "Dockerfile exists"
if grep -q 'HEALTHCHECK' "${DOCKER}"; then pass "Dockerfile contains HEALTHCHECK"; else fail "Dockerfile has no HEALTHCHECK"; fi
if grep -q 'EXPOSE 7125' "${DOCKER}"; then pass "Dockerfile has EXPOSE 7125"; else fail "Dockerfile has no EXPOSE 7125"; fi
if grep -q 'python:3.12-slim' "${DOCKER}"; then pass "Dockerfile uses python:3.12-slim"; else fail "wrong base image"; fi
if [ "$(grep -c 'apt-get' "${DOCKER}" 2>/dev/null || true)" = "0" ]; then pass "Dockerfile has no apt-get"; else fail "Dockerfile contains apt-get"; fi
if grep -q 'urllib.request' "${DOCKER}"; then pass "HEALTHCHECK uses python urllib (no curl)"; else fail "HEALTHCHECK is not python-based"; fi
if grep -q 'curl' "${DOCKER}"; then fail "Dockerfile still contains curl"; else pass "Dockerfile without curl"; fi
if [ -f "${HERE}/README_DOCKER.md" ]; then pass "README_DOCKER.md exists"; else fail "README_DOCKER.md missing"; fi

check_file "${ROOT}/gama_harness.py" "gama_harness.py exists (untouched)"

# ---------- OPCIONO: DOCKER BUILD/RUN ----------
# Enable with GAMA_PACK_TEST_DOCKER=1. Docker test is strict only if pull succeeds;
# if the pull fails (e.g. DNS in the build environment) -> SKIP with a reason, not FAIL.
if [ "${GAMA_PACK_TEST_DOCKER:-0}" = "1" ]; then
  if ! command -v docker >/dev/null 2>&1; then
    echo "[SKIP] docker test: docker is not installed"
  else
    PULL_IMG="python:3.12-slim"
    PULL_LOG="${TMP}/docker-pull.log"
    PULL_OK=0
    if timeout 180 docker pull "${PULL_IMG}" >"${PULL_LOG}" 2>&1; then
      pass "docker pull ${PULL_IMG}"
      PULL_OK=1
    else
      echo "[SKIP] docker test: pull ${PULL_IMG} failed (DNS/network in build env). Last line: $(tail -n1 "${PULL_LOG}" 2>/dev/null)"
    fi

    if [ "${PULL_OK}" = "1" ]; then
      IMG="gama-harness:pkgtest"
      CTX="${TMP}/docker-ctx"
      DLOG="${TMP}/docker-build.log"
      mkdir -p "${CTX}"
      tar -C "${ROOT}" \
        --exclude=.git --exclude=tests --exclude=snapshots \
        --exclude=__pycache__ --exclude='*.pyc' --exclude='*.bak*' \
        --exclude=backups --exclude=checkpoints --exclude=packaging \
        --exclude=lsp --exclude=out --exclude=_changes --exclude=_journal \
        --exclude='*.log' --exclude='_*.db*' --exclude=_sessions.json \
        --exclude=_repo_index.json --exclude=gama_registry_cache.json \
        --exclude=.serena --exclude=.ruff_cache --exclude=.pytest_cache \
        -cf - . 2>/dev/null | tar -C "${CTX}" -xf - 2>/dev/null

      if ( cd "${CTX}" && timeout 600 docker build -q -t "${IMG}" -f "${HERE}/Dockerfile" . >"${DLOG}" 2>&1 ); then
        pass "docker build ${IMG}"
        if docker run -d --rm -p 7198:7125 -e GAMA_HARNESS_TOKEN=testtoken --name gh-it "${IMG}" >/dev/null 2>&1; then
          pass "docker run gh-it"
          DHEALTH=""
          for _ in $(seq 1 40); do
            DHEALTH="$(curl -s -m 2 "http://127.0.0.1:7198/health" 2>/dev/null || true)"
            case "${DHEALTH}" in *'"ok": true'*) break ;; esac
            sleep 0.5
          done
          check_contains "${DHEALTH}" '"ok": true' "docker /health ok"
          DUI="$(curl -s -o /dev/null -w '%{http_code}' -m 5 "http://127.0.0.1:7198/ui" 2>/dev/null || echo 000)"
          if [ "${DUI}" = "200" ]; then pass "docker /ui vraca 200"; else fail "docker /ui vraca ${DUI}"; fi
          docker rm -f gh-it >/dev/null 2>&1 || true
        else
          fail "docker run gh-it failed"
          docker rm -f gh-it >/dev/null 2>&1 || true
        fi
      else
        fail "docker build failed (see last line: $(tail -n1 "${DLOG}" 2>/dev/null))"
      fi
    fi
  fi
else
  echo "[SKIP] docker test (enable GAMA_PACK_TEST_DOCKER=1)"
fi

echo "-----------------------------------------------"
if [ "${FAILS}" -eq 0 ]; then
  echo "PASS (${FAILS} fail)"
  exit 0
else
  echo "FAIL (${FAILS} errors)"
  exit 1
fi
