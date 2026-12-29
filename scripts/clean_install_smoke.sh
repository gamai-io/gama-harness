#!/usr/bin/env bash
# CLEAN_INSTALL_SMOKE_V1 — build wheel and verify it in a clean venv (no repo on sys.path).
# CLEAN_INSTALL_SERVER_V1 — start the installed server offline on a free ephemeral localhost
# port and prove /health, token auth and a first fs_write/fs_read edit via POST /mcp/call.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(cat "$ROOT/VERSION")"
TMP="$(mktemp -d /tmp/gama_clean_install.XXXXXX)"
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
python3 -m venv "$TMP/venv"
"$TMP/venv/bin/python" -m pip install -q --upgrade pip build >/dev/null
# setuptools ne brise stale module iz build/lib; ocisti build da wheel tacno odrazava py-modules
rm -rf "$ROOT/build"
"$TMP/venv/bin/python" -m build --wheel --outdir "$TMP/dist" >/dev/null
WHL="$(ls "$TMP"/dist/*.whl | head -1)"
"$TMP/venv/bin/python" -m pip install -q "$WHL"
cd "$TMP"
"$TMP/venv/bin/python" - <<'PY'
import importlib
import importlib.util
import gama_harness
import requests  # RUNTIME_DEP_V1: shipped install must include HTTP client
assert requests is not None
for m in ("gama_permissions", "gama_turnplan", "gama_apply_patch",
          "gama_sandbox_policy", "gama_truth", "gama_trace",
          "gama_token_budget", "gama_session", "normalize_toolcall"):
    importlib.import_module(m)
import gama_agent.loop
# moduli koje gama_harness ucitava dinamicki (spec_from_file_location / subprocess)
for m in ("gama_fleet", "gama_fmt", "gama_review", "gama_stats",
          "gama_repomap", "gama_repomap2", "gama_mcp_stdio",
          "gama_free_api", "gama_debug", "gama_skill_crystallize"):
    assert importlib.util.find_spec(m) is not None, "missing dynamic module: " + m
print("CLEAN_INSTALL_IMPORT_OK")
PY
"$TMP/venv/bin/gama-harness" version >/dev/null
"$TMP/venv/bin/gama-harness" run --help >/dev/null
"$TMP/venv/bin/gama-harness" onboard --yes --env-file "$TMP/onboard.env" --profile external --api-key smoke-dummy-key --json >/dev/null
grep -q '^DEEPSEEK_API_KEY=smoke-dummy-key$' "$TMP/onboard.env"
"$TMP/venv/bin/gama-config" --help >/dev/null
"$TMP/venv/bin/gama-plugin" --help >/dev/null
"$TMP/venv/bin/gama-harness" plugin --help >/dev/null
"$TMP/venv/bin/gama-eval" --help >/dev/null
"$TMP/venv/bin/gama-tui" --help >/dev/null
[ "$("$TMP/venv/bin/gama-tui" --version)" = "gama-tui $VERSION" ]
[ "$("$TMP/venv/bin/gama-acp" --version)" = "gama-acp $VERSION" ]

# --- installed server end-to-end (localhost only, temp token/env/home/dirs) ---
SRV="$TMP/server"
mkdir -p "$SRV/home" "$SRV/work" "$SRV/tmp" "$SRV/minbin" "$SRV/plugins" \
         "$SRV/shared/mcp-form-server" "$SRV/shared/memory"
: > "$TMP/smoke_empty.env"
PORT="$("$TMP/venv/bin/python" - <<'PY'
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.bind(("127.0.0.1", 0))
print(s.getsockname()[1])
s.close()
PY
)"
TOKEN="$("$TMP/venv/bin/python" - <<'PY'
import secrets
print("smoke-" + secrets.token_hex(16))
PY
)"
PY3="$TMP/venv/bin/python3"
[ -x "$PY3" ] || PY3="$TMP/venv/bin/python"
ln -sf "$PY3" "$SRV/minbin/python3"

# Minimal stdio MCP stub so the offline-server first tool call does not wait 25s for
# external MCP defs. It lives in the isolated temp shared root, not in the repo.
cat > "$SRV/shared/gama_local_mcp.py" <<'PY'
import json
import sys

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        msg = json.loads(line)
    except Exception:
        continue
    if not isinstance(msg, dict) or "id" not in msg:
        continue
    method = msg.get("method")
    if method == "initialize":
        result = {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                  "serverInfo": {"name": "clean-install-smoke-stub", "version": "0"}}
    elif method == "tools/list":
        result = {"tools": [{"name": "smoke_stub_noop", "description": "clean-install smoke stub",
                             "inputSchema": {"type": "object", "properties": {}}}]}
    else:
        result = {}
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}) + "\n")
    sys.stdout.flush()
