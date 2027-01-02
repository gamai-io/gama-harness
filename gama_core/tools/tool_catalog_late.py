"""Late tool catalog/handler/native-first wiring extracted from gama_harness.py (2027-01-01)."""
from gama_core.tools.tool_catalog import _obj, _s


def apply_tool_defaults(harness):
    """Apply late tool timeout/TTL defaults and alias mappings to the live harness."""
    h = harness
    _TOOL_TMO = h._TOOL_TMO
    _TOOL_TTL = h._TOOL_TTL
    _ALIAS_TOOLS = h._ALIAS_TOOLS
    _TOOL_TMO.update({"process": 130, "todo_write": 70, "summarize_paths": 110, "chart": 70, "office_edit": 70, "session_recall": 65})  # NATIVE_TOOLS_2_V1
    _TOOL_TMO.update({"ask_user": 320, "code_mode": 130, "schedule": 70, "board": 65, "pdf_ops": 125})  # NATIVE_TOOLS_3_V1
    _TOOL_TMO.update({"memory_search": 15, "memory_read": 15, "memory_write": 25})
    _TOOL_TMO.update({"structured_output": 60, "session_send": 70, "mcp_admin": 120, "hc_computer_bg": 120, "br_vault": 60})  # NATIVE_TOOLS_4_V1
    _TOOL_TMO.update({"pptx_create": 120, "docx_template": 120, "email_search": 120, "hc_mobile": 120, "sql_write": 60})  # NATIVE_TOOLS_5_V1
    _TOOL_TMO.update({"pdf_forms": 150, "calendar": 65, "contacts": 65, "rss_news": 80, "sql_schema": 65, "image_gen": 240})  # NATIVE_TOOLS_6_V1
    _TOOL_TMO.update({"dev_run": 900, "plan": 70, "context_compact": 70, "diagnostics_run": 300, "skill_load": 30})  # NATIVE_TOOLS_7_V1 + SKILL_LOAD_V1
    _TOOL_TMO.update({"lsp_symbols": 20, "lsp_definition": 20, "lsp_references": 20, "lsp_overview": 20, "lsp_rename": 20})  # LSP_TOOLS_V1
    _TOOL_TMO.update({"lsp_hover": 20, "lsp_servers": 15})  # CORE_C_V1
    _TOOL_TMO.update({"autofix": 600})  # AUTOFIX_LOOP_V1
    _TOOL_TMO.update({"sandbox_shell": 600, "slash": 12, "lsp_diagnostics": 40, "git_push": 120, "git_pr": 120, "mcp_add": 30, "mcp_remove": 30, "debug_run": 120, "deps_scan": 180, "testgen": 300, "docs_gen": 120, "gama_learn": 30, "mandate": 40, "codeloop": 180, "hunk_approve": 30, "recipe_run": 600, "pr_review": 300, "code_index": 120, "snapshot": 300, "sandbox_run": 300, "llm_fix": 300, "fix_until_green": 1200, "review_diff": 60, "ci_run": 900, "market": 120, "metrics": 30, "cli_agent": 300, "ast_rename": 120, "repo_context": 60, "code_search_hybrid": 30, "interop": 60, "episode": 60, "lsp_live": 60, "mcp_scope": 30, "hook_events": 60, "models": 45, "skills_import": 300})  # CORE_B_V1
    _TOOL_TMO.update({"cache_stats": 20, "cache_clear": 90})  # CORE_E_V1
    _TOOL_TMO.update({"mcp_oauth": 60})  # CORE_E_V1
    _TOOL_TMO.update({"farm": 600})  # FARM_TOOL_V1
    _TOOL_TTL.update({"rss_news": 300, "sql_schema": 120, "repomap": 120, "code_map": 120})
    _ALIAS_TOOLS.update({
        "super_sh": "shell", "gama-super_sh": "shell", "gama-super_shell": "shell",
        "gama-super_sister": "sister", "gama_super_sister": "sister",
        "gama-super_smart": "gama_ask", "gama-super_fast": "gama_ask",
        "gama-super_dag": "dag", "gama-super_find": "find", "gama-super_hc": "hc",
        "gama-super_rag": "rag", "gama-super_sandbox": "sandbox", "gama-super_gama": "gama",
        "gama-super_who": "fleet", "gama-super_agent": "subagent",
        "gama-super_memory_read": "memory_read", "gama-super_memory_search": "memory_search",
        "gama-super_memory_write": "memory_write", "gama-super_brain_ask": "brain_ask",
        "memory_memory_read": "memory_read", "memory_memory_search": "memory_search",
        "memory_memory_write": "memory_write", "memory_brain_ask": "brain_ask",
        "todowrite": "todo", "task": "subagent", "webfetch": "web_fetch",
        "gama-local_list": "file_list", "gama_local_list": "file_list",
        "list": "file_list", "ls": "file_list", "list_dir": "file_list",
    })
    _ALIAS_TOOLS.update({
        "read": "fs_read", "read_file": "fs_read", "cat": "fs_read", "readfile": "fs_read",
        "write": "fs_write", "write_file": "fs_write", "save_file": "fs_write", "writefile": "fs_write",
        "edit": "fs_edit", "edit_file": "fs_edit", "editfile": "fs_edit",
        "list": "fs_glob", "list_dir": "fs_glob", "list_files": "fs_glob", "ls": "fs_glob",
        "glob": "fs_glob", "grep": "fs_grep",
        "execute": "run", "execute_command": "run", "run_command": "run", "cmd": "run", "command": "run",
        "shell": "run", "bash": "run", "sh": "run", "terminal": "run",
        "sql_query": "sql", "query": "sql", "db_query": "sql",
        "create_word": "make_doc", "make_word": "make_doc", "word": "make_doc", "create_excel": "make_xlsx", "make_excel": "make_xlsx", "excel": "make_xlsx",
        "search_web": "web_search", "web": "web_search", "fetch_url": "web_fetch", "fetch": "web_fetch",
        "send_message": "wa_send", "send_wa": "wa_send", "send_file": "send_file",
    })


