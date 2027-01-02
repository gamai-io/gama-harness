# Roadmap: GAMACODE parity with OpenCode-class coding agents

_Date: 2027-01-02. Based on OpenCode v2.7.0 source/docs research, modern coding-harness
research, and a GAMACODE codebase gap audit. This is a plan, not a claim of parity._

## Baseline

- OpenCode referenced: `anomalyco/opencode` v2.7.0 (formerly `sst/opencode`), MIT.
- GAMACODE: public 2.18.5, `gama_harness.py` frozen at 5,065 lines; last verified full pytest
  count is tracked in [STATUS.md](STATUS.md).
- The goal is a **daily coding-agent replacement**: OpenCode-level terminal/editor workflow and
  speed, plus GAMACODE's shared brain, fleet/sisters orchestration, evidence gate and broad tools.

## What OpenCode has that GAMACODE still lacks (summary)

- **Daemon-first server + thin clients**: one local background server, TUI/Desktop/Web/Mobile/SDK/
  ACP/VS Code clients, event-sourced SQLite sessions, durable inbox `steer|queue`.
- **Daily coding UX**: full TUI with structured tool cards, inline diffs, plan/build modes,
  session tabs/fork/resume/export/import, themes/keybinds, `!cmd`, attachments, notifications.
- **Background subagents by default** (depth 2), worktree strategy registry, durable child
  sessions, `<background-result>` notifications.
- **Code Mode** `execute` tool surface with tool `search()`, lazy disclosure, batched calls.
- **Prompt-cache discipline**: fixed prompt order, hashed instruction deltas, cache warming,
  usage/cache-hit telemetry.
- **Structured background compaction** (cache-aware precompute, checkpoint template, keep tail,
  shrink ladder) and tool-output offloading/spill.
- **Shadow-git snapshots + staged revert** (undo/redo, keep files), per-step checkpoints.
- **MCP ergonomics**: Streamable HTTP, OAuth, pooling, resources, elicitation, reconnect.
- **Formatters** after write/patch (autodetect) and strong fuzzy edit recovery.
- **Provider breadth and routing**: 200+ providers, variants, cache TTL, cost accounting.
- **Automations** (timers/cron/MCP events) and versioned plugin/MCP/SDK ecosystem.
- **OpenCode V2 removed LSP**; GAMACODE can differentiate by shipping real native LSP
  diagnostics in edit results.

## What GAMACODE already has (keep and strengthen)

- Shared brain across agents/machines; heterogeneous sisters (Claude/Codex/local), fleet,
  DAG orchestration, HC.
- Evidence-first verification gates ("never claim without proof"), redaction, permission modes,
  workspace-scoped default edits and strict all-caller sandbox mode.
- Broad 66-tool public catalog, web UI/PWA, MCP/ACP, hooks/skills/plugins/subagents, sessions,
  checkpoints/rewind, code index/search tooling, LSP modules (partial).
- Honest sanitized benchmark reports and a live local SWE-bench mini20 runner/grader increment.

## Prioritized waves

### Wave 1 — quality and speed (1-2 weeks)

