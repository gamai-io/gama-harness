#!/usr/bin/env bash
# UI_E2E_SMOKE_V1 — start the harness offline on an ephemeral localhost port in an
# isolated env and run the read-only Playwright UI E2E tests against /ui.
# Test target: gama_dsc/tests/test_ui_e2e_browser.py + gama_dsc/tests/test_ui_i18n_browser.py
# (both MUST pass; any skip is treated as a failure so CI cannot silently skip).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d /tmp/gama_ui_e2e.XXXXXX)"
SERVER_PID=""

stop_server() {
  if [ -n "${SERVER_PID:-}" ]; then
    kill -TERM "$SERVER_PID" 2>/dev/null || true
    for _ in $(seq 1 50); do
      kill -0 "$SERVER_PID" 2>/dev/null || break
      sleep 0.1
    done
    if kill -0 "$SERVER_PID" 2>/dev/null; then
      kill -KILL "$SERVER_PID" 2>/dev/null || true
    fi
    wait "$SERVER_PID" 2>/dev/null || true
    SERVER_PID=""
  fi
}

cleanup() {
  stop_server
  rm -rf "$TMP"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

cd "$ROOT"

SRV="$TMP/server"
mkdir -p "$SRV/home" "$SRV/work" "$SRV/tmp" "$SRV/data" "$SRV/plugins" \
         "$SRV/shared/mcp-form-server" "$SRV/shared/memory"
: > "$TMP/smoke_empty.env"
: > "$SRV/no-hooks.json"
: > "$SRV/no-approvals.json"
: > "$SRV/no-policy.json"

PORT="$(python3 - <<'PY'
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.bind(("127.0.0.1", 0))
print(s.getsockname()[1])
s.close()
PY
)"
TOKEN="$(python3 - <<'PY'
import secrets
print("e2e-" + secrets.token_hex(16))
PY
)"

# Keep Playwright able to find the locally installed Chromium even though HOME is isolated.
PW_BROWSERS="${PLAYWRIGHT_BROWSERS_PATH:-}"
if [ -z "$PW_BROWSERS" ] && [ -n "${HOME:-}" ] && [ -d "$HOME/.cache/ms-playwright" ]; then
  PW_BROWSERS="$HOME/.cache/ms-playwright"
fi
ENV_EXTRA=()
if [ -n "$PW_BROWSERS" ]; then
  ENV_EXTRA+=("PLAYWRIGHT_BROWSERS_PATH=$PW_BROWSERS")
fi

(
  cd "$SRV/work"
  exec env -i \
    PATH="$PATH" \
    HOME="$SRV/home" \
    TMPDIR="$SRV/tmp" \
    XDG_CONFIG_HOME="$SRV/home/.config" \
    GAMA_HARNESS_ENVFILE="$TMP/smoke_empty.env" \
    GAMA_HARNESS_ENV="$TMP/smoke_empty.env" \
    GAMA_SHARED_ROOT="$SRV/shared" \
    GAMA_HARNESS_WORKDIR="$SRV/work" \
    GAMA_DATA_DIR="$SRV/data" \
    GAMA_PLUGIN_DIR="$SRV/plugins" \
    GAMA_PLUGINS_DISABLED="$SRV/no-plugins-disabled.json" \
    GAMA_HOST=127.0.0.1 \
    HARNESS_HOST=127.0.0.1 \
    HARNESS_PORT="$PORT" \
    GAMA_HARNESS_TOKEN="$TOKEN" \
    GAMA_PROFILE=external \
    GAMA_REQUIRE_TOKEN_LOOPBACK=1 \
    GAMA_AUTH_TOKENS_PATH="$SRV/no-tokens.json" \
    GAMA_HOOKS_FILE="$SRV/no-hooks.json" \
    GAMA_APPROVALS_FILE="$SRV/no-approvals.json" \
    GAMA_POLICY_FILE="$SRV/no-policy.json" \
    GAMA_EXTRA_MCP=0 \
    GAMA_MCP_BACKOFF=999 \
    GAMA_MCP_BLOCKING=0 \
    GAMA_HC_HOST=127.0.0.1 \
    GAMA_HC_PORT=9 \
    HARNESS_HC_HOST=127.0.0.1 \
    HARNESS_HC_PORT=9 \
    GAMA_FLEET=http://127.0.0.1:9/fleet \
    GAMA_FLEET_GRID_TIMEOUT=0.1 \
    GAMA_LSP_SERENA_WARM=0 \
    GAMA_LSP_WARMUP_DELAY=3600 \
    NO_PROXY=127.0.0.1,localhost \
    no_proxy=127.0.0.1,localhost \
    ${ENV_EXTRA[@]+"${ENV_EXTRA[@]}"} \
    python3 "$ROOT/gama_harness.py" serve
) >"$SRV/server.log" 2>&1 &
SERVER_PID=$!

if ! python3 - "$PORT" <<'PY'
import json
import sys
import time
import urllib.request

port = sys.argv[1]
base = "http://127.0.0.1:" + port
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

deadline = time.time() + 25
last_err = ""
while time.time() < deadline:
    try:
        req = urllib.request.Request(base + "/health", method="GET")
        with opener.open(req, timeout=2) as resp:
            status = int(getattr(resp, "status", 0))
            payload = json.loads(resp.read().decode("utf-8", "replace"))
        if status == 200 and payload.get("ok") is True:
            print("UI_E2E_HEALTH_OK")
            raise SystemExit(0)
        last_err = "status=%s payload=%r" % (status, payload)
    except SystemExit:
        raise
    except Exception as exc:
        last_err = str(exc)
    time.sleep(0.25)
raise SystemExit("server /health timeout: " + last_err)
PY
then
  echo "UI_E2E_SERVER_FAILED" >&2
  tail -n 80 "$SRV/server.log" >&2 || true
  exit 1
fi

# If the installed Playwright version looks for a browser that is not present but a
# Chromium build exists in the local cache, point both browser tests at it explicitly.
if [ -z "${GAMA_TEST_CHROMIUM_EXECUTABLE:-}" ] && [ -n "${HOME:-}" ]; then
  for _exe in "$HOME"/.cache/ms-playwright/chromium-*/chrome-linux*/chrome \
              "$HOME"/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux*/chrome-headless-shell; do
    if [ -x "$_exe" ]; then
      export GAMA_TEST_CHROMIUM_EXECUTABLE="$_exe"
      break
    fi
  done
fi

set +e
GAMA_E2E_URL="http://127.0.0.1:$PORT/ui" \
GAMA_E2E_TOKEN="$TOKEN" \
GAMA_TEST_CHROMIUM_EXECUTABLE="${GAMA_TEST_CHROMIUM_EXECUTABLE:-}" \
python3 -m pytest -q -rs -p no:cacheprovider \
  gama_dsc/tests/test_ui_e2e_browser.py \
  gama_dsc/tests/test_ui_i18n_browser.py 2>&1 | tee "$TMP/e2e.log"
PYTEST_RC="${PIPESTATUS[0]}"
set -e

if [ "$PYTEST_RC" -ne 0 ] \
  || ! grep -q "2 passed" "$TMP/e2e.log" \
  || grep -q "skipped" "$TMP/e2e.log"; then
  echo "UI_E2E_FAILED (pytest rc=$PYTEST_RC)" >&2
  tail -n 80 "$TMP/e2e.log" >&2 || true
  echo "--- server.log (tail) ---" >&2
  tail -n 80 "$SRV/server.log" >&2 || true
  exit 1
fi

stop_server
echo "UI_E2E_SMOKE_OK"