PY
printf 'import sys\nsys.exit(0)\n' > "$SRV/shared/mcp-form-server/mcp_server.py"
printf 'import sys\nsys.exit(0)\n' > "$SRV/shared/memory/gama_brain_mcp.py"

(
  cd "$SRV/work"
  exec env -i \
    PATH="$SRV/minbin" \
    HOME="$SRV/home" \
    TMPDIR="$SRV/tmp" \
    XDG_CONFIG_HOME="$SRV/home/.config" \
    GAMA_HARNESS_ENVFILE="$TMP/smoke_empty.env" \
    GAMA_HARNESS_ENV="$TMP/smoke_empty.env" \
    GAMA_SHARED_ROOT="$SRV/shared" \
    GAMA_HARNESS_WORKDIR="$SRV/work" \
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
    HARNESS_HC_HOST=127.0.0.1 \
    HARNESS_HC_PORT=9 \
    GAMA_FLEET=http://127.0.0.1:9/fleet \
    GAMA_FLEET_GRID_TIMEOUT=0.1 \
    GAMA_LSP_SERENA_WARM=0 \
    GAMA_LSP_WARMUP_DELAY=3600 \
    "$TMP/venv/bin/gama-harness" serve
) >"$SRV/server.log" 2>&1 &
SERVER_PID=$!

if ! "$TMP/venv/bin/python" - "$PORT" "$TOKEN" "$SRV/work/first_edit.txt" <<'PY'
import json
import os
import sys
import time
import urllib.error
import urllib.request

port, token, target = sys.argv[1], sys.argv[2], sys.argv[3]
expected = "CLEAN_INSTALL_FIRST_EDIT\n"
base = "http://127.0.0.1:" + port
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(path, body=None, headers=None, timeout=5):
    hdrs = dict(headers or {})
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(base + path, data=data, headers=hdrs)
    try:
        with opener.open(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            payload = json.loads(raw)
        except Exception:
            payload = {"raw": raw}
        return exc.code, payload


def tool(name, arguments, headers, timeout=15):
    return call("/mcp/call", {"name": name, "arguments": arguments, "route": "native"},
                headers=headers, timeout=timeout)


deadline = time.time() + 20
last_err = ""
while time.time() < deadline:
    try:
        status, health = call("/health", timeout=2)
        if status == 200 and health.get("ok") is True and health.get("ver"):
            print("CLEAN_INSTALL_HEALTH_OK")
            break
    except Exception as exc:
        last_err = str(exc)
    time.sleep(0.2)
else:
    raise SystemExit("server /health timeout: " + last_err)

for _asset in ("/manifest.json", "/sw.js", "/icon-192.png", "/favicon.ico"):
    with opener.open(base + _asset, timeout=5) as _r:
        assert _r.status == 200 and len(_r.read()) > 0, ("PWA asset", _asset, _r.status)
print("CLEAN_INSTALL_PWA_OK")

unauth_target = target + ".unauth"
status, payload = tool("fs_write", {"path": unauth_target, "content": "must not exist"}, {}, timeout=5)
assert status == 401, ("expected 401 without token", status, payload)
assert not os.path.exists(unauth_target), "unauthenticated fs_write wrote a file"

auth = {"X-Token": token, "X-Gama-Profile": "general"}
status, payload = tool("fs_write", {"path": target, "content": expected}, auth, timeout=15)
assert status == 200, ("fs_write HTTP", status, payload)
assert payload.get("ok") is True, ("fs_write response", payload)
result = payload.get("result")
assert isinstance(result, dict) and result.get("ok") is True, ("fs_write result", payload)
assert os.path.isfile(target), "fs_write did not create target file"
with open(target, encoding="utf-8") as fh:
    written = fh.read()
assert written == expected, ("written content", written)

status, payload = tool("fs_read", {"path": target}, auth, timeout=15)
assert status == 200, ("fs_read HTTP", status, payload)
assert payload.get("ok") is True, ("fs_read response", payload)
result = payload.get("result")
assert isinstance(result, dict) and result.get("ok") is True, ("fs_read result", payload)
text = str(result.get("text") or "")
assert "CLEAN_INSTALL_FIRST_EDIT" in text, ("fs_read text", text)
with open(target, encoding="utf-8") as fh:
    assert fh.read() == expected, "target content changed after fs_read"
print("CLEAN_INSTALL_FIRST_EDIT_OK")
PY
then
  echo "CLEAN_INSTALL_SERVER_FAILED" >&2
  tail -n 60 "$SRV/server.log" >&2 || true
  for _log in "$TMP"/venv/lib/python*/site-packages/harness.log; do
    if [ -f "$_log" ]; then
      echo "--- $_log ---" >&2
      tail -n 60 "$_log" >&2 || true
    fi
  done
  exit 1
fi

stop_server
echo "CLEAN_INSTALL_SMOKE_OK"
