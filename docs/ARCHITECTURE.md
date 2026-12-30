# Architecture

- **Single process:** `gama_harness.py` runs a `ThreadingHTTPServer` with HTTP routes, token auth, request limits, sessions, and the agent loop.
- **Agent loop:** model proposes tool calls; the harness validates args, runs tools, records trajectories, applies verification/approval gates, and returns a JSON envelope (`ok`, `say`, `steps`, `trajectory`).
- **Modules:** about 262 top-level `gama_*.py` modules provide auth, policy, permissions (`gama_permission_modes.py`, `gama_permissions.py`), budgets, models/providers, memory, hooks, MCP, sessions, snapshots, LSP helpers, and protocol bridges (ACP, MCP); packages `gama_agent/` (loop, context, permissions, verification), `gama_tools/` (registry, doc/math tools), and `gama_dsc/` (decision helpers, `gama-dsc-mcp`) hold loop/tool/decision code.
- **Size and split status (2026-12-30):** `gama_harness.py` is still a monolith of ~96.5k lines. Extraction into `gama_*.py` modules and the `gama_agent/` package is partial and ongoing; HTTP routing, the monolithic loop, and much of the tool dispatch remain in the main file. Treat internal module boundaries as unstable.
- **Tools:** a 66-tool public catalog; per-turn exposure is selected by tool mode (`lean` default, `general`, `code`). Specialized tools stay callable via `/mcp/call`.
- **Permissions:** default `acceptEdits` for public/desktop builds (edits allowed; shell/send/network ask); `plan`, `ask`, and explicit-opt-in `yolo` are also available, plus `permissions.json` rules. OS sandboxing only where `bwrap`/`srt` is available. Single-tenant by design.
- **UI:** `ui/` is a static PWA served at `/ui`; API calls use JSON/SSE with token auth.
- **Clients:** `packaging/vscode-extension/` is an unpublished, read-only VS Code extension (v0.3 feature set) that talks to the local server; `gama-acp` provides a JSON-RPC stdio bridge.
- **Extracted helpers (2026-12-30):** `gama_http_security.py` (security headers/device-auth policy), `gama_html_utils.py` (readability), `gama_text_utils.py` (folda/otp_mask), `gama_native_chart.py` (chart tool), `gama_code_map.py` (code index/repo map), `gama_email_search.py` (read-only IMAP), `gama_share_view.py` (share viewer assets), `gama_provider_probe.py` (provider connection probe), `gama_metrics_text.py` (Prometheus renderer), `gama_test_anchor.py` (test-anchor selection), `gama_nt3_store.py` (tolerant JSON persistence), `gama_nt5_files.py` (file sha/out path helpers), `gama_nt3_board.py` (task board tool).
- **Benchmark harness:** `benchmarks/gamacode_bench.py` + `benchmarks/tasks.json` run 12 local Python repair tasks against `/chat` and write a JSON report. It is a smoke test, not a leaderboard.
- **Tests:** 1106 passed, 1 skipped at the time of writing.
- **Storage:** runtime files live under the working directory or paths configured by environment variables; `_sessions.json`, logs, checkpoints, and context files should not be committed.
- **Optional services:** all external providers/MCP servers/databases are off unless configured. No private hosts or credentials are bundled.

Key environment groups: server (`HARNESS_PORT`, `GAMA_HOST`), auth (`GAMA_HARNESS_TOKEN`, `GAMA_AUTH_TOKENS`), profile/safety (`GAMA_PROFILE=external`, `GAMA_REQUIRE_TOKEN_LOOPBACK=1`, `GAMA_DEFAULT_PERMISSION_MODE`), models (`HARNESS_LLM_BASE`, `HARNESS_LLM_KEY`, `HARNESS_MODEL`).
