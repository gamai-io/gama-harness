# Tools

The public desktop build contains a **66-tool catalog**. Schemas are available at runtime from `GET /mcp/tools` (and counts in `GET /health`). Tools are grouped by capability:

## Tool modes (v2.18.0)

The topbar **Tools** selector (request parameter `tool_mode` / header `X-Gama-Tool-Mode`; catalog at `GET /tool-modes`) chooses how many schemas are sent to the model per turn:

| Mode | Public | Tools per turn | Best for |
|---|---|---:|---|
| `lean` | ✅ default | 10 core: `fs_read`, `fs_write`, `fs_edit`, `fs_glob`, `fs_grep`, `shell`, `test_run`, `todo_write`, `plan`, `memory_search` + keyword extras (web/sql/git/subagent/browser/docs/memory/fs_list) up to 14 | small/local models (e.g. Mujo 9B), fastest and cheapest; answers simple questions without tools |
| `general` | ✅ | 30 general-purpose tools (files, shell, web, docs, vision, memory, subagents) | mixed research/documents/daily work |
| `code` | ✅ | 30 coding tools (fs, shell, tests, git, LSP, repomap, code index, subagents, plan) | repositories, edits, tests |
| `max` / `full` | hidden (owner/admin token, non-external private installation) | all available tools (263 built-in base tools in our full profile; 363 names including aliases in our owner environment, varies with MCP/plugins) | advanced operator work |
| `business` | hidden (owner/admin token, private installation) | SQL schema/write, mail, `ponuda`, documents, memory (with your credentials/setup) | business/CRM workflows |
| `cua` | hidden (owner/admin token, private installation) | HC/screenshot/click/OCR/browser computer-use (with HC/CUA service and machines) | desktop automation |

The public external build ships only the three public modes; hidden modes are rejected there even with a token. The three public modes expose a union of ~39 schemas; all 66 tools stay in the catalog and are callable directly via `/mcp/call`/API or through a private/personalized installation. Some tools require optional Python packages or external services/credentials.

| Group | Tools |
|---|---|
| Files & workspace (13) | `fs_read`, `fs_write`, `fs_edit`, `multi_file_edit`, `fs_move`, `fs_copy`, `fs_delete`, `fs_grep`, `fs_glob`, `find`, `file_copy`, `apply_patch`, `worktree` |
| Code, git, tests, LSP & search (21) | `shell`, `git`, `git_push`, `git_pr`, `test_run`, `dev_run`, `diagnostics_run`, `debug_run`, `ci_status`, `ci_run`, `repomap`, `code_index`, `code_search_hybrid`, `lsp_symbols`, `lsp_definition`, `lsp_references`, `lsp_overview`, `lsp_rename`, `lsp_hover`, `lsp_servers`, `lsp_diagnostics` |
| Web, vision, docs & media (11) | `web_search`, `web_fetch`, `vision`, `ocr_text`, `image`, `transcribe`, `make_doc`, `make_pdf`, `office_edit`, `docx_template`, `chart` |
| Planning, skills & context (6) | `plan`, `todo_write`, `checkpoint`, `context_compact`, `skill`, `skill_load` |
| Local memory (4) | `memory_search`, `memory_write`, `memory_read`, `memory_forget` |
| Subagents & extensions (11) | `agent_types`, `subagent`, `subagent_batch`, `subagent_bg`, `subagent_status`, `subagent_cancel`, `mcp_add`, `mcp_remove`, `mcp_admin`, `skills_import`, `plugin_admin` |

Notes:
- All 66 tools are included in the **Free** edition catalog/API. No tool is paywalled in the public build; the per-turn toolbox is selected by the public `lean`/`general`/`code` mode. Paid services cover installation, integrations, private/operator modes, personalization and support.
- Optional/operator-configured integrations (database, mail, remote management, messaging) are disabled or unconfigured unless you supply credentials and endpoints; they are not part of the public 66-tool catalog.
- No tools ship with built-in credentials. Review `GAMA_PROFILE=external` and approval settings before exposing a deployment.

## Code Mode internal API and background jobs (OpenCode 2.7 parity)

- `code_mode` scripts can call `gama_api(method, path, body=None)` or `api_fetch("opencode://jobs")` for a curated internal API (`/jobs`, `/sessions`, `/mcp/servers`, `/mcp/resources`, cancel/restart/disconnect actions). Access is gated by `gama_api` / `opencode_api` rules in `policy.json` (method + endpoint patterns; Plan mode denies by default).
- Subagents wait for background jobs/processes they started before returning a result. Use `persistent: true` on `test_run` or `subagent_bg` for long-running services (e.g. dev servers) that should not block the subagent.
- Compaction checkpoints include active subagents, background jobs and running processes so work in progress survives context compaction.
