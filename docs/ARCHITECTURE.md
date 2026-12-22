# Architecture

- **Single process:** `gama_harness.py` runs a `ThreadingHTTPServer` with HTTP routes, token auth, request limits, sessions, and the agent loop.
- **Agent loop:** model proposes tool calls; the harness validates args, runs tools, records trajectories, applies verification/approval gates, and returns a JSON envelope (`ok`, `say`, `steps`, `trajectory`).
- **Modules:** `gama_*.py` provide auth, policy, budgets, models/providers, memory, hooks, MCP, sessions, snapshots, LSP helpers, and protocol bridges; packages `gama_agent/`, `gama_tools/`, and `gama_dsc/` hold loop/tool/decision helpers.
- **UI:** `ui/` is a static PWA served at `/ui`; API calls use JSON/SSE with token auth.
- **Storage:** runtime files live under the working directory or paths configured by environment variables; `_sessions.json`, logs, checkpoints, and context files should not be committed.
- **Optional services:** all external providers/MCP servers/databases are off unless configured. No private hosts or credentials are bundled.

Key environment groups: server (`HARNESS_PORT`, `GAMA_HOST`), auth (`GAMA_HARNESS_TOKEN`, `GAMA_AUTH_TOKENS`), profile/safety (`GAMA_PROFILE=external`, `GAMA_REQUIRE_TOKEN_LOOPBACK=1`), models (`HARNESS_LLM_BASE`, `HARNESS_LLM_KEY`, `HARNESS_MODEL`).
