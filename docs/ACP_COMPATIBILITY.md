# GAMACODE ACP + Codex exec compatibility matrix

Checked 2026-12-27 against `gama_acp.py` (protocolVersion 1) and `gama_codex_exec.py` (`codex-exec-jsonl-v1`).

## ACP server (`gama-acp` / `python3 gama_acp.py`)

| Area | Supported | Notes |
|---|---|---|
| Transport | JSON-RPC 2.0, newline-delimited stdio | logs on stderr only |
| `initialize` | `protocolVersion=1`, `agentInfo`, `agentCapabilities`, `authMethods=[]` | `loadSession=true`, `promptCapabilities.image=true`, `sessionCapabilities.list=true` |
| Methods | `initialize`, `session/new`, `session/list`, `session/load`, `session/prompt`, `session/cancel` | `session/cancel` is a notification |
| Permissions | `session/request_permission` fail-closed for risky actions | timeout `GAMA_ACP_PERM_TIMEOUT` (default 30 s) |
| Images | base64 image parts via temp file + vision/ocr | max `GAMA_ACP_MAX_IMG` (12 MiB) |
| Audio / embedded resources | not advertised (`audio=false`, `embeddedContext=false`, `resource=false`) | use text/image |
| Error codes | `-32700` parse, `-32600` invalid request, `-32601` method not found, `-32602` invalid params, `-32000` busy, `-32003` quota/budget/rate-limit exhausted | `-32003` added in 2.4.0 |
| Streaming | `session/update` `agent_message_chunk`, tool_use/tool_result notifications | SSE `/chat_stream` with `/chat` fallback |
| History | `session/load` replays GET `/session?sid=` updates | `replayed`/`msgs` metadata |
| Unknown methods | `-32601` with method in data | fail-closed |

Self-test: `python3 gama_acp.py --selftest` → `{"ok": true, "protocolVersion": 1, ...}`.

## Codex exec JSONL adapter (`gama-codex-exec` / `python3 gama_codex_exec.py`)

| Codex event | GAMACODE event | Notes |
|---|---|---|
| `thread.started` | thread id metadata | `thread_id` |
| `item.started` (`command_execution`) | `tool_use` (`shell`) | id/command preserved |
| `item.completed` (`command_execution`) | `tool_result` | `ok = exit_code in (0, None)`, output clipped at 20k |
| `item.completed` (`agent_message`) | `gama_text` | final text = last agent_message |
| `turn.completed` (`usage`) | `usage` | input/output/cache tokens passed through |
| `error` / `turn.failed` | `error` | sanitized text ≤500 chars |
| `file_change`, `mcp_tool_call`, `web_search` | summary tool_calls entry | parsed in `parse_jsonl` |

CLI: `gama-codex-exec selftest`, `gama-codex-exec parse FILE|-`, `gama-codex-exec convert FILE|-`.
This lets GAMACODE consume Codex `exec --json` output and emit Codex-compatible JSONL for
ACP/OpenHands/Orca/Open Interpreter-style runners (see research report
`OPEN_SOURCE_CODING_AGENTS_2026.md`).