1. **Real LSP diagnostics in edit results** — **implemented batch 170** (`gama_core/validation/lsp_post_edit.py`, `gama_lsp_manager.py`, `gama_exec_tool.py`): `didOpen`/`didChange`/`didSave`, timeout-bounded real diagnostics appended to edit result (cap 10, dedupe, compile-line suppression), `diag.lsp` summary, visible degraded fallback. Remaining follow-up: parallel workspace scheduler, crash watchdog/idle eviction, broader server auto-install, remove Serena hard dependency.
2. **Lazy startup** — **implemented batch 171 (part A)** (`gama_core/boot/lazy.py`, lazy paramiko in `gama_ssh.py`, lazy requests/psutil in `gama_resources.py`, `gama_core.boot` registered in pyproject): import `gama_harness` ~795 ms → ~480–610 ms, modules ~2,981 → ~2,751, paramiko/psutil no longer eager. Remaining: lazy leaf imports / requests_keepalive design to approach sub-250 ms.
3. **Prompt-cache + token telemetry** — **implemented batch 171 (part B)** (`gama_core/llm/cache_telemetry.py`, usage_add, token_ledger new columns/migrations/metrics, prompt_cache_apply `tl_cache_key`, cache_prefix_reorder in llm cores, `/usage`/`/telemetry`/Prometheus additive fields, `tl_cache_key` cleared per attempt). Remaining: same-provider retry policy and prefix-hash monitoring.
4. **Compaction + output offloading** — **implemented batch 172**: improved `gama_core/utils/tokens.py` estimator (cached tiktoken/heuristic fallback, role/tool_calls/tools/media accounting); structured compaction template gated by `GAMA_COMPACT_STRUCTURED=1` with bounded sections, artifact-ref preservation and tool-pair integrity; `gama_core/tools/tool_artifact.py` redacted content-addressed artifacts under `out/tool_artifacts/` (0600, rotation, MAX_BYTES-safe hash/size) wired into `cap_tool_result` behind `GAMA_TOOL_ARTIFACTS=1`; reactive context-overflow recovery (`gama_core/llm/context_overflow.py`) wired into sync/stream/models_stream/agent loop/agent_p2 with bounded retries (400/413/422 classifier, level 1-3 shrink ladder). Remaining: enable artifact/structured flags after eval, wire model-facing truncation hooks for all loops, add provider-usage calibration.
5. **Provider routing + cost** — **implemented batch 177**: `gama_core/llm/route_trace.py` context-safe per-request attempt trace (provider/model/ok/status/reason/latency/fallback_from/stage, 20-cap, secret/URL sanitized, log line only multi/fail, additive `/metrics/summary` route_trace), integrated sync/stream/models_stream with begin/end per request; `GAMA_LLM_HARD_DEADLINE` cap enforced across main/overflow/local-compact/models_map paths including streaming connect+read timeouts and pre-call deadline guards; retry jitter (`GAMA_LLM_RETRY_JITTER`, factor env) + `attempt=N/M` logs bounded by remaining time; unknown-price warning once per model (`PRICE_UNKNOWN_MODEL_V1`) + `price_is_estimated()` + optional `price_estimated: True` in usage JSONL/ledger with legacy shape preserved. Remaining: role-based model map and pricing table sync.
6. **Loop reliability** — **implemented batch 177**: `gama_core/agent/loop_guard.py` fingerprints full tool call + canonical result (data/items/job_id changes reset productive streaks), nudge at 3rd identical call+result and stop at 6th (`GAMA_DOOM_*`), repeated-error nudge/stop (`GAMA_ERROR_*`), doom_loop events; old 4-identical unconditional stop replaced; `GAMA_LOOP_NUDGES=off` gates hill-climb/confidence/todo/verification repair/stall nudges while default auto keeps behavior. Remaining: subprocess isolation for arbitrary hang-prone tools (shell already timed/process-group killed).

### Wave 2 — TUI parity and edit reliability (2-4 weeks)

