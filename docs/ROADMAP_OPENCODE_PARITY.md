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
5. **Provider routing + cost**: one global deadline, per-attempt trace (reason/status/latency/
   selected/fallback model), jittered retries, explicit unknown-price warning, role-based routing
   (cheap explore/compact model), strict selected model with explicit fallback policy.
6. **Loop reliability**: identical-call/no-progress detection, bounded repair budget, subprocess
   isolation for hang-prone tools, profile-gated task-specific nudges.

### Wave 2 — TUI parity and edit reliability (2-4 weeks)

7. **Structured TUI** — **Batch A implemented batch 173** in `gama_tui.py` (stdlib-only): SSE block parser (`SSEBlockParser`/`parse_sse_events`/dedupe), event reducer (`new_turn_state`/`reduce_turn_event`/`finalize_turn_state`) for delta/reason/tool/diff/edit_pending/diag/step_receipt/result_meta/done/error, single-POST `stream_chat_events` (no auto-resubmit), worker duplicate-generation fix, minimal queue/turn summary lines + statusline updates, XDG state dir with atomic 0600 session index + legacy `/tmp` migration, `diag` added to `_STREAM_UI_TYPES`. Remaining Batch B/C: structured tool cards/reasoning collapse/diff viewer/diagnostics-test panel, approvals/pending-edit diff/apply/deny UI, plan/build switch, sessions search/fork/export/resume parity, `!cmd`/PTY shell, attachments/notifications, i18n labels.
8. **Plan/todo state machine**: `enter_plan_mode`/`exit_plan_mode`, editable `.gamacode/plans/`,
   checkbox todo validation, stale-plan reminders, read-only enforcement in plan mode.
9. **Edit reliability**: expand fuzzy replacers (block-anchor, indentation-flexible,
   escape-normalized, context-aware, replace-all), format-on-save autodetect (ruff/prettier/
   gofmt/rustfmt), read-before-edit enforcement, paged reads and recovery hints.
10. **Checkpoint/undo/redo**: per-step shadow-git/fsundo snapshot, redo branch, shell side-effect
    tracking, restore files/conversation/both, non-git support.

### Wave 3 — OpenCode compatibility and code intelligence (3-5 weeks)

11. **`gama-import --from opencode`**: providers/models, config, agents, commands, MCP,
    permissions, skills, `.opencode/agent(s)`/`command(s)`, OpenCode SQLite sessions.
12. **Unified incremental code index**: remove 500-file cap, gitignore-aware incremental updates,
    tree-sitter symbols + BM25 + embeddings hybrid, persistent SQLite FTS connection, auto
    retrieval in code mode, index coverage/age reporting.
13. **Code Mode + lazy tool disclosure**: programmatic tool calling with concurrency, `tool_search`,
    deferred MCP/tool stubs at prompt tail, bounded output/artifact store.

### Wave 4 — parallelism, storage and ecosystem (4-8 weeks)

14. **Subagents v2**: queue instead of cap error, cancel token in loop, killable process isolation,
    durable child sessions with `parent_sid`, worktree merge/reject/test/diff UI + TUI drill-in,
    agent frontmatter `permission`/`steps`/`temperature`/`mode`, `tools: *` full access when
    explicitly allowed.
15. **Unified background jobs + notifications**; TUI jobs/process overlay with logs/cancel/wait.
16. **SQLite WAL session store**: migrate `_sessions.json`, per-session atomic append, lifetime
    cost, CLI `-c`/`-s`, move runtime state out of repo root.
17. **MCP/plugin ergonomics**: pooling, OAuth/elicitation, resilient reconnect, lazy loading,
    plugin transforms/hooks, command `allowed-tools` enforcement.
18. **Benchmark vs OpenCode**: complete SWE-bench mini20 env specs (current live subset: 1/2
    configured instances on DeepSeek Flash — flask resolved, pytest-10356 unresolved; local
    host-venv grader approximation, not official/leaderboard), official Docker grader or
    cross-check, Terminal-Bench slice, 2-3 models, same model on OpenCode, compare pass rate /
    wall time / cost / cache hit / tool calls.

## Immediate next batches

- **Batch 169:** native LSP post-edit diagnostics loop + regression fixtures.
- **Batch 170:** lazy startup + prompt-cache/token telemetry.
- **Batch 171:** structured compaction + tool-output artifact offloading.
- Then TUI parity work and remaining SWE-bench env specs in parallel.
