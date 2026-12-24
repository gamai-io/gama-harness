# Tools

The public desktop build exposes **66 tools**. Schemas are available at runtime from `GET /mcp/tools` (and counts in `GET /health`). Tools are grouped by capability:

| Group | Tools |
|---|---|
| Files & workspace (13) | `fs_read`, `fs_write`, `fs_edit`, `multi_file_edit`, `fs_move`, `fs_copy`, `fs_delete`, `fs_grep`, `fs_glob`, `find`, `file_copy`, `apply_patch`, `worktree` |
| Code, git, tests, LSP & search (21) | `shell`, `git`, `git_push`, `git_pr`, `test_run`, `dev_run`, `diagnostics_run`, `debug_run`, `ci_status`, `ci_run`, `repomap`, `code_index`, `code_search_hybrid`, `lsp_symbols`, `lsp_definition`, `lsp_references`, `lsp_overview`, `lsp_rename`, `lsp_hover`, `lsp_servers`, `lsp_diagnostics` |
| Web, vision, docs & media (11) | `web_search`, `web_fetch`, `vision`, `ocr_text`, `image`, `transcribe`, `make_doc`, `make_pdf`, `office_edit`, `docx_template`, `chart` |
| Planning, skills & context (6) | `plan`, `todo_write`, `checkpoint`, `context_compact`, `skill`, `skill_load` |
| Local memory (4) | `memory_search`, `memory_write`, `memory_read`, `memory_forget` |
| Subagents & extensions (11) | `agent_types`, `subagent`, `subagent_batch`, `subagent_bg`, `subagent_status`, `subagent_cancel`, `mcp_add`, `mcp_remove`, `mcp_admin`, `skills_import`, `plugin_admin` |

Notes:
- All 66 tools are included in the **Free** edition.
- Optional/operator-configured integrations (database, mail, remote management, messaging) are disabled or unconfigured unless you supply credentials and endpoints; they are not part of the public 66-tool catalog.
- No tools ship with built-in credentials. Review `GAMA_PROFILE=external` and approval settings before exposing a deployment.
