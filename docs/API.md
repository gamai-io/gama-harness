# HTTP API

Base URL: `http://127.0.0.1:7125` (or your configured host/port).

Authentication: send `X-Token: <token>` (or `Authorization: Bearer <token>`) unless you explicitly allow loopback development access. `GAMA_REQUIRE_TOKEN_LOOPBACK=1` is recommended.

Common endpoints:

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Service status. Unauthenticated: `ok`, `ver`, `build`, `stale`, `file_ver/file_build`, `changed`, `ts`. With a token: also `version`, `profile`, `rootless`, `model`/`model_actual`/`model_alias`, `model_calls`, `tools`, `mcp_servers`, `mcp_alive`, `mcp_probe_timed_out`, `plugins`, `budget`, `busy`, `degraded`. `?full=1` (token required) bypasses the short cache. External profile returns a reduced field set |
| POST | `/chat` | Non-streaming agent request: `{"text": "...", "sid": "..."}` (input expands `@git` status/diff-stat and `@folder:<path>` listings from allowed roots) |
| POST | `/chat_stream` | Streaming response/events |
| POST | `/stream/ticket` + GET `/stream` | SSE subscription for a running turn |
| GET | `/session?sid=...` | Session messages |
| GET | `/sessions` | Session list |
| GET | `/usage?sid=` | Cost/token usage: totals, `by_model`, `by_sid`, `by_day`, `today_cost_usd/today_tokens/today_calls`, session budget |
| GET/POST | `/schedule` | Scheduled jobs: GET list (`jobs/count/running`); POST `{"action":"add|edit|pause|resume|remove|run_now|list", "name", "text|tool", "every_s|cron|at"}` (admin/owner; ACTION_GATE blocks destructive text) |
| GET | `/agents/status`, `/agents/view` | Live agent roster / Agent View |
| GET | `/mcp/tools`, `/mcp/servers`, `/mcp` | Tool/MCP discovery; `/mcp/servers` includes persistent `disabled` list + per-server `disabled` flag |
| POST | `/mcp/servers/enable`, `/mcp/servers/disable`, `/mcp/servers/restart` | Per-server MCP toggles (`{"server"}`; admin/owner/desktop-write) |
| GET | `/memory/list`, `/memory/get?topic=`, `/memory/search?q=` | Memory topic files `~/.agents/memory/gama/*.md` (list/read/search) |
| POST | `/memory/save`, `/memory/delete` | Save/delete memory topic (admin/owner/desktop-write; delete requires `confirm:true`, moves to trash) |
| POST | `/mcp/add`, `/mcp/remove` | Add/remove MCP server in registry (both require `confirm:true`; admin/owner/desktop-write; success reloads MCP manager) |
| GET | `/mcp/resources`, `/mcp/resource?uri=&server=`, `/mcp/prompts`, `/mcp/prompt`, `/mcp/skills`, `/mcp/skill` | MCP resources/prompts/skills browser (optional `timeout`; admin/owner only; the public external profile returns empty lists) |
| GET | `/mcp/stats` | MCP bridge cache hit/miss and per-backend/tool statistics |
| GET | `/permissions?sid=` | Current permission mode, available modes, session/project allow patterns, policy rules (admin/loopback) |
| POST | `/permissions/mode` | Set the session permission mode: `{"sid","mode":"plan\|ask\|acceptEdits\|yolo\|default"}`; without `mode` returns the current mode and `modes`. Invalid modes return 400 |
| POST | `/permissions/add`, `/permissions/remove`, `/permissions/list` | Allow patterns: `{"sid","pattern","scope":"session\|project"}` |
| GET | `/device/auth?did=` | Loopback-only (by default) device token mint; token TTL `GAMA_DEVICE_TOKEN_TTL_S` (default 12 h, 300–86400 s). Private-network use needs `GAMA_DEVICE_AUTH_ALLOW_PRIVATE=1` (never in external builds); proxy headers are honored only from `GAMA_DEVICE_AUTH_TRUSTED_PROXIES` |
| POST | `/plugins` | Plugin admin: `{action:"list"|"reload"|"enable"|"disable"|"info", name}` (token auth; full profile only) |
| POST | `/permissions/rules` | Permission rule store: `{action:"list"}` / `{action:"add", perm_action, resource, effect, scope}` / `{action:"remove", perm_action, resource, scope}` (admin token) |
| GET | `/todos?sid=...` | Read session plan/todo items |
| POST | `/todos` | Replace plan/todo list: `{"sid","items":[{"text","done"}]}` (max 200) |
| POST | `/mcp/call` | Call a tool: `{"name": "...", "args": {...}}` |
| POST | `/stop` | Stop a running turn |
| POST | `/approve` | Resolve an approval request |
| POST | `/session/fork`, `/rewind` | Session fork / rewind |
| GET | `/session/tree` | Session branch/fork tree (`nodes`, `edges`, `roots`) |
| GET | `/session/shares?sid=` | List active share links for a session (`shares:[{token,url,created,expires,ttl_s,active}]`) |
| POST | `/session/share/revoke` | Revoke a share link: `{sid, token}` |
| POST | `/session/import` | Import transcript (`transcript` + `format` auto/claude/codex/generic, optional `sid`/`append`) or `messages` list |
| POST | `/session/worktree` | Session git worktree: `{sid, action:"status"\|"create"\|"remove", repo?, name?}`; `status` includes read-only `git` summary (branch/head/changes/counts/clean/truncated/target) |
| GET | `/session/export?sid=&format=json\|md\|html` | Session export: JSON, Markdown, or standalone safe HTML (escaped, CSP, no scripts) |
| POST | `/message/edit` | Edit-and-resend step 1: `{"sid","index","text"}` replaces a user message, truncates later messages, prunes stale rewind snapshots; the UI then resends via normal chat |
| POST | `/change/hunks` | Per-hunk diff preview: `{"patch"}` → parsed hunks (index/file/header/summary/adds/dels; indices are 0-based) |
| POST | `/change/apply` | Apply selected hunks (admin/owner/desktop): `{"patch","select":[0,1],"dry_run":false,"backup":true}` (0-based; empty `select` is rejected) |
| GET | `/skills/list`, `/skills/get?name=` | List/read skills from project/user/env `skills/<name>/SKILL.md` roots |
| POST | `/skills/create`, `/skills/delete` | Create/delete skill folders (admin/owner token; `scope`: `user` or `project`) |
| GET | `/ui` | Web UI/PWA |