7. **Structured TUI** — **Batch A implemented batch 173** in `gama_tui.py` (stdlib-only): SSE block parser (`SSEBlockParser`/`parse_sse_events`/dedupe), event reducer (`new_turn_state`/`reduce_turn_event`/`finalize_turn_state`) for delta/reason/tool/diff/edit_pending/diag/step_receipt/result_meta/done/error, single-POST `stream_chat_events` (no auto-resubmit), worker duplicate-generation fix, minimal queue/turn summary lines + statusline updates, XDG state dir with atomic 0600 session index + legacy `/tmp` migration, `diag` added to `_STREAM_UI_TYPES`. **Batch B implemented batch 174**: structured transcript blocks (`display_lines`/styled lines), tool cards (`…/✓/✕`, preview, expanded args/result/diff, `Ctrl+O`/`/tools`), reasoning collapse/expand (`Ctrl+R`/`/reasoning`), diff summary/viewer (`/diff`, `+`/`-`/`@@` colored with plain fallback), diagnostics/test panel (`/diag`, `F8`), live ctx/cost/statusline sync from reducer state, secret scrubbing for rendered assistant/tool/diag/diff text, fake-stdscr/partial-App compatibility. **Batch C implemented batch 176**: pending edits/approvals UI and slash commands (`/approvals`, `/pending_edit`, `/approve_edit once|session|project`, `/deny_edit`, legacy `/approve`/`/deny`, 409 CAS handling, command rc/out), plan/build switch (`/plan`, `/build`, statusline/header PLAN/BUILD, plan card + `/plan_show`/`/plan_build`/`/plan_reject`), sessions parity (`/search`, `/fork`, `/export` 0600 default path, `/rename`, `/import`, enriched `restore_session` with reasoning/tools/receipts/pending/live/name), `!cmd`/`!!` async local shell with process-group timeout kill, line-mode `/term` commands; network slash commands run off the curses UI thread and previews/approvals are secret-scrubbed. **Batch 181 polish**: `/attach`/`/prilog` multipart upload via `/session/upload` (`upload_attachment`, `build_multipart_upload`, 50 MB default cap `GAMA_TUI_ATTACH_MAX_MB`, filename sanitize, token redaction), `/detach`/`/attachments` list + dedupe, attachment filenames sent in `files[]` to `/chat_stream` and cleared on send/session switch; `lang` config + `/lang`/`/jezik` bs|en, translated palette/help/new messages, BS defaults unchanged. Notifications already present (`/notify`, beep on unfocused completion). Remaining: deeper TUI overlays, fuller en translation of legacy strings.
8. **Plan/todo state machine** — **implemented batch 175**: `plan_mode` tool (`enter|status|update|exit`; exit from plan never self-approves — returns `needs_approval` + `/plan/<id>/build` hint), current-session-only plan artifact update (replace/append/old-new/step checkbox, 64KB cap, path/sid validation), plan gate honors stored per-sid mode (with `_cur_sid_now` worker fallback), denies `lsp_rename`/`quick_file_create`/`office_edit` and write-like `dev_run` while allowing read/test/lint; todo validation warnings/errors (`GAMA_TODO_STRICT`), `updated`/`stale`/`age_s` additive fields preserving item shape. Remaining: deeper plan prompt/UX integration, stale-plan reminders in model context.
9. **Edit reliability** — **implemented batch 175**: additive fuzzy levels `indent_flexible`/`escape_normalized`/`block_anchor` + window `replace_all` (existing levels/scores preserved; gated via `GAMA_FUZZY_EXTRA`), apply_patch prose/syntax guard + trailing-newline preservation, formatter hook for apply_patch, `gama_fmt` project-config autodetect (ruff/black/prettier/biome, vendor skip, `GAMA_FMT_AUTODETECT`), read-before-edit `ALL`/`FULL` envs + apply_patch target parsing + stale guard for multi_file_edit/apply_patch. Remaining: `hint_line` tool schema wiring, paged read/recovery hint polish.
10. **Checkpoint/undo/redo** — **transactional turn redo implemented batch 179** (`gama_core/storage/rewind_redo.py`, `rewind.py`, `rewind_snapshot.py`, `post_impl.py`): rewind pushes LIFO redo entries with removed messages + pre-restore fsundo snapshot id; `rewind_redo()` restores messages/files in order with warnings on partial restore; atomic temp+replace 0600 stack cap 20 (`GAMA_REWIND_REDO_MAX`), traversal guard, fail-safe malformed/missing, abort-before-mutate if stack write fails; new user-turn snapshot clears redo branch; `POST /rewind {redo:true}` and CLI `/rewind redo [n] [nofiles]`. Existing per-tool changes/fsundo/shell target snapshots (`ct_begin`/`ct_shell_begin`) remain. **Batch 181 shadow-git**: new `gama_core/storage/shadow_git.py` private `GIT_DIR`/`GIT_WORK_TREE` snapshots under `_REWIND_DIR/shadow` (never touches user `.git`), refs `refs/gama/<sid>/<id>`, file/MB caps, list/latest/diff, `restore_paths` path traversal/symlink/.git guards + atomic per-file restore; `ct_begin`/`ct_end` opt-in `GAMA_SHADOW_GIT=1` record `shadow_before`/`shadow_after`/`shadow_root`; `changes` tool undo/redo shadow fallback when backups missing/too-big with sha conflict guards; `ct_shell_targets` detects `dd of=`, `truncate`, `install`, `ln -s`, `git checkout --` in addition to `>`, `tee`, `sed -i`, `rm`, `cp`, `mv`. Remaining: periodic shadow snapshot pruning/GC, per-path sha conflict audit for mixed shadow batches, broader shell write heuristics.

### Wave 3 — OpenCode compatibility and code intelligence (3-5 weeks)