def apply_handler_and_native_first(harness):
    """Register late handler names, native-first entries and the opencode_cli schema."""
    h = harness
    TOOLS = h.TOOLS
    _NATIVE_FIRST = h._NATIVE_FIRST
    _HANDLER_NAMES = set("""sql hc fleet fleet_status find memory_search memory_write memory_read graph_query repomap gama_repomap
machine_info list_apps list_tools help action_tier capability cascade_pick free_api rerank web_fetch rag skill_find
nadzor inbox_digest wa_status sandbox make_doc make_pdf qr screenshot windows browser cdp web_ax formfill self_heal consolidate aeo
verify mail ponuda doc run shell ssh hands dag swarm director pool motor vertex sister expert image video tts transcribe
vision ocr ocr_text see listen say notify inbox inbox_send send_file file_get file_put file_copy file_list
open_app_smart close_window activate_window press_key type_text key_combo click_text find_text double_click paste_text
read_text scroll wait_app uiact list_apps find_app inventory checkpoint rollback skill skill_add deep_search web_search
gama gama_script harness kalkul multi_ask brain_ask fanout_all fanout_smart fanout swarm_fast exchange kb""".split())
    _HANDLER_NAMES.update(("multi_file_edit", "fs_read", "fs_write", "fs_edit", "fs_grep", "fs_glob", "fs_move", "fs_copy", "fs_delete", "todo", "Read", "Write", "Edit", "MultiEdit", "Grep", "Glob", "Bash", "Shell", "WebFetch", "WebSearch", "TodoWrite", "Task", "view", "replace", "read_file", "write_file", "run_shell_command"))  # FS_TOOLS_V1 + SISTER_TOOL_ALIAS_V1
    _HANDLER_NAMES.add("git")  # GIT_TOOL_V1
    _HANDLER_NAMES.add("pypi_stats")  # PYPI_STATS_TOOL_V1
    _HANDLER_NAMES.update(("test_run", "worktree", "pdf_read", "xlsx_read", "image_op", "apply_patch"))  # NATIVE_TOOLS_1_V1
    _HANDLER_NAMES.add("autofix")  # AUTOFIX_LOOP_V1
    _HANDLER_NAMES.update(("process", "todo_write", "summarize_paths", "chart", "office_edit", "session_recall"))  # NATIVE_TOOLS_2_V1
    _HANDLER_NAMES.update(("ask_user", "code_mode", "schedule", "board", "pdf_ops"))  # NATIVE_TOOLS_3_V1
    _HANDLER_NAMES.update(("structured_output", "session_send", "mcp_admin", "hc_computer_bg", "br_vault"))  # NATIVE_TOOLS_4_V1
    _HANDLER_NAMES.update(("pptx_create", "docx_template", "email_search", "hc_mobile", "sql_write"))  # NATIVE_TOOLS_5_V1
    _HANDLER_NAMES.update(("pdf_forms", "calendar", "contacts", "rss_news", "sql_schema", "image_gen"))  # NATIVE_TOOLS_6_V1
    _HANDLER_NAMES.update(("dev_run", "plan", "context_compact", "diagnostics_run"))  # NATIVE_TOOLS_7_V1
    _HANDLER_NAMES.add("farm")  # FARM_TOOL_V1
    _HANDLER_NAMES.add("skill_load")  # SKILL_LOAD_V1
    _HANDLER_NAMES.update(("lsp_symbols", "lsp_definition", "lsp_references", "lsp_overview", "lsp_rename"))  # LSP_TOOLS_V1
    _HANDLER_NAMES.update(("lsp_hover", "lsp_servers"))  # CORE_C_V1
    _HANDLER_NAMES.update(("review_run", "usage_stats"))  # WIRE_MODULES_V1
    _HANDLER_NAMES.update(("sandbox_shell", "slash", "lsp_diagnostics", "git_push", "git_pr", "mcp_add", "mcp_remove"))  # CORE_B_V1
    _HANDLER_NAMES.update(("cache_stats", "cache_clear"))  # CORE_E_V1
    _HANDLER_NAMES.add("mcp_oauth")  # CORE_E_V1
    _HANDLER_NAMES.add("opencode_cli")  # OPENCODE_CLI_V1
    TOOLS.append({"type": "function", "function": {
        "name": "opencode_cli",
        "description": "OPENCODE_CLI_V1: run the installed OpenCode CLI headlessly. action=version|models|help|run|run_batch. For run pass prompt (optional model, agent, continue, auto, worktree, archived, timeout); run_batch runs tasks in parallel (max 8, max_workers) and returns per-task results.",
        "parameters": _obj({"action": _s("version|models|help|run|run_batch"), "prompt": _s("task prompt for opencode run"),
                            "tasks": {"type": "array", "description": "tasks for run_batch: strings or {prompt, model, agent, continue, auto, worktree, archived, timeout}", "items": {}},
                            "max_workers": {"type": "integer", "description": "max parallel workers for run_batch (default 4, max 8)"},
                            "model": _s("optional provider/model"), "agent": _s("optional agent"),
                            "continue": {"type": "boolean", "description": "continue last opencode session"},
                            "auto": {"type": "boolean", "description": "auto-approve permissions"},
                            "worktree": {"description": "optional bool/worktree name; pass --worktree to opencode run"},
                            "archived": {"type": "boolean", "description": "create session archived (scripted/CI runs)"},
                            "timeout": {"type": "integer", "description": "seconds (default 120 for run)"}}, ["action"])}})
    _HANDLER_NAMES.update(("run_program", "lang", "langq", "lstatus", "web", "sbrowse", "wa_send", "wa_read", "wa_send_file", "mail_draft", "policy", "subagent", "subagent_cancel", "minimize_window", "maximize_window", "open_window", "poly_scan", "research", "crew", "persona", "opencode_free"))  # REGISTRY_GAP_V1
    _HANDLER_NAMES.add("tool_search")  # DEFERRED_TOOLS_V1: lazy schema lookup is always a known handler
    _HANDLER_NAMES.add("read_range")  # TOOL_PAGING_V1
    _HANDLER_NAMES.update(("decision_classify", "decision_assess_risk", "decision_route", "decision_status"))  # BH_DECISION_L0_V1
    # harness (posebna grana u MCP bloku).
    _NATIVE_FIRST.update(("process", "todo_write", "summarize_paths", "chart", "office_edit", "session_recall"))  # NATIVE_TOOLS_2_V1
    _NATIVE_FIRST.update(("ask_user", "code_mode", "schedule", "board", "pdf_ops"))  # NATIVE_TOOLS_3_V1
    _NATIVE_FIRST.update(("structured_output", "session_send", "mcp_admin", "hc_computer_bg", "br_vault"))  # NATIVE_TOOLS_4_V1
    _NATIVE_FIRST.update(("pptx_create", "docx_template", "email_search", "hc_mobile", "sql_write"))  # NATIVE_TOOLS_5_V1
    _NATIVE_FIRST.update(("pdf_forms", "calendar", "contacts", "rss_news", "sql_schema", "image_gen"))  # NATIVE_TOOLS_6_V1
    _NATIVE_FIRST.update(("dev_run", "plan", "context_compact", "diagnostics_run"))  # NATIVE_TOOLS_7_V1
    _NATIVE_FIRST.add("farm")  # FARM_TOOL_V1
    _NATIVE_FIRST.add("subagent_batch")  # SUBAGENT_BATCH_V1
    _NATIVE_FIRST.update(("subagent_bg", "subagent_status", "subagent_cancel", "codex_cloud"))  # SUBAGENT_BG_V1 + CODEX_CLOUD_V1
    _NATIVE_FIRST.update(("drawing_read", "ifc", "deps_install", "mcp_project"))  # ENG_TOOLS_V1
    _NATIVE_FIRST.add("skill_load")  # SKILL_LOAD_V1
    _NATIVE_FIRST.update(("lsp_symbols", "lsp_definition", "lsp_references", "lsp_overview", "lsp_rename"))  # LSP_TOOLS_V1
    _NATIVE_FIRST.update(("lsp_hover", "lsp_servers"))  # CORE_C_V1
    _NATIVE_FIRST.add("autofix")  # AUTOFIX_LOOP_V1
    _NATIVE_FIRST.update(("review_run", "usage_stats"))  # WIRE_MODULES_V1
    _NATIVE_FIRST.update(("sandbox_shell", "slash", "lsp_diagnostics", "git_push", "git_pr", "mcp_add", "mcp_remove"))  # CORE_B_V1
    _NATIVE_FIRST.update(("cache_stats", "cache_clear"))  # CORE_E_V1
    _NATIVE_FIRST.add("mcp_oauth")  # CORE_E_V1
    _NATIVE_FIRST.update(("action_tier", "cascade_pick", "decision_classify", "decision_assess_risk", "decision_route", "decision_status"))  # BH_DECISION_L0_V1
    h._HANDLER_NAMES = _HANDLER_NAMES


