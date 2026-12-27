# GAMACODE headless JSONL schema v1 (`gama-headless-jsonl-v1`)

Stable CI/agent interop contract emitted by `gama-headless-events` and accepted by `gama-codex-exec convert`.

Every line is one JSON object:

```json
{"schema":"gama-headless-jsonl-v1","seq":1,"ts":176...,"type":"text_delta","text":"hello"}
```

| Type | Required fields | Notes |
|---|---|---|
| `session_start` | `session_id` | first event |
| `text_delta` | `text` | streamed chunk |
| `text_final` | `text` | final assistant text |
| `tool_use` | `tool`, `args` (object) | tool call start |
| `tool_result` | `tool`, `ok` (bool) | tool call result |
| `usage` | `usage` (object) | token/cost usage |
| `error` | `message` | sanitized error |
| `done` | `status` (`ok/verified/failed/unverified/cancelled`) | terminal event |
| `permission` | `tool`, `effect` | policy decision |
| `subagent_start` / `subagent_done` | `subagent_id` (+ `ok`) | subagents |
| `cache_prefix_changed` | `fingerprint` | prompt-cache cold event |
| `condenser` | `strategy` | compaction strategy used |
| `media_recovery` | `removed` | inline media trimmed |
| `persistent_reminder` / `persistent_continue` | `n` | persistent mode |

Commands:
- `gama-headless-events selftest`
- `gama-headless-events validate FILE|-` → `{ok, count, types, errors}`
- `gama-headless-events convert FILE|-` → convert legacy GAMACODE event list to schema v1 JSONL.