11. **`gama-import --from opencode`** — **implemented batch 178**: `gama_import.py` JSONC parser, `--from`/`from_tool` filter, OpenCode config summary redacted from project/user `opencode.json(c)`, agents/commands/skills copied to `.gama/agents`/`.gama/commands`/`.agents/skills`, session index report only (no DB content read), global duplicate-target dedupe/skip, exact `source_files` allowlist enforced on apply, conflicts set ok False; `agent_defs.py` and `slash_search_dirs.py` discover `.opencode/agent(s)` / `.opencode/command(s)` and `~/.config/opencode` (+`OPENCODE_CONFIG_DIR`). Remaining: OpenCode SQLite session history import, full provider/model config migration.
12. **Unified incremental code index** — **implemented batch 180** (`gama_fts.py` native sqlite3 FTS5 with bounded LRU connection cache + CLI fallback, parameterized inserts and safe quoted MATCH tokens, zero subprocess calls on native path; `gama_codeindex.py` default `MAX_FILES=0` unlimited, `GAMA_CODEINDEX_MAX_FILES` cap opt-in, gitignore-aware walker via `gama_core/integrations/path_ignore.py` with nested rules/negation/dir-only/anchored/`**`, mtime/size cache, coverage/age fields `indexed_at`/`age_s`/`missing_on_disk`/`root`; `code_map.py` uncapped 4000 limit, gitignore walk, cache invalidation on `max_files`/`.gitignore`/`file_sig`/root incl. deletions, `code_repo_map` non-git fallback uses same walker; `gama_rag_hybrid.py` gitignore `_iter_docs` + `auto_context()` compact bounded snippets; `code_index` tool default `max_files=0` + `context` action). Remaining: tree-sitter/robust multi-language chunkers, unified single per-repo index + background watcher/update on write, symbol/import graph unification, default prompt injection.
13. **Code Mode + lazy tool disclosure** — **implemented batch 180** (`gama_code_mode.py` `rank_tools`/`search_tools`/`lazy_catalog`, `build_messages` lazy catalog for >25 tools or `GAMA_CODE_MODE_LAZY`, pinned signatures + other tool names only + `search_tools` rule; sandboxed `run(..., tools=...)` exposes `search_tools()` restricted to allowed tools without counting as tool calls; `run_agent_core` passes tool schemas; existing `code_mode` `call_tool`, `tool_search`/deferred tools, bounded artifacts remain). Remaining: concurrent `Promise.allSettled`-style calls, prompt-tail deferred MCP stubs, background-on-timeout, `agent()/llm()` inside scripts.

### Wave 4 — parallelism, storage and ecosystem (4-8 weeks)

14. **Subagents v2**: queue instead of cap error, cancel token in loop, killable process isolation,
    durable child sessions with `parent_sid`, worktree merge/reject/test/diff UI + TUI drill-in,
    agent frontmatter `permission`/`steps`/`temperature`/`mode`, `tools: *` full access when
    explicitly allowed.
15. **Unified background jobs + notifications**; TUI jobs/process overlay with logs/cancel/wait.
16. **SQLite WAL session store** — **implemented batch 182** (`gama_session_store.py` optional `GAMA_SESSION_STORE=sqlite|sqlite3|wal|db` mode with `sessions` table + WAL/synchronous=NORMAL/busy_timeout, full API dispatch for save/load/load_all/delete/save_many/list_sids/migrate_from_monolith, `append_message`/`append_messages` per-session BEGIN IMMEDIATE atomic append with hist cap, `session_count`/`db_stats`, 0600 db / 0700 dir perms, symlink rejection, corrupt-db quarantine + recreate; harness `sess_load`/`sess_persist_locked`/`session_delete` use `store_enabled()` fallback `dir_enabled()`, failed saves keep retry markers/tombstones; legacy dir/file modes unchanged). Runtime state: `GAMA_STATE_DIR` supported as `DATA_DIR` fallback in `startup_wiring.py` and session store `_data_root` (precedence `GAMA_DATA_DIR` → `GAMA_STATE_DIR` → WORKDIR/repo). Lifetime per-session cost: `session_cost_lifetime.py` incremental usage.jsonl scan + `/cost` dispatcher additive `lifetime_cost_usd`/`session_cost_total_usd`. TUI CLI: `-c`/`--continue` latest session + `-s`/`--session <sid>` override (explicit wins), prompt mode uses chosen sid, interactive App restores chosen sid. Remaining: make SQLite default after migration soak, session search over SQLite/FTS, automatic prune/compaction policy.
17. **MCP/plugin ergonomics**: pooling, OAuth/elicitation, resilient reconnect, lazy loading,
    plugin transforms/hooks, command `allowed-tools` enforcement.
18. **Benchmark vs OpenCode**: complete SWE-bench mini20 env specs (current live subset: 1/2
    configured instances on DeepSeek Flash — flask resolved, pytest-10356 unresolved; local
    host-venv grader approximation, not official/leaderboard), official Docker grader or
    cross-check, Terminal-Bench slice, 2-3 models, same model on OpenCode, compare pass rate /
    wall time / cost / cache hit / tool calls.

## Immediate next batches

- **Batch 176:** TUI Batch C (pending edits/approvals diff/apply/deny, plan/build switch, sessions fork/export/search/resume, `!cmd`/PTY).
- **Batch 183:** subagents v2 (queue instead of cap error, cancel token in loop, durable child sessions + parent_sid, worktree merge/reject/test/diff).
- **Batch 184:** remaining SWE-bench env specs / official Docker grader slice + same-model OpenCode comparison prep.
- Then Wave 3 OpenCode import + unified incremental code index + remaining SWE-bench env specs.
