# Tools

Tool schemas are available at runtime from `GET /mcp/tools` (and `GET /health` for counts). Tools are grouped by capability:

- Filesystem and code: read/write/edit/search, patches, diffs, tests, static checks.
- Shell and process: run commands, inspect output, stop jobs.
- Web and research: HTTP fetch, search (when configured), document/media readers.
- Agent orchestration: plans/todos, subagents, background jobs, schedules, worktrees, checkpoints, session fork/rewind.
- Integrations: MCP servers registered by the operator, LSP helpers, optional ACP bridge.
- Optional/operator-configured: database, mail, remote management, messaging, and integration tools are disabled or unconfigured unless the operator supplies credentials and endpoints.

No tools ship with built-in credentials. Review `GAMA_PROFILE=external` and approval settings before exposing a deployment.
