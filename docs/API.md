# HTTP API

Base URL: `http://127.0.0.1:7125` (or your configured host/port).

Authentication: send `X-Token: <token>` (or `Authorization: Bearer <token>`) unless you explicitly allow loopback development access. `GAMA_REQUIRE_TOKEN_LOOPBACK=1` is recommended.

Common endpoints:

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Service status, version, build, counts |
| POST | `/chat` | Non-streaming agent request: `{"text": "...", "sid": "..."}` |
| POST | `/chat_stream` | Streaming response/events |
| POST | `/stream/ticket` + GET `/stream` | SSE subscription for a running turn |
| GET | `/session?sid=...` | Session messages |
| GET | `/sessions` | Session list |
| GET | `/agents/status`, `/agents/view` | Live agent roster / Agent View |
| GET | `/mcp/tools`, `/mcp/servers`, `/mcp/stats` | Tool/MCP discovery |
| POST | `/mcp/call` | Call a tool: `{"name": "...", "args": {...}}` |
| POST | `/stop` | Stop a running turn |
| POST | `/approve` | Resolve an approval request |
| POST | `/session/fork`, `/rewind` | Session fork / rewind |
| GET | `/ui` | Web UI/PWA |

Use `GET /mcp/tools` on your running instance for the exact tool schema available in your configuration.
