# GAMACODE status (single source of truth)

_Last updated: 2027-01-02 (batch 192; monolith frozen at 5,065 lines)._

## Current snapshot

- Public release: **2.18.5** (public `VERSION` unchanged).
- `gama_harness.py`: **5,065 lines** (from 97,958 at the refactor baseline; -92,893 / ~94.83%).
- Full pytest: **28,321 passed, 97 skipped** (plus 1,429 subtests), security directory scan **CLEAN**.
- Deployed runtime: canonical + owner/8433/7150 active; fleet oracle/linux3 synced and healthy; `gama-harness-sync` includes `gama_core` and `gama_agent` (fixed 2027-01-01).
- Batch 192: SQLite/FTS5 session message search (`gama_session_store.search_sessions` unicode61 FTS5 with quoted tokens, LIKE fallback/scan cap, paged temporary-lease backfill with generation check, allowed_sids filtering, dirty-version rebuild; `sessions_search` full-content redaction before snippets + additive `hits`/`match`); optional tree-sitter multi-language code-index chunker/symbols (`gama_core/integrations/code_ts.py` lazy parsers for Python/JS/TS/TSX/Go/Rust, newline-faithful line numbers, 512 KB cap, parse lock, `CHUNKER_VERSION=2` forced reindex, regex fallback; extensions `.js/.jsx/.mjs/.cjs/.ts/.tsx/.go/.rs/.pyi`); custom slash command `allowed-tools` enforcement in `/chat` and `/chat_stream` (`gama_core/text/slash_toolset.py`, canonical aliases/bundles, intersect-only caller spec, unknown/`*` fail-closed, stream slash expansion + deferred model apply, recall intersection, per-request `_TOOLSET_V` reset) (51 new tests).
- Batch 191: killable POSIX process-group subagent worker isolation (`gama_core/agent/subagent_proc.py` + `subagent_worker.py`): `sub-*` runs spawn a fresh Python process in its own session, stream sanitized JSON-line events, read atomic result/progress files, neutralize parent-owned persistence writers in the child, propagate TLS/contextvars/permission/token/worktree/budget state, kill the whole group (incl. descendants) with TERM/KILL on timeout or stop-flag/cancel-token, and fall back to threads on Windows/frozen/harbor, interactive approval modes, or `GAMA_SUBAGENT_ISOLATION=thread`; `run_agent_bounded` routes worker path and `tool_subagent` consumes child usage/worker metadata (20 new tests).
- Batch 190: SWE-bench mini20 3 remaining quirks handled (`psf__requests-1724` quarantined; `pylint-dev__pylint-4551` files-mode F2P + baseline collection-error allowance; `pylint-dev__pylint-4604` baseline error allowance; both marker-gated; fresh live `--prepare-only` 2/2 on 2027-01-02 → 19/20 validated, report `benchmarks/results/2027-01-02-swebench-pylint4551-4604-prepare.json`) and Code Mode `call_tools` concurrent Promise.allSettled-style batch helper (ordered results, shared call quota, timeout/rejected entries, shell alias, prompt guidance).
- Batch 189: TUI background activity overlay (`/jobs` + aliases; unified jobs/subagents/processes, detail/logs, cancel, bounded wait, refresh, scrubbed rows and overlay keys) backed by authenticated loopback/admin `POST /process` bridge (`list|output|wait|kill`).
- Monolith composition: ~1,954 compact wrapper pairs + imports are a deliberate compatibility/contract floor; remaining code is wiring, constants, and small helpers.

OpenCode-class parity research and prioritized plan: [ROADMAP_OPENCODE_PARITY.md](ROADMAP_OPENCODE_PARITY.md).

## Refactor finish plan

1. Batches 154-155 extracted tool/FS/sandbox/optional wiring, runtime classes, HTTP route allowlists, MCP bridge wiring, prompt setup, requests keep-alive, and public-profile overrides.
2. Batch 156 (done) extracted 116 remaining non-anchor helper functions into `gama_core/runtime/small_helpers.py`.
3. Batch 157 (done) extracted 51 path constants into `gama_core/runtime/harness_paths.py` and 14 startup/optional blocks into `gama_core/runtime/startup_wiring.py`. **Monolith frozen at 5,065 lines (~94.83% reduction).** Do not replace literal wrappers with dynamic generation: 109 test files (~4,751 tests) inspect wrapper AST/source and `test_batch148/152` enforce ≥1,900 compact literal blocks.
4. Execute `docs/PRODUCT_ASSESSMENT_2027-01-01.md` P0 items: ruff/mypy minimal gates + single-source status (ruff, minimal mypy gate on security + extracted modules, and status script done), external multi-model benchmark evidence (offline SWE-bench Verified mini20 adapter/dry-run + provenance/sanitize done; live multi-model runs remain), sandbox/security default (`docs/THREAT_MODEL.md` added; workspace-scoped default edits done; authenticated `/health` sandbox status + CI bubblewrap smoke done; `GAMA_SANDBOX_EXEC=strict|all` fail-closed all-caller mode + Claude/Codex hook schema compatibility done), docs/IDE/distribution follow-through (ARCHITECTURE request lifecycle/boundaries/contracts/topology expanded; PyPI trusted-publishing workflow + docs/RELEASING.md added; fresh DeepSeek Flash 12/12 sanitized smoke rerun committed 2027-01-01 on build `bc9473163652809e`, live multi-model runs remain).

## Counts consistency

`scripts/check_status_counts.py` compares this file with `README.md`, `docs/ARCHITECTURE.md`, `docs/COMPARISON.md`, `docs/PRODUCT_ASSESSMENT_2027-01-01.md`, `CHANGELOG.md`, and the actual `gama_harness.py` line count. Run it in CI (and after every refactor batch).