Use `GET /mcp/tools` on your running instance for the exact tool schema available in your configuration.

## Python SDK (`gama_harness_sdk.py`)

`GamaClient` is a small stdlib client with the same auth/URL defaults (`GAMA_HARNESS_URL`, `GAMA_HARNESS_TOKEN` / `GAMA_OWNER_TOKEN`):

```python
from gama_harness_sdk import GamaClient

cl = GamaClient("https://harness.example", token="…", timeout=180)
print(cl.health())
print(cl.chat("Explain this repo", sid="sdk-1"))
```

### TLS and redirects

- **TLS verification is on by default** (`verify_tls=True`, `ssl.create_default_context()`; certificate and hostname checks are enforced). Only pass `verify_tls=False` / CLI `--insecure` for a trusted self-signed lab endpoint — it disables certificate and hostname verification.
- **Redirects are same-origin only** (same scheme, host and port). Cross-origin redirects are blocked before the request (and its `X-Token` / body) is sent to another host. Same-origin 307/308 keep method and body; 301/302/303 keep stdlib behavior. Use `follow_redirects=False` to reject all redirects. A blocked redirect returns `{"ok": false, "status": 3xx, "err": "…redirect blocked"}` from `request()` and raises `GamaError` from streaming methods.
- Token auth is sent as `X-Token`; for non-loopback endpoints use HTTPS so the token is not sent in cleartext.

### Streaming (SSE)

```python
cl = GamaClient("http://127.0.0.1:7125", token="…", stream_timeout=60)

for event, data in cl.chat_stream("Research this topic", sid="sdk-1"):
    if event == "delta" and isinstance(data, dict):
        print(data.get("text", ""), end="", flush=True)

# Convenience: final result (done/result_meta say, or joined deltas)
answer = cl.chat_stream_text("Research this topic", sid="sdk-2")
```

`iter_sse(path, body=None)` yields `(event, data)` from any SSE endpoint (`/chat_stream`, OpenAI-style `data:` streams ending in `[DONE]`). It reads line by line (no full-body buffering), handles `event:`, multi-line `data:`, comments (`:`) and CRLF; JSON payloads are decoded automatically (raw string fallback). Non-`text/event-stream` responses, HTTP errors and stream interruption/timeouts raise `GamaError`. Pass `on_event=callable(event, data)` to `chat_stream`/`chat_stream_text` for side-by-side handling.

Common `/chat_stream` events: `meta`, `message` (init/tool/diff envelopes), `status`, `reason`, `delta`, `tool_use`, `tool`, `tool_result`, `edit_pending`, `diff`, `result_meta`, `replace`, `error`, `done`. The final `done` frame contains `say`, `ok`, `verified`, `gate`/`truth` metadata and `usage`.

CLI equivalents:

```bash
python3 gama_harness_sdk.py --url http://127.0.0.1:7125 --token "$TOKEN" --sid sdk-1 --stream chat "Explain this repo"
python3 gama_harness_sdk.py --url https://self-signed.local --insecure health   # lab only
```

`stream_timeout` is the per-read socket timeout (idle timeout between lines), not the total stream duration: long-running turns rely on server keepalive/status frames, so keep it above the server's status cadence. `chat_stream_text()` raises `GamaError("stream ended before done")` if the connection closes before a `done`/`result_meta`/`[DONE]` frame, so a truncated stream is never returned as a complete answer.