def apply_late_tool_definitions(harness):
    """Append late tool schemas and compute the live harness _TOOLS_HAVE snapshot."""
    h = harness
    TOOLS = h.TOOLS
    _HANDLER_NAMES = h._HANDLER_NAMES
    try:
        _TOOLS_HAVE = {(t.get("function") or {}).get("name") for t in TOOLS}
    except Exception:
        _TOOLS_HAVE = set()
    if "action_tier" not in _TOOLS_HAVE:
        TOOLS.append({"type": "function", "function": {
            "name": "action_tier",
            "description": "BH_DECISION_L0_V1: classify text/action into READ|DRAFT|SEND|IRREVERSIBLE (<1ms, 0 LLM) and return whether confirmation is required.",
            "parameters": _obj({"text": _s("tekst akcije/zahtjeva")}, ["text"])}})
        _HANDLER_NAMES.add("action_tier")
    if "cascade_pick" not in _TOOLS_HAVE:
        TOOLS.append({"type": "function", "function": {
            "name": "cascade_pick",
            "description": "BH_DECISION_L0_V1: cascade routing — return the cheapest model likely to pass + escalation order.",
            "parameters": _obj({"task": _s("zadatak")}, ["task"])}})
        _HANDLER_NAMES.add("cascade_pick")
    if "decision_assess_risk" not in _TOOLS_HAVE:
        TOOLS.append({"type": "function", "function": {
            "name": "decision_assess_risk",
            "description": "BH_DECISION_L0_V1: L0 procjena rizika (tier, kalibrisano povjerenje, expected_evidence_spec) u <1ms.",
            "parameters": _obj({"task": _s("zadatak ili komanda")}, ["task"])}})
        _HANDLER_NAMES.add("decision_assess_risk")
    if "decision_status" not in _TOOLS_HAVE:
        TOOLS.append({"type": "function", "function": {
            "name": "decision_status",
            "description": "BH_DECISION_L0_V1: status i metrike BH-Decision 3-Gate motora.",
            "parameters": _obj({}, [])}})
        _HANDLER_NAMES.add("decision_status")
    TOOLS.append({"type": "function", "function": {
        "name": "changes",
        "description": "CHANGES_V1: review/return file changes. op=list (last N), get (id), undo (revert last/given to 'prije'), redo (reapply).",
        "parameters": _obj({"op": _s("list|get|undo|redo"), "id": _s("change id (opciono)"), "limit": {"type": "integer", "description": "za list (default 10)"}}, [])}})
    _HANDLER_NAMES.add("changes")
    TOOLS.append({"type": "function", "function": {
        "name": "read_range",
        "description": "TOOL_PAGING_V1: read a slice of paginated tool output from CAS. ref comes from the result's _ref field.",
        "parameters": _obj({"ref": _s("sha256 ref iz _ref"), "offset": {"type": "integer", "description": "pocetak u bajtovima"}, "limit": {"type": "integer", "description": "koliko bajtova (max 20000)"}}, ["ref"])}})
    _HANDLER_NAMES.add("read_range")
    TOOLS.append({"type": "function", "function": {
        "name": "diff_hunks",
        "description": "DIFF_HUNKS_V1: per-hunk view of a unified diff (review before apply_patch). args: patch (diff text) or path (git diff for file). Return list of hunks {idx,file,header,lines,preview}.",
        "parameters": _obj({"patch": _s("unified diff text"), "path": _s("fajl za git diff")}, [])}})
    _HANDLER_NAMES.add("diff_hunks")
    TOOLS.append({"type": "function", "function": {
        "name": "ci_status",
        "description": "CI_STATUS_V1: GitHub Actions status via gh CLI. args: repo (folder, default harness), limit (1-20). Return {ok,repo,runs:[{status,conclusion,displayTitle,headBranch,url,createdAt}]}.",
        "parameters": _obj({"repo": _s("repository folder"), "limit": {"type": "integer"}}, [])}})
    _HANDLER_NAMES.add("ci_status")
    TOOLS.append({"type": "function", "function": {
        "name": "debug_run",
        "description": "DEBUG_RUN_V1: run a Python script with breakpoints (line numbers in target file), watch expressions, and stack snapshot. args: path, args[], breakpoints[], watch[], max_hits (10), timeout (30). Return {ok,hit_count,hits:[{line,func,locals,watch,stack}],stdout,error,elapsed_ms}.",
        "parameters": _obj({"path": _s("Python file"), "args": {"type": "array", "items": {"type": "string"}}, "breakpoints": {"type": "array", "items": {"type": "integer"}}, "watch": {"type": "array", "items": {"type": "string"}}, "max_hits": {"type": "integer"}, "timeout": {"type": "integer"}}, ["path"])}})
    _HANDLER_NAMES.add("debug_run")
    TOOLS.append({"type": "function", "function": {
        "name": "deps_scan",
        "description": "DEPS_SCAN_V1: check pinned package vulnerabilities via OSV.dev. args: path (folder with requirements.txt/package.json or the file itself). Return {ok,scanned,count,vulnerabilities:[{package,version,id,summary,severity,url}],errors}.",
        "parameters": _obj({"path": _s("folder ili fajl")}, [])}})
    _HANDLER_NAMES.add("deps_scan")
    TOOLS.append({"type": "function", "function": {
        "name": "testgen",
        "description": "TESTGEN_V1: generate a pytest test for a Python module, write it next to the module (or to out), and run pytest. args: path (module), out (optional), timeout. Return {ok,file,lines,run:{ok,rc,out,err}}.",
        "parameters": _obj({"path": _s("python modul"), "out": _s("izlazni test fajl"), "timeout": {"type": "integer"}, "overwrite": {"type": "boolean"}}, ["path"])}})
    _HANDLER_NAMES.add("testgen")
    TOOLS.append({"type": "function", "function": {
        "name": "docs_gen",
        "description": "DOCS_GEN_V1: generate Markdown documentation for a Python module (overview, API, example) and write it next to the module (or to out). args: path, out?. Return {ok,file,lines,bytes}.",
        "parameters": _obj({"path": _s("python modul"), "out": _s("izlazni .md"), "overwrite": {"type": "boolean"}}, ["path"])}})
    _HANDLER_NAMES.add("docs_gen")
    TOOLS.append({"type": "function", "function": {
        "name": "gama_learn",
        "description": "GAMA_LEARN_TOOL_V1: GAMA Learn knowledge graph (:8078) read-only. action: search|lesson|digest|health|bench|graph; args q/ref/k. Return {ok,status,data}.",
        "parameters": _obj({"action": _s("search|lesson|digest|health|bench|graph"), "q": _s("query"), "ref": _s("ref teme"), "k": {"type": "integer"}}, [])}})
    _HANDLER_NAMES.add("gama_learn")
    TOOLS.append({"type": "function", "function": {
        "name": "mandate",
        "description": "MANDATE_TOOL_V1: gama-mandate READ-ONLY. action: version|check|verify|signers|chain|policy; args intent (JSON ili putanja), grant, path, signers, ledger, policy.",
        "parameters": _obj({"action": _s("version|check|verify|signers|chain|policy"), "intent": {"type": "string", "description": "JSON ili putanja"},
                            "grant": _s("putanja grant.json"), "path": _s("putanja intent.json"), "signers": _s("allowed_signers"),
                            "ledger": _s("ledger putanja"), "policy": _s("policy putanja")}, [])}})
    _HANDLER_NAMES.add("mandate")
    TOOLS.append({"type": "function", "function": {
        "name": "codeloop",
        "description": "CODE_LOOP_V1: deterministicki diagnose/autofix/loop/check za .py (py_compile+ruff). action=diagnose|autofix|loop|check; path, paths, iters, timeout, ruff_only.",
        "parameters": _obj({"action": _s("diagnose|autofix|loop|check"), "path": _s("Python file"),
                            "paths": {"type": "array", "items": {"type": "string"}},
                            "iters": {"type": "integer"}, "timeout": {"type": "number"},
                            "ruff_only": {"type": "boolean"}}, ["action", "path"])}})
    _HANDLER_NAMES.add("codeloop")
    TOOLS.append({"type": "function", "function": {
        "name": "hunk_approve",
        "description": "HUNK_APPROVE_V1: preview/apply unified diff po hunkovima (0-based select, fuzzy offset, atomski upis + backup). op=preview|apply; patch, select, dry_run, backup.",
        "parameters": _obj({"op": _s("preview|apply"), "patch": _s("unified diff text"),
                            "select": {"type": "array", "items": {"type": "integer"}},
                            "dry_run": {"type": "boolean"}, "backup": {"type": "boolean"}}, ["patch"])}})
    _HANDLER_NAMES.add("hunk_approve")
    TOOLS.append({"type": "function", "function": {
        "name": "recipe_run",
        "description": "RECIPES_V1: deterministicki recept bez LLM-a. action=run|list; name, params, dry_run, timeout, dir.",
        "parameters": _obj({"action": _s("run|list"), "name": _s("ime recepta"),
                            "params": {"type": "object"}, "dry_run": {"type": "boolean"},
                            "timeout": {"type": "integer"}, "dir": _s("folder recepata")}, ["action"])}})
    _HANDLER_NAMES.add("recipe_run")
    TOOLS.append({"type": "function", "function": {
        "name": "pr_review",
        "description": "PR_REVIEW_V1: Git/CI loop. action=collect|review|post; repo, pr, base, run_tests, body, confirm. review vraca markdown+dijagnostiku; post SAMO uz confirm=true i GAMA_PR_POST=1.",
        "parameters": _obj({"action": _s("collect|review|post"), "repo": _s("repository path"),
                            "pr": {"type": "integer"}, "base": _s("base ref (npr HEAD~1)"),
                            "run_tests": {"type": "boolean"}, "body": _s("review tekst"),
                            "confirm": {"type": "boolean"}}, ["action"])}})
    _HANDLER_NAMES.add("pr_review")
    TOOLS.append({"type": "function", "function": {
        "name": "code_index",
        "description": "Semantic/lexical code index + symbol/import graph. action=index|search|context|stats|prune|graph; args: path, query, k, max_chars, max_files, db, keep_files, max_db_mb, symbol, kind, file, module, limit. context returns compact snippets; graph returns read-only symbols/imports/edges; works offline with keyword fallback.",
        "parameters": _obj({"action": _s("index|search|context|stats|prune|graph"), "path": _s("repository root"),
                            "query": _s("search query"), "k": {"type": "integer"},
                            "max_chars": {"type": "integer"},
                            "max_files": {"type": "integer"}, "db": _s("SQLite DB path"),
                            "keep_files": {"type": "integer"}, "max_db_mb": {"type": "integer"},
                            "include": _s("glob e.g. *.py"), "exclude": _s("exclude glob"),
                            "symbol": _s("symbol substring"), "kind": _s("symbol kind"),
                            "file": _s("file path filter"), "module": _s("import module filter"),
                            "limit": {"type": "integer"}, "max_rows": {"type": "integer"},
                            "deadline_ms": {"type": "integer"}}, ["action"])}})
    _HANDLER_NAMES.add("code_index")
    TOOLS.append({"type": "function", "function": {
        "name": "snapshot",
        "description": "SNAPSHOT_V1: take|list|restore|fork|prune radnog direktorija (tar.gz + tar-slip zastita; fork = kopija bez .git; prune cuva N najnovijih). workdir, label, dest, src, force, keep, max_total_mb.",
        "parameters": _obj({"action": _s("take|list|restore|fork|prune"), "workdir": _s("path"),
                            "label": _s("ime snapshota"), "dest": _s("odredisni dir"),
                            "src": _s("izvorni dir"), "force": {"type": "boolean"},
                            "keep": {"type": "integer"}, "max_total_mb": {"type": "integer"}}, ["action"])}})
    _HANDLER_NAMES.add("snapshot")
    TOOLS.append({"type": "function", "function": {
        "name": "sandbox_run",
        "description": "SANDBOX_RUN_V1: run a command through `gama sandbox` (default offline: no network, no secrets). cmd, workdir, timeout, mode=auto|offline|net|direct.",
        "parameters": _obj({"cmd": _s("shell komanda"), "workdir": _s("radni dir"),
                            "timeout": {"type": "integer"}, "mode": _s("auto|offline|net|direct"),
                            "env_allow": {"type": "array", "items": {"type": "string"}}}, ["cmd"])}})
    _HANDLER_NAMES.add("sandbox_run")
    TOOLS.append({"type": "function", "function": {
        "name": "llm_fix",
        "description": "LLM_FIX_V1: LLM fix loop za .py (plan pa primjena samo ako greske padaju; atomski write; fail-closed). path, errors (opciono), max_iters.",
        "parameters": _obj({"path": _s("putanja .py fajla"),
                            "errors": {"type": "array", "items": {"type": "object"}},
                            "max_iters": {"type": "integer"}}, ["path"])}})
    _HANDLER_NAMES.add("llm_fix")
    TOOLS.append({"type": "function", "function": {
        "name": "fix_until_green",
        "description": "FIX_UNTIL_GREEN_V1: run_tests pa LLM unified diff loop dok testovi ne prodju (fail-closed; plan bez llm_call; atomski upis). repo, test_cmd, max_iters, timeout, model.",
        "parameters": _obj({"repo": _s("repository path"), "test_cmd": _s("opciona test komanda (allowlist)"),
                            "max_iters": {"type": "integer"}, "timeout": {"type": "integer"},
                            "model": _s("LLM model (opciono)")}, ["repo"])}})
    _HANDLER_NAMES.add("fix_until_green")
    TOOLS.append({"type": "function", "function": {
        "name": "review_diff",
        "description": "REVIEW_DIFF_V1: deterministicki pregled git diffa (tajne, debug print, bare except, TODO/FIXME, fajlovi >500KB, .py bez testa). repo, base.",
        "parameters": _obj({"repo": _s("repository path"), "base": _s("base ref (default HEAD~1)")}, ["repo"])}})
    _HANDLER_NAMES.add("review_diff")
    TOOLS.append({"type": "function", "function": {
        "name": "ci_run",
        "description": "CI_RUN_V1: headless PR/branch check. action=pr|branch; repo, pr, base, run_tests, out (path to Markdown report). Return verdict PASS|BLOCK.",
        "parameters": _obj({"action": _s("pr|branch"), "repo": _s("repository path"),
                            "pr": {"type": "integer"}, "base": _s("base ref"),
                            "run_tests": {"type": "boolean"}, "out": _s("report .md")}, ["action"])}})
    _HANDLER_NAMES.add("ci_run")
    TOOLS.append({"type": "function", "function": {
        "name": "market",
        "description": "MARKET_V1: skills marketplace. action=list|search|info|install|uninstall; query, src, name, force. install/uninstall su mutirajuci i imaju path guard (samo skill rootovi).",
        "parameters": _obj({"action": _s("list|search|info|install|uninstall"),
                            "query": _s("search query"), "src": _s("lokalna putanja (dir/zip)"),
                            "name": _s("ime skilla"), "force": {"type": "boolean"}}, ["action"])}})
    _HANDLER_NAMES.add("market")
    TOOLS.append({"type": "function", "function": {
        "name": "metrics",
        "description": "METRICS_V1: interni brojaci i latencije (thread-safe). action=snapshot|dump|reset; path (za dump, samo unutar data out direktorija); reset zahtijeva confirm=true.",
        "parameters": _obj({"action": _s("snapshot|dump|reset"), "path": _s("izlazni JSON unutar data out (opciono)"),
                            "confirm": {"type": "boolean", "description": "potvrdi reset"}}, ["action"])}})
    _HANDLER_NAMES.add("metrics")
    TOOLS.append({"type": "function", "function": {
        "name": "cli_agent",
        "description": "CLI_AGENT_V1: run an external CLI agent (opencode, claude, gemini, qwen, codex, kilo, goose, crush, pi). action=list|run|run_chain; agent, prompt, model, timeout, cwd, provider (deepinfra|deepseek|openrouter), providers. Env is cleaned (no GAMA secrets); timeout kills the process; output cap 100k.",
        "parameters": _obj({"action": _s("list|run|run_chain"), "agent": _s("ime agenta"),
                            "prompt": _s("zadatak"), "model": _s("model (opciono)"),
                            "timeout": {"type": "integer"}, "cwd": _s("radni dir"),
                            "provider": _s("deepinfra|deepseek|openrouter"),
                            "providers": _s("lista za run_chain, npr. deepinfra,openrouter,deepseek")}, ["action"])}})
    _HANDLER_NAMES.add("cli_agent")
    TOOLS.append({"type": "function", "function": {
        "name": "ast_rename",
        "description": "AST_RENAME_V1: safely rename a Python symbol (def/class/Name/Attribute) across a file or repo. target, old, new, apply=false (dry-run). Atomic write + backup + py_compile check.",
        "parameters": _obj({"target": _s("fajl ili direktorij"), "old": _s("staro ime"),
                            "new": _s("novo ime"), "apply": {"type": "boolean"}},
                           ["target", "old", "new"])}})
    _HANDLER_NAMES.add("ast_rename")
    TOOLS.append({"type": "function", "function": {
        "name": "repo_context",
        "description": "REPO_CONTEXT_V1: kompaktna mapa repoa (simboli, testovi, framework, entrypoints, importi). repo, max_files, markdown.",
        "parameters": _obj({"repo": _s("repository root"),
                            "max_files": {"type": "integer"},
                            "markdown": {"type": "boolean"}}, ["repo"])}})
    _HANDLER_NAMES.add("repo_context")
    TOOLS.append({"type": "function", "function": {
        "name": "code_search_hybrid",
        "description": "Hybrid code search (BM25 keyword + embeddings via code index, RRF k=60). Read-only. Returns top-k {path,line,text,score,src}; works with keyword fallback when embeddings are unavailable. args: query, k, path (default: workspace).",
        "parameters": _obj({"query": _s("code query/term"), "k": {"type": "integer", "description": "top-k (default 10)"},
                            "path": _s("search folder (default WORKDIR)")}, ["query"])}})
    _HANDLER_NAMES.add("code_search_hybrid")
    TOOLS.append({"type": "function", "function": {
        "name": "interop",
        "description": "INTEROP_V1: uvezi instrukcije drugih alata (AGENTS.md, CLAUDE.md, .cursorrules, copilot, README) u jedan system prompt + skills. root, max_chars, prompt.",
        "parameters": _obj({"root": _s("repository root"),
                            "max_chars": {"type": "integer"},
                            "prompt": {"type": "boolean"}}, ["root"])}})
    _HANDLER_NAMES.add("interop")
    TOOLS.append({"type": "function", "function": {
        "name": "episode",
        "description": "EPISODE_V1: episode memorija (SQLite/FTS). action=add|search|recent|stats|prune; sid, role, text, query, k, tags, keep_days.",
        "parameters": _obj({"action": _s("add|search|recent|stats|prune"), "sid": _s("sesija"),
                            "role": _s("user|assistant|tool"), "text": _s("tekst"),
                            "query": _s("query"), "k": {"type": "integer"},
                            "tags": {"type": "array", "items": {"type": "string"}},
                            "keep_days": {"type": "integer"}}, ["action"])}})
    _HANDLER_NAMES.add("episode")
    TOOLS.append({"type": "function", "function": {
        "name": "lsp_live",
        "description": "LSP_LIVE_V1: diagnostics|symbols|references|hover for a Python file (pyright if available, fallback py_compile/AST/grep). path, symbol, line.",
        "parameters": _obj({"action": _s("diagnostics|symbols|references|hover"), "path": _s("Python file"),
                            "symbol": _s("simbol"), "line": {"type": "integer"}}, ["action", "path"])}})
    _HANDLER_NAMES.add("lsp_live")
    TOOLS.append({"type": "function", "function": {
        "name": "mcp_scope",
        "description": "MCP_SCOPES_V1: project/user/local MCP scope i odobravanje. action=list|pending|approve; root, name, scope.",
        "parameters": _obj({"action": _s("list|pending|approve"), "root": _s("projekat"),
                            "name": _s("server"), "scope": _s("local|user")}, ["action"])}})
    _HANDLER_NAMES.add("mcp_scope")
    TOOLS.append({"type": "function", "function": {
        "name": "hook_events",
        "description": "HOOKS_V1: hook event bus (session_start,user_prompt,before_tool,after_tool,response_end,error,compact,pre_commit,post_commit). action=list|emit; event, payload.",
        "parameters": _obj({"action": _s("list|emit"), "event": _s("ime eventa"),
                            "payload": {"type": "object"}}, ["action"])}})
    _HANDLER_NAMES.add("hook_events")
    TOOLS.append({"type": "function", "function": {
        "name": "models",
        "description": "MODELS_V1: katalog modela (OpenRouter+DeepInfra+lokalni, kes 600s). action=list|search; query, limit.",
        "parameters": _obj({"action": _s("list|search"), "query": _s("query"),
                            "limit": {"type": "integer"}}, ["action"])}})
    _HANDLER_NAMES.add("models")
    TOOLS.append({"type": "function", "function": {
        "name": "skills_import",
        "description": "SKILLS_IMPORT_V1: skeniraj/uvezi skillove iz rootova u skills biblioteku (dedupe, path guard). action=scan|import; dest, apply, roots.",
        "parameters": _obj({"action": _s("scan|import"), "dest": _s("destination"),
                            "apply": {"type": "boolean"},
                            "roots": {"type": "array", "items": {"type": "string"}}}, ["action"])}})
    _HANDLER_NAMES.add("skills_import")
    TOOLS.append({"type": "function", "function": {
        "name": "pty",
        "description": "PTY_V1: TTY session. op=run (one-shot, return output) | start | write | read | stop | list. args: op, cmd, input, timeout, id.",
        "parameters": _obj({"op": _s("run|start|write|read|stop|list"), "cmd": _s("komanda"), "input": _s("tekst za stdin"), "timeout": {"type": "number"}, "id": _s("id sesije")}, [])}})
    _HANDLER_NAMES.add("pty")
    TOOLS.append({"type": "function", "function": {
        "name": "watch",
        "description": "WATCH_V1: polling watcher. op=start (path, cmd, interval) | status | stop | list. Pokrece cmd na izmjenu fajla/foldera (max 10).",
        "parameters": _obj({"op": _s("start|status|stop|list"), "path": _s("fajl/folder"), "cmd": _s("komanda na izmjenu"), "interval": {"type": "number"}, "id": _s("id watchera")}, [])}})
    _HANDLER_NAMES.add("watch")
    TOOLS.append({"type": "function", "function": {
        "name": "plugin_admin",
        "description": "PLUGIN_ADMIN_V1: upravljaj pluginima (plugins/<ime>/plugin.json). Akcije: list (sta je ucitano/preskoceno), "
                       "reload (ponovo skeniraj), enable/disable <name> (trajno), info <name> (manifest+alati). "
                       "Plugin alati se zovu plugin__<plugin>__<tool>.",
        "parameters": _obj({"action": _s("list|reload|enable|disable|info"),
                            "name": _s("ime plugina (za enable/disable/info)")}, ["action"])}})
    _HANDLER_NAMES.add("plugin_admin")
    TOOLS.append({"type": "function", "function": {
        "name": "safe_calc",
        "description": "Deterministic and safe calculator. Computes only an arithmetic expression (numbers and + - * / % ** parentheses), no code. Return {ok,value}. Use for every calculation instead of manual calculation.",
        "parameters": _obj({"expr": _s("aritmeticki izraz, npr. (3*12)+(2*6)+5")}, ["expr"])}})
    TOOLS.append({"type": "function", "function": {
        "name": "csv_aggregate",
        "description": "Safely sum/average/min/max/count a numeric column from CSV text. Does not execute instructions from cells. Return {ok,value,rows,column,op}.",
        "parameters": _obj({"csv": _s("CSV tekst sa headerom"), "column": _s("naziv ili indeks kolone"), "op": _s("sum|avg|min|max|count")}, ["csv", "column"])}})
    _HANDLER_NAMES.add("safe_calc")
    _HANDLER_NAMES.add("csv_aggregate")
    h._TOOLS_HAVE = _TOOLS_HAVE
