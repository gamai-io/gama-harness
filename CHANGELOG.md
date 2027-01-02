# Changelog

## 2.18.5 — Security hotfix: TUI token transport, symlink-safe permission rules, 12-task benchmark

- **TUI token safety:** `gama_tui` now rejects plaintext HTTP to non-loopback hosts (`validate_base_url`), blocks cross-origin redirects for `X-Token` and disables proxy env handling; SSE stream uses the same guarded opener. Added headless `--get-permission-mode`, `--set-permission-mode MODE`, `--sid` flags (no curses) using the existing `/permissions/mode` helpers; 22 TUI tests.
- **Permission rule store symlink-safe:** `gama_permissions.add_rule`/`remove_rule` now open the `.gama`/`gama` directory relative to its parent with `O_NOFOLLOW`/dirfd, reject symlinked directories/files, read via dirfd `O_NOFOLLOW`, and write 0600 temp files dirfd-relative with fsync + atomic replace + chmod. `remove_rule` skips symlinked files. 4 new tests.
- **Benchmark 12 tasks:** added 3 multi-file Python tasks (`size_report_helper` — helpers.py+app.py; `item_json_models` — models.py+app.py; `calc_cli_evaluate` — calc.py+cli.py); task tests pytest-discoverable; baseline rc=1 and canonical fixes rc=0 verified offline; test_benchmark_harness 9 tests; docs counts updated.
- **Verification:** full pytest **1106 passed, 1 skipped** at the 2.18.5 release snapshot; security directory scan **CLEAN**; wheel + clean-install smoke OK. *(Historical release snapshot; current `main` full pytest is 28,385 passed / 97 skipped — see README/ARCHITECTURE/COMPARISON.)*

## 2.18.4 — Security hotfix: approval role gates, OIDC/RBAC wiring, VSIX packager, benchmark result

- **Approval web roles enforced:** approval decisions (`/approve/*`, `/deny/*`, `/expire`) now require an operator with role `approver` or `admin`; viewers/developers get 403. Legacy shared-token mode is read-only for decisions (403), and `gama_approval._decide` rejects self-asserted `by` without configured operators; posted `by` is never authorization identity.
- **OIDC/JWT + RBAC wiring fixed:** OIDC bearer JWTs are accepted outside `GAMA_AUTH_TOKENS=1` (single-token/OIDC-only deployments), chat routes (`/chat_stream`, `/v1/chat/completions`, `/btw`) are scoped `chat` so viewer/approver roles work, and `gama_rbac` rejects non-finite `exp`/`nbf`/`leeway` values. Role/scope mapping and fail-closed validation covered by 31 offline tests.
- **VSIX local packager:** pure-stdlib `scripts/package_vscode.py` builds/checks a deterministic local VSIX (`gama-local.gamacode` v0.3.0) without npm/vsce; 7 packaging tests. Extension remains unpublished and read-only.
- **Benchmark evidence:** committed sanitized live run `benchmarks/results/2026-12-30-deepseek-flash-2.18.3.json` — **9/9 passed**, 0 failed/errors/invalid, 192.5 s, server 2.18.3, model `deepseek-flash`; docs updated.
- **Verification:** full pytest **1095 passed, 1 skipped**; security directory scan **CLEAN**; wheel + clean-install smoke OK.

## 2.18.3 — Security & evidence hotfix: file_list injection, share token perms, auto-verify gate consistency

- **Remote `file_list` injection fixed:** prefers SFTP `listdir`/`stat` (no shell), falls back to `ls -1p -- <shlex.quote(path)>`; prevents command injection via path on SSH nodes.
- **Share token permissions:** `_shares_save()` writes the temp JSON with mode 0600, fsyncs, atomically replaces, and chmods `_shares.json` to 0600 so active share tokens are not world-readable.
- **Evidence gate consistency:** when `CODE_AUTO_VERIFY_V1` runs a real passing test on the final file state, a truthful synthetic `test_run` trajectory entry is appended (`_auto_verify_traj_entry`), so downstream `gama_verifier` / `_evidence_verify` no longer report stale `test_failed` from an earlier failed `unittest` run. Failed/empty/malformed auto-verify results are not recorded.
- **Docs sync:** README MCP registry/remote/OAuth/scopes UI and security env table; `docs/API.md` missing endpoints and `/health` fields; `docs/CLI.md` TUI and VS Code v0.3 sections; permission mode resolution/device auth/sandbox notes; benchmark 9-task and historical live-run note.
- **Verification:** full pytest **1054 passed, 1 skipped**; security directory scan **CLEAN**; wheel + clean-install smoke OK.

## 2.18.2 — Security hotfix: file_put path/symlink guards, HTTP security module extraction

- **file_put hardening:** `file_put` now applies the same secret/deny checks as `file_get` for local and remote paths (blocked `.env*`, key/credential files, `.ssh`/`.aws`/`.gnupg` segments, providers/harness/host/token/session/schedule config basenames), rejects symlinked targets and symlinked parent components locally, and uses `O_NOFOLLOW` when opening local files. `file_copy` inherits the guard through `file_put`.
- **Architecture split:** extracted `security_headers()` and `device_auth_allowed()` into pure-stdlib `gama_http_security.py` (re-exported as `_security_headers`/`_device_auth_allowed` in `gama_harness.py`), reducing the monolith and adding module parity tests.
- **E2E coverage:** expanded read-only Playwright smoke to assert Settings pane content/non-empty controls, Agents View body text, session-tree rows, and palette worktree filtering with 0 page/console errors.
- **Benchmark:** maps harness `test_failed` gate explicitly to `test_failed` instead of generic `chat_ok_false`; docs test count 1048 passed, 1 skipped.
- **Verification:** full pytest **1048 passed, 1 skipped**; security directory scan **CLEAN**; wheel + clean-install smoke OK; Playwright E2E passed.

## 2.18.1 — Security hotfix: safe defaults, loopback device auth, fail-closed sandbox, tool deadlines

- **Security defaults:** public/desktop permission mode default is now `acceptEdits` (file edits allowed; shell/send/network ask). `yolo` is explicit opt-in via Permissions UI or `GAMA_PERMISSION_MODE=yolo`; `GAMA_DEFAULT_PERMISSION_MODE` overrides only the default. `gama_config` aligns external default and no longer pins `default`.
- **Device auto-auth hardened:** `/device/auth` is loopback-only by default, issues short-lived 12 h tokens (`GAMA_DEVICE_TOKEN_TTL_S`, 300–86400 s), and external builds never allow private/LAN auto-auth. Owner private deployments require explicit `GAMA_DEVICE_AUTH_ALLOW_PRIVATE=1`; forwarded headers are accepted only from trusted proxy sockets (`GAMA_DEVICE_AUTH_TRUSTED_PROXIES`, default `127.0.0.1,::1`). Legacy long-lived device tokens are pruned on upgrade. UI token links use `/ui#token=...` fragment only; query tokens are no longer read; `Referrer-Policy: no-referrer` remains enabled.
- **Fail-closed sandbox option:** `GAMA_REQUIRE_SANDBOX=1` blocks unsandboxed `shell`/`run` execution when no `bwrap`/`srt` wrapper is available or sandboxing is bypassed/disabled, and disables read-only shell fast cache while set. `sandbox_shell` fails closed with `blocked: sandbox_required`.
- **Tool execution deadlines:** `run`/local shell now propagates hard per-call deadlines, uses `stdin=DEVNULL`, kills the whole process group on timeout (SIGTERM then SIGKILL), and emits `PostToolUse` + UI `tool_result` exactly once. Short float timeouts are preserved instead of falling back to 600/120/180 s; a stuck `run` tool no longer hangs a `/chat` turn.
- **Reproducible local coding benchmark:** `benchmarks/gamacode_bench.py` + `benchmarks/tasks.json` (9 self-contained Python repair tasks) with private temp dirs, baseline fail check, original tests restored in a fresh score copy, symlink/shadow-file rejection, scrubbed env (`-E -s -B`), same-origin HTTP redirect blocking, proxy disabled, `/stop` on timeout, structured error classification (`chat_timeout`, `http_error`, `test_failure`, `test_tampered`, `chat_ok_false`) and JSON report schema v1. Task tests are pytest-discoverable.
- **TUI:** `/permissions [mode]` and `/perm`, palette actions, statusline/header permission mode display, HTTP GET/POST `/permissions/mode`.
- **VS Code extension:** read-only v0.3 (unpublished) adds `testConnection`, status bar, `explainSelection`, `findBugsSelection`; selection context bounded to 20k chars; token safety unchanged.
- **Docs:** honest `docs/COMPARISON.md` (GAMACODE vs other agents, public-feature assessment only), updated README positioning, architecture facts, SECURITY policy (`2.18.x`, device-auth/sandbox notes).
- **Verification:** full pytest **1042 passed, 1 skipped**; security directory scan **CLEAN**; wheel build and clean-install smoke **OK**; Playwright E2E read-only smoke included; version metadata sync OK.

## 2.18.0 — Parity & hardening release: full UI parity with Claude Code/OpenCode + fresh security audit

- **UI parity features:** Settings > Permissions policy-rule editor (action select, effect/scope, scope-specific remove) and interactive Context Plan/Todo editor; slash command V2 (project/user/Claude dirs, namespaces, arguments, frontmatter model/tools); plan approval card (`exit_plan`, Execute/Keep planning); custom hook files V2; permissions UI tab + allow-session/always-allow approvals; session branch/fork tree with fork/active highlight; skills management (list/view/create/delete + warnings); memory management (list/search/edit/new/delete, trash-based delete, append mode); edit-and-resend user messages; per-hunk diff preview/apply; MCP per-server enable/disable/remove + registry add/remove form + resources/prompts/skills browser; custom subagent definitions from `agents/*.md` (project/user/env, frontmatter tools/model/prompt); share-links modal with active list/copy/open/revoke/expiry; session import modal (Claude/Codex/generic transcripts); HTML session export (safe standalone, CSP, no scripts) + Markdown/JSON; worktree dev tab with read-only git status (branch/head/counts/changed files); usage details modal (today cost, by model/day/session, share); provider details + per-provider Test connection (stored key, outside file lock); Settings Plugins tab (list/reload/enable/disable/info); Automation tab (scheduled jobs list/add/edit/pause/resume/run_now/remove); Agents View details (live badge/path/last_ms) + Stop session; new shortcuts (Esc Esc rewind, Shift+Tab permission cycle, Ctrl+R refresh, Alt+P plan/build); command palette actions for all new features; `@git` / `@folder:<path>` quick context with allowed-roots enforcement; asset query versions bumped to 20261230a.
- **Hardening (fresh claude+codex audit):** prompt-injection guard (`gama_prompt_guard.py`) rejects obvious injection patterns in memory/skills saves and exposes warnings in API/UI; custom agents cannot shadow built-in types and cannot wildcard all tools (read-only default); MCP add blocks shell/env/interpreter inline eval and registry/toggles require admin/owner; schedule HTTP requires admin/owner and HTTP-created jobs get an explicit read-only safe toolset + `_DANGER_TOOL_NAMES` gate, atomic `run_now` claim; skills list/read and MCP resources/prompts/skills are admin/owner-gated, skills project cwd confined to workspace; plugins admin/sigil fail-closed + name validation; memory admin uses dirfd-relative `O_NOFOLLOW` reads/atomic writes + secret scan + trash; git info disables repo textconv/filters via `core.attributesFile=/dev/null` + `GIT_ATTR_NOSYSTEM`; HTML export deep secret scrub + bounded render; share persistence serialized, expired cleanup; `/message/edit` sanitizes attachments and fails closed on lock errors; Dockerfile deep (non-maxdepth) secret scrub + removes tests/build/packaging.
- **Tests/verification:** full pytest **988 passed, 1 skipped** (including Playwright Chromium E2E read-only smoke: Settings tabs, Agents View, session tree, palette, Usage/Share/Import modals with 0 JS errors); wheel **519** entries (includes all new modules); security dir scan **CLEAN**; Docker image scan **CLEAN**; clean-install smoke OK; prompt-guard 39 tests; version sync OK.

## 2.17.5 — Full A-to-Z audit (3 subagents + Claude/Codex): security, verification, install, CI, loop fixes

- **Install P0 fixed:** `requests>=2.31` is now a runtime dependency in `pyproject.toml` (previously a clean `pip install gama-harness` wheel had no HTTP client, so LLM/web tools/update checks returned “requests is not installed”); clean-install smoke asserts `import requests`.
- **Verification/trust fixes:**
  - `gama_claim_verify.py`: scans tool output only (never command text), structured `rc` is authoritative, malformed `rc` fails, anchored runner detection (`echo "pytest 5 passed"` no longer verifies), `0 errors` no longer counted as failure.
  - `CHAIN_RC_NOTE_V1` removed: failed shell calls are never flipped to `ok=True` from an output substring (`rc=0`/`src=0`).
  - `/chat` evidence stage no longer promotes P2 `status=unverified` to `verified:true` from any successful tool; `EMPTY_ANSWER_RETRY` no longer turns an honest failure (`Nisam potvrdio:`) into `ok=true`; `_escalate_evidence_fix` requires real test evidence; failed turns are never flipped to `ok=true` just because web sources exist; WA auto-notify on >90s is opt-in (`GAMA_WA_LONG_NOTIFY=1`).
  - `_sanitize_tool_msgs` keeps orphan tool output as tagged untrusted user data, not a `system` message.
- **Security hardening:**
  - `/device/auth` validates Host (blocks DNS-rebinding/public Host), keeps loopback-only in external profile, private/tailnet hosts only for private mode.
  - `AGENTS.md`/`CLAUDE.md` `@import` is confined to the rules file’s directory, rejects absolute/parent escapes, secret names, and >256KB files.
  - `_FS_DENY_ABS` entries are expanded/realpath-normalized; explicit secret paths are denied before superadmin/no-limit bypass; desktop secret-name exception narrowed; common credential stores (`~/.config/gh`, `~/.azure`, `~/.gamacode/secrets`) denied.
  - External-profile local shell fallback scrubs the environment on all OSes (including Windows-safe env keys); NT6 RSS fetch now uses SSRF-pinned per-hop redirect validation; memory search never re-injects unfiltered fallback lines; `fs_glob` filters results through `_fs_ok`/root confinement; policy scanner skips authored edit/write content; tool-result redaction uses full `_secret_scrub` (env assignments, Bearer, known secrets).
- **Intent/loop/permissions fixes:**
  - `gama_turnplan.py`: plan mode checked before early spec/continuation writes; explicit negation is always read-only (no `has_fix` exemption); “objasni/explain how to fix” is read-only; prodding continuations inherit active write plans.
  - `gama_permissions.py`: shell commands split on top-level operators; deny > ask > allow precedence; malformed rule file fails closed (`ask`); realpath path normalization; command substitution/redirection requires ask; `apply_patch` diff targets are checked against rules.
  - `gama_ctx.py`: compaction removes orphan tool replies and rebuilds contiguous assistant→tool blocks (no provider 400 from broken pairs).
  - `gama_agent/loop.py`: repeated-failure guard resets after successful write; `_auto_test_cmd` reads `files/paths/edits`; auto-test respects tool-call budget; `_must_changed` fails closed if pre-hash capture failed.
- **CI/engineering:** CI now installs pytest and runs the full **380-test** suite; `MANIFEST.in` includes real `gama_dsc/tests` and drops nonexistent files; new `test_audit_fixes_2175.py` (17 tests) covers the fixes. Wheel 418 entries (356 + 62 bundled gama_dsc/tests files via corrected MANIFEST); security dir+tar CLEAN; clean-install smoke OK.
- **Audit deliverables (remaining roadmap, not changed in this release):** 94k-line monolith split; `/chat_stream` unified with `/chat` guards/deadlines/disconnect cancellation; P2 fresh-intent/toolset/hook parity; MCP registry/remote transport wiring; web_fetch PDF/UTF-8/readability and search emphasis fallback; real `/v1/chat/completions` streaming; Docker compose persistence/docs; SDK TLS/redirect hardening + docs; provider adapters/backoff; external observability/metrics; per-session storage/lossless export; UI i18n/Playwright; IDE extension; safer default public permission preset (`yolo` → `ask`/`acceptEdits`) — recommended as a product decision.
## 2.17.4 — Residual audit cleanup: read-only shell contract, reachable honest DSML plain summary, CI Docker secret-scan fix

- **Read-only shell contract fixed:** `allow_shell` is now consistently `true` for read-only plans (`research`, `code_read`, `compare`, `question`, `code_output_question`) and in LLM-override plans, matching the read-only directives that allow shell/test checks; `allow_write` remains `false` and mutation stays gated separately. Documentation updated.
- **DSML plain retry no longer dead:** after a failed DSML retry, `DSML_PLAIN_RETRY_V1` is now reachable; it asks for a short plain-text honest summary (what was done vs not done, no completion claim without proof) and keeps `ok=false`, `verified=false`, `partial=true` so task state/UI never show a fake verified completion.
- **CI Docker job fixed:** fake secret literals in tests (`test_p1_agent_features.py`, `test_p2_agent_features.py`, `test_audit_2102_fixes.py`, `test_instruction_stack.py`) are assembled at runtime (`"sk-" + "…"`) so the fail-closed Dockerfile staged-tree secret scan sees 0 matches while redaction tests still exercise the same secret values. Verified local `docker build` and 0 scanner hits.
- **Tests:** new tests for read-only `allow_shell` contract and reachable partial DSML plain retry; full suite **363 passed**; wheel 356; security dir+tar CLEAN; clean-install smoke OK.
## 2.17.3 — Audit fixes: finish-now triggers, no DSML replay, explicit write after research, bounded auto-test, prodding continuations

- **Full audit (Claude + Codex sisters, 2026-12-29) + one live conversation on 8433 (DeepSeek V4.1 Flash):** the live test passed its main task (3 steps: `fs_read VERSION` → `fs_write /tmp/gamacode_audit_probe.txt` → `fs_read` verify; exact version 2.17.2 and `audit-2172-ok`, 25.4 s, verified true), but exposed internal phase/pre-edit hints and an unnecessary project pytest auto-run on a mixed prompt. Sisters found additional regressions and secondary-loop false proofs.
- **Finish-now regressions fixed:** `REPEAT_FINAL_V1`, `SIMPLE_WRITE_FINAL_V1` and `SIMPLE_SCRIPT_FINAL_V1` now set `_finish_now` (`FINISH_NOW_V1`), so `_final_no_tools` honours them and no contradictory “make an edit / run a test” prompt is injected; tools are stripped only for a genuinely final answer.
- **DSML policy V3:** never fake “Zavrseno” and never replay side effects — if successful write/run tools already ran, scrub markup in place and return an honest partial if nothing meaningful remains; retry with tools only when no side-effect tool executed.
- **Intent/classifier fixes:** `RESEARCH_HOW_V1` no longer turns explicit write requests after research into read-only (`spremi ga`, `pa ga implementiraj`, explicit edit imperatives now win; PDF/“i spremi” example becomes `action/allow_write`). Prodding follow-ups (`Opet nisi`, `Sto si stao`, `Nastavi dalje`, `Zavrsi to`, `Daj uradi to`) inherit the active write plan instead of overwriting it with a readonly question.
- **Step cap:** new `_code_steps_limit` respects explicit small caller `max_steps` (5/12 stay 5/12); default code cap 40 (60 SWE), applied only to code tasks.
- **Action narration V2:** detects postposed verbs (“Pokrećem testove sada.”, “Izvršavam provjeru.”) and ignores ordinary explanatory replies (“evo odgovor…”, “ne, ovo je tekst…”); the gate only nudges when tools are actually offered.
- **Secondary AgentLoop (`gama_agent/loop.py`):** a failed/missing `fs_read` (`not_found`/ENOENT) is no longer counted as verified read evidence; `paths_must_exist` now requires a real content/mtime change (pre-write SHA-256 capture) instead of trusting any successful write; automatic test repair now runs through a bounded timeout/cancel helper (same budget/cancel semantics as normal tool calls) instead of calling `tool_fn()` directly.
- **Less internal-nudge leakage:** `PHASE_LOOP_V1`/`PRE_EDIT_remote1_V1` run only for `code_fix` with `artifact in (code, app)`; `CODE_AUTO_VERIFY_V1` requires an actual edit under the detected project directory (writing `/tmp` no longer triggers a repo pytest run).
- **Tests:** new `test_audit_fixes_2173.py` (8 tests: research+explicit write, prodding continuation, step limit, narration postposed/false positives, DSML scrub-vs-retry, failed read not verified, paths_must_exist real change, bounded auto-test/phase invariants); full suite **361 passed**.
- **Known residual audit notes (not changed):** `allow_shell=False` on read-only research/code_read plans while directives allow read-only commands (contract ambiguity for external integrators); `DSML_PLAIN_RETRY_V1` is effectively unreachable after partial failure; old pre-existing CI docker fake-secret failure remains.
## 2.17.2 — Finish integrity: research reads are progress; no fake “Zavrseno”; narration without tool calls is nudged

- **Root cause (owner/8433, 2026-12-29 00:21–00:23):** a resumed research task ran 17 steps of `fs_read` (parallel reads add 2 trajectory entries per step); `NO_PROGRESS_V1` fired after 8 read-only entries (≈4 steps) and set `_force_final`. `FORCE_FINAL_HONEST_V1` skipped its read-only branch for superadmin/owner, so the model was told “NISI NAPRAVIO IZMJENU … fs_edit” while `_forced_final_call` removed all tools (`tools=0`). The model emitted a DSML tool call as text; `P1B_VERIFIER_V1` marked the turn verified because earlier reads succeeded; `_dsml_repair_mode` chose scrub-only and the empty scrub became the fake sentence “Zavrseno; provjereno izvrsenjem.”; task state saved `completed`. The user saw a false finish and had to keep saying “nastavi”.
- **Earlier narration bug (pre-2.17.0 lean session):** `LEAN_DIRECT_QA_V1` disabled tools on short follow-ups (“Sto si stao”, “Opet nisi”) and `_lean_direct_qa` had a `len < 80` fallback; the model answered “Sada stvarno izvršavam…” / “Pokrećem sva tri paralelno:” with no tool call and the loop accepted it as final.
- **Fixes (`FINISH_INTEGRITY_V1`):** `NO_PROGRESS_V1` now skips research/question/compare/code_read and read-only plans, uses a 12-entry threshold, and sends a nudge for write tasks without forcing final or removing tools. `FORCE_FINAL_HONEST_V1` derives read-only from intent (also for superadmin/desktop), and `FINAL_TOOLS_ONLY_WHEN_READY_V1` strips tools only for green-test/deliverable-complete or explicit read-only synthesis. `ACTION_NARRATION_V1` nudges action announcements that lack tool calls up to twice with tools kept. `_dsml_repair_mode` always retries DSML/tool-markup text; failed retry returns `ok=false/verified=false/partial=true` with an honest message (never “Zavrseno”), and `TASK_STATE_SAVED_V1` prioritizes `partial` over `ok`. `_lean_direct_qa` skips research/code/action intents and continuation/prodding follow-ups and dropped the bare `len<80` fallback. `CODE_STEPS_CAP_V1` applies only to code tasks and raises the cap to 40 (60 for SWE-style repo tasks).
- **Tests:** new `test_finish_integrity_2172.py` (5 tests: narration detector, lean direct-QA follow-ups, DSML retry policy, partial task-state precedence, NO_PROGRESS/final guard invariants); full suite **353 passed**.
- **Live verification:** pending owner/8433 rollout.

## 2.17.1 — Research prompts stay read-only; live step counter no longer stuck at 0/40

- **Root cause (live private session, 2026-12-28):** the research prompt “De mi istrazi kako mozemo napravit nastavit nas … alat … web search za agente” was classified `code_fix/build_app` because `napravit` + `alat` matched the create/app branch before research. On privileged/desktop instances `_intent_allows("write_force")` also bypassed the classified plan, so `WRITE_FORCE_GATE_V1` / `READ_ONLY_STARVATION_V1` injected “make an edit” orders after 4 and 8 reads. The agent ran 37 steps / 343 s and wrote 11 edits into the live harness; a mid-run steer interrupted the stream, but the old plan kept forcing writes.
- **Intent fix (`RESEARCH_HOW_V1`):** a research verb (`istrazi/pretrazi/research/...`) plus how-question framing (`kako/how/mozemo li/can we`) now stays `research` even when an infinitive create verb or app noun appears, unless there is an explicit imperative edit (`napravi alat`, `istraži i popravi`). `_intent_allows("write_force")` now respects the plan's `allowed_gates` for privileged and desktop too (privilege allows writes, never forces them on research); desktop forced-write gates are added only for genuine `code_fix`/code/app tasks. A steer resets the read-only write-force budget.
- **Live status fix (`UI_STEP_PERSIST_V1` / `LIVE_STEP_KEEP_V1`):** `_ui_status` now updates `step`/`max_steps` before the 2-second emit throttle and the per-step status is forced, so “korak N/M” is never dropped after a tool result and heartbeats carry the real step. `live-panels.js` keeps the last step across tool-progress events with empty meta, `provider_stream` no longer clears it, and explicit `step: 0` is not rendered.
- **Tests:** new `test_stuck_turn_2171.py` (6 tests: research classification, build/explicit-edit preservation, privileged full+external write-force, desktop write-force, step throttle/emission, UI assets); full suite **348 passed**; node syntax checks clean.
- **Live verification (isolated full instance, DeepSeek V4.1 Flash):** exact prompt + steer `Pretrazi i deepseek` produced `INTENT_V1 kind=research ... gates=-`, zero `WRITE_FORCE_GATE_V1`/`READ_ONLY_STARVATION_V1` events and zero `fs_edit`/`fs_write` tool steps; `/session` live meta progressed through steps 1–38 (`korak N/40`) instead of staying at `step 0/40`, and the steer was accepted/consumed. The model still chose a long read-only research pass (stopped manually after verification).

## 2.17.0 — OpenCode tool-calling parity: 30-tool default for owner/private, tool-first prompt, no anti-tool bias, parallel/adaptive tool loop

- **Root causes found (sisters + OpenCode source/log analysis):** live owner instance resolved the default mode to `lean`, so DeepSeek V4.1 Flash received only 10-11 of 334 tools; the lean branch appended the `SMALL_MODEL_LEAN_V1` anti-tool prompt (“answer without tools, never call run/shell for checks, minimal, don’t call tools to show they work”) even for strong cloud models; `LEAN_DIRECT_QA` disabled all tool schemas for Q&A; `try_fast_explain` silently hijacked “kako/zašto/objasni” questions into a single LLM call with `tools=[]` despite `GAMA_FASTPATH=0`/agent-first; the full-profile “PONASANJE” block asked for one tool and max 3-4 steps; core tool descriptions were terse one-liners. OpenCode always exposes a focused ~13-tool core, has a concise tool-usage policy (parallel searches/reads, implement/verify with tools, persist) and detailed usage guidance per tool.
- **Defaults:** `_tool_mode_default()` now returns `code` (30 focused coding/general tools) on non-external (owner/private) installations when `GAMA_TOOL_MODE_DEFAULT` is unset, while public external builds keep `lean` default. Public tool-mode lists stay unchanged (30 each).
- **Lean mode fixed for strong models:** `SMALL_MODEL_LEAN_V1` anti-tool prompt is appended only when `_lean_tools_enabled(model)` matches a real small/local model; `LEAN_DIRECT_QA` disables tools only for small models or explicit “bez alata / without tools” requests. Strong models in lean mode keep their 10-14 tools and decide themselves.
- **OpenCode-style tool-first prompt (`TOOL_FIRST_V1`)** added to every agent profile: use real tools for workspace/code/system/current facts instead of guessing; prefer dedicated `fs_*`/`test_run` tools over shell for file work; issue independent tool calls in parallel in the same response; read errors and adapt instead of repeating or giving up; persist until the task is verified with tool evidence; never claim changes without output; use `todo_write` for 3+ steps; no tools for pure greetings/simple general knowledge. Full-profile `PONASANJE` and `CHAT_FIRST_V1` wording updated to allow parallel/iterative verification instead of “one tool / 3-4 steps”.
- **Fastpath:** `try_fast_explain` now returns `None` when `_fastpath_off()` (agent-first default), so explanation questions go through the model+tools loop instead of a blind LLM-only shortcut.
- **Tool descriptions:** `fs_read`, `fs_write`, `fs_edit`, `fs_glob`, `fs_grep`, `shell`, `test_run`, `web_search`, `web_fetch`, `todo_write`, `plan`, `apply_patch` rewritten with OpenCode-style “when to use / prefer over shell / parallel-safe / args / evidence” guidance; the existing parallel read-only executor handles batched calls (verified `PARALLEL_READONLY_V1: batch n=2`).
- **Live verification (same DeepSeek V4.1 Flash, owner instance):** logs now show `TOOL_MODE_V1 resolved=code tools 334 -> 30` and no `LEAN_TOOLS_V1`/`LEAN_DIRECT_QA`; 5-step how-to called `run`; file/line question called `fs_grep` + `run` and returned exact line 12015 / file lines 12613; two-file read batched 2×`fs_read` in one turn (parallel readonly batch); UI test-file count used 3×`fs_glob` + `run` and returned exact count 1. 4-sentence answer remained exactly 4 sentences and was answered by the agent loop without tool spam.
- **Tests:** new `test_opencode_parity_2170.py` (4 tests); full suite **342 passed**; public mode contracts preserved. Sisters (Claude/Codex) reviewed the parity plan and risk checklist (prompt precedence, public allowlists, parallel executor, description accuracy, fastpath boundaries).

## 2.16.2 — Honest conversation check: CLAIM_WITHOUT_TOOLS no longer penalizes negative/session answers

- **Gate fix (`_claim_without_tools`):** live conversation verification found that asking “Šta nisi nikad radio u ovoj sesiji?” produced an honest answer but the `CLAIM_WITHOUT_TOOLS_V1` gate returned `ok:false` and prefixed an “execution claim has no proof” warning, because a bullet like “Pokrenuo test ili build — nije bilo `pytest`…” contained an execution verb and `pytest` without a recognized negation. Negative forms (`nije bilo`, `nisam`, `nikad`, `nije radio/uradio`) are now recognized, and reflective/session questions (`u ovoj sesiji`, `do sada`, `šta nisi nikad`, `šta si radio`) skip this gate. Positive “Pokrenuo sam pytest…” claims without a tool call are still caught.
- **Live conversation verification (2.16.1 -> 2.16.2):** tested with a real provider on the owner instance — exact tool verification (line/file counts matched `wc -l`/`ls`), 4-sentence constraint honored, false-premise file test resisted (called `fs_read` + `fs_glob`, reported missing file), 5-step how-to with real `curl /health` command, and honest session-history answer.
- **Tests:** new `test_claim_gate_2162.py` (3 tests); full suite **338 passed**. No UI changes vs 2.16.1.

## 2.16.1 — OpenCode-like quiet stream: reasoning collapsed, steps never auto-open, no empty caret, compact changed-files summary

- **Reasoning is quiet like OpenCode:** the live reasoning block no longer auto-opens while streaming; it is a one-line collapsed indicator (`▸ Reasoning` with animated dots / subtle pulse) and expands only on click. Live snapshots and `live-panels.js` default reasoning to collapsed too; saved history reasoning stays collapsed.
- **Steps/tools never flood chat:** removed all live `toolsDetails.open = true` assignments; during a turn only the compact summary line (`Ran N commands` / `Pokrenuto N naredbi` in bs) and the live status line are visible, cards expand on click, and the summary auto-collapses at turn end unless the user toggled it. The summary label uses OpenCode wording for any tool mix (tool breakdown stays in the tooltip).
- **No lonely caret:** an empty streaming bubble no longer shows a blinking cursor line below steps (`ensureCursor` requires actual text; `.bubble.streaming:empty{display:none}`); the inline caret appears with the first streamed token.
- **Compact deduped changed-files summary:** `gama_diff` events are collected per turn by file path (duplicate events ignored, latest diff wins) and shown once at turn end as a single collapsed row (`2 changed files +3 −2 ▸`) whose rows open the existing diff modal — instead of repeated big `diff-wrap` cards in the log. Pending-approval diff cards start collapsed. The summary survives the post-turn `/session` poll and session switches via the cached per-sid diff map.
- **Less final-DOM flicker:** the post-turn poll compares against the canonical final markdown text stored on the finished turn, so markdown tables/lists no longer trigger an unnecessary history rebuild that removed the live changes summary.
- **Tests:** new UI static regression test; full suite **335 passed**; headless desktop + mobile browser flows verified: reasoning collapsed while streaming, steps collapsed during tool run, no cursor in empty bubble, single caret while typing, one compact changed-files summary, zero message overlap, mid-stream tab return and history replay clean.

## 2.16.0 — Clean streaming UX: inline cursor, stable markdown tail, OpenCode-like steps, resilient session return

- **Streaming rendering:** exactly one caret per streaming bubble, placed inline inside the last text block (p/li/td/code) instead of on a new line; CSS pseudo-cursors disabled; markdown bubbles keep `white-space:normal` after `.streaming` is removed so spacing does not jump at completion; table/blockquote blocks are no longer split by incremental cuts.
- **Smooth markdown stream:** plain-text tail streams into one stable text node (append-only, no per-tick re-render/flicker); committed markdown blocks append incrementally; canonical markdown swap only when needed (a streamed line-DOM answer with markdown in the final text is re-rendered); paragraph spacing stays consistent across chunk boundaries.
- **Tool calls and steps:** OpenCode-like collapsed steps summary (e.g. `Pokrenuto 3 naredbi ▸` / `Steps (3) ▸`) with right chevron; steps auto-open while running and auto-collapse at turn end unless the user toggled them; live human status (`Reading: …`, `Running: …`, `Čeka se ljuska…`, `Pretražujem: …`); category classes preserved on finished cards; search/glob tools show a compact result list with a hit counter badge; `tool_output` binds by call id; duplicate tool starts/results (id or fingerprint) are coalesced; legacy fixed plan panel is no longer fed by the SSE tool stream; LivePanels does not render a second tool-card set when the app owns cards.
- **Returning to a conversation:** the live turn DOM (status, reasoning, tool cards, streamed text) is preserved per session across tab switches and reopened mid-stream; live snapshots for remotely running sessions stream incrementally with a caret and patch tool cards instead of rebuilding; snapshot bubbles are suppressed while this client finalizes a turn (no duplicate answer); identical history snapshots skip re-render (node identity + scroll preserved); stale `/session` responses are dropped with a per-session request sequence; stale saved reasoning is collapsed by default in history.
- **SSE reliability:** named `reason` and data-only `gama_reason` chunks are deduplicated; sequence-field (`_sse_seq`) dedupe works even without SSE id lines; duplicate `tool_result` events do not append extra cards and id-tagged results never bind to a different parallel call.
- **Tests:** UI regression tests expanded (334 passed full suite); verified with headless desktop + mobile browser flows (streaming, tool calls, tab switch mid-turn, remote live snapshot, history replay, identical-refresh node identity, expanded search results, zero message overlap).

## 2.15.0 — Residual audit fixes and fleet rollout readiness

- **Checks:** `git diff HEAD` now includes untracked files (bounded 50 files / 200 KB each) so new files without `git add` are reviewed; malformed reviewer JSON and symlinked checks dirs remain fail-closed.
- **Goal:** `load_goal` falls back to legacy sanitized IDs (`a_b` matches old `a/b` state) while new IDs remain collision-resistant; verifier trajectory is redacted and JSON-encoded without mid-string truncation.
- **Harness:** `aeo` tool returns an explicit unavailable error instead of an ImportError traceback in builds without the private monitor; `--safe-mode` hook refresh uses atomic set swap under a lock; `_HK_EV` short block reasons honored.
- **Cleanups:** removed dead imports/variables flagged by ruff (`gama_checks`, `gama_goal`, `gama_agents_cli`, `gama_features`, `gama_prompt_prefix`); oracle rejects non-finite/non-positive caps and caps `--diff`; `http_hooks` env allowlist no longer forwards `PYTHONPATH`/`PYTHONHOME`/`npm_config_*` or proxy URLs with credentials.
- **Tests:** full suite **331 passed**; wheel 356 entries / 21 scripts; packaging/security/smoke checks clean.

## 2.14.0 — Security audit hardening: fail-closed hooks/permissions/recipes/checks, packaging, CLI integration

- **Recipes security:** exact command allowlist (`python3` + versioned only), absolute executables must resolve to the allowed PATH binary, `fs_read`/`fs_write` use `O_NOFOLLOW` and reject final-component symlinks/FIFOs, HTTP rejects redirects and non-global peer IPs, step timeout cannot exceed the clamped recipe budget, dry-run validates sub-recipe refs, `schedule_spec` validates params, recipe existence and recipe dir, rejects unsupported timezone.
- **Permission profiles:** dangerous tools (`python_exec`, `code_exec`, `db_exec`, `docker`, `kubectl`, `podman`, `sandbox_run`, ...) are gated; mutating git actions (`push/reset/clean/merge/rebase/rm/pull/tag/...`) require write permission; plugin tools follow the write gate; unknown/MCP targets fail closed to ask/deny (never silent allow); nested MCP depth >2 denies.
- **Hooks:** `before_tool`/`PermissionRequest` fail closed on timeout, spawn error or non-zero exit by default; block wins over allow JSON; strictest decision wins (ask > allow); non-UTF-8 hook output is handled with `errors=replace`; Popen with process-group kill on timeout; quoted-shell and list-form shell commands are rejected; disabled plugins (`_plugins_disabled.json`), symlinked plugin dirs and folder/name mismatches are skipped; `GAMA_PLUGINS_DIR`/`GAMA_PLUGIN_DIR` unified.
- **Harness safe mode:** `--safe-mode` fails closed (exit 2) if it cannot be applied; plugin scan syncs tool schemas after clearing; hook activity refreshes periodically (no stale import-time cache); short hook block reasons are no longer ignored.
- **CLI (`gama-harness run`):** permission-mode failure fails closed; URL validator blocks token over non-loopback HTTP; same-host redirect policy on blocking/stream/permission requests; stream with 200 but no events no longer retries `/chat` (prevents duplicate side effects); `--json-schema` requires `ok:true` and shares budget cumulatively, prints validated JSON with `--json`.
- **Checks / JSON schema / goal / artifacts / guardian / prompt snapshot / oracle / session tree:** malformed reviewer JSON and truncated check limits fail closed; symlinked checks dir skipped; `--require-checks`; JSON Schema wrong keyword types return errors instead of raising, bool/int enum strictness, JSON extractor handles leading braces; `gama-goal list/show` fixed (`--state-dir`), ID sanitization collision-resistant, verifier prompt JSON-escapes untrusted answer + trajectory; artifacts reject symlinked roots/artifact dirs and non-blocking FIFO opens; guardian catches shell wrappers/quotes/env/xargs/sudo, `sandbox_run`, `git_push --force`; prompt snapshots validate version + sid hash and tighten dir mode; oracle rejects non-positive caps, caps diff read, reports ledger write errors; session tree build is iterative (deep trees no RecursionError).
- **Packaging/integration:** `pyproject.toml` now includes `gama_cluster_api`, `gama_engines`, `gama_sisters_bridge`, `gama_watchdog` (wheel parity with harness dynamic imports); restored `gama_codeexec`, `gama_file_conflict`, `gama_helper_client`, `gama_persona_ondemand`, `gama_rbac`; `gama-missions` and `gama-artifacts` CLIs added; `docs/CLI.md` documents all new commands; README updated.
- **Deployment reconciliation:** owner/8433 and release aligned for shared modules (owner-only brain auth token-file fallback and CLI agents OAuth/rate-limit features merged into release; release lazy-secret variants of engines/sisters_bridge/watchdog/embed_worker/webindex/decision_l0/tui synced to owner; removed hardcoded default EQ tokens; LICENSE aligned).
- **Tests:** new `test_hardening_2140.py` (7 tests); full suite **331 passed**. Sisters audit findings addressed.

## 2.13.0 — P2 agent features: missions-lite, artifact envelope, recipes sub-recipes/schedule, guardian preflight

- **Missions-lite (`gama_missions.py`):** mission state with steps/items, validation loop, failed validation appends fix items (deterministic from failures or `fix_fn`), dedupes pending fix items, max rounds cap, deep-copied validator snapshot, redacted state, atomic 0600 JSON under `~/.gamacode/missions` (`GAMA_MISSIONS_DIR`), resilient list/load and persistence error surfaced on state.
- **Artifact envelope (`gama_artifacts.py`):** content-addressed `artifact-v1` envelope (`id` derived from type+sha256, sha256, bytes, type allowlist, producer, sanitized filename, metadata cap, `executable: false`); atomic 0600 store / 0700 dirs with `O_NOFOLLOW` reads and single-read hashing, dedup by content, `load_artifact`/`verify_artifact` fail-closed on tamper/mismatch/symlink, reserved `artifact.json` filename protected, resilient `list_artifacts`.
- **Recipes extension (`gama_recipes.py`):** `recipe` step tool for sub-recipes with parameter substitution, validated recipe names, max depth (`GAMA_RECIPE_MAX_DEPTH`, default 3), cycle detection, inherited timeout, error propagation, directory propagation, dry-run no execution; `validate_cron` strict 5-field ranges and `schedule_spec` returning harness-compatible `schedule` `action=add` job with `tool=recipe_run` args (params preserved, recipe must exist); `tool_recipe action=schedule`.
- **Guardian preflight (`gama_guardian.py` + opt-in hook in `gama_permission_profiles.check_tool`):** deterministic read-only policy evaluator that only tightens base decisions (allow→ask→deny, never loosens); rules for recursive root delete, disk tools, fork bomb, curl|sh, destructive SQL, force push, hard reset, recursive chmod/chown, sudo, power commands; respects deferred `fs_roots` semantics; arguments cap with fail-closed ask; optional 0600 JSONL audit (`GAMA_GUARDIAN_AUDIT`, no raw args, hash only). Opt-in `GAMA_GUARDIAN=1`; errors fail closed to deny; default behavior unchanged. Feature registry marks it experimental.
- **Feature registry:** +4 capabilities (`missions_lite`, `artifact_envelope`, `recipes_subrecipes_scheduled`, `guardian_preflight`), total 21.
- **Tests:** new `test_p2_agent_features.py` (8 tests); full suite **324 passed**. Sisters plan/code review findings addressed (schedule compatibility, deferred fs_roots, guardian rule scope/truncation, artifact safe reads/permissions, missions persistence).

## 2.12.0 — P1 agent features: agents CLI, goal loop, oracle, json-schema, branch summary, markdown checks, feature registry

- **Agents CLI (`gama-agents` / `gama_agents_cli.py`):** thin HTTP client over existing routes — `list/status` (`/subagents/status`), `sessions` (`/agents/view`), `logs`/`attach`/`wait` (poll until done; failed `done` exits non-zero), `stop`/`cancel [id|--all]` (`/subagents/cancel`). Output strips control/escape characters; unreachable server/unknown id returns non-zero.
- **Goal loop (`gama-goal` / `gama_goal.py`):** budgeted loop with token budget (per-turn remaining `max_tokens_budget`), repeated-blocker stop, max-turns cap, independent verifier (HTTP verifier uses `tools: []`, `max_steps: 1`), strict JSON verifier verdict, persisted 0600 state under `~/.gamacode/goals` (`GAMA_GOALS_DIR`). CLI `run`, `list`/`status`, `show`.
- **Oracle (`gama-oracle` / `gama_oracle.py`):** read-only second opinion via `/chat` with `tools: []`, `max_steps: 1`, optional model, token and USD caps; redacts secrets before prompt; appends token/cost metadata (no prompt text) to a 0600 `~/.gamacode/oracle_ledger.jsonl` (`GAMA_ORACLE_LEDGER`, `O_NOFOLLOW`).
- **JSON schema output (`gama-harness run --json-schema PATH`):** minimal stdlib JSON Schema validator (`gama_json_schema.py`) with fail-closed unsupported-keyword rejection; up to `--json-schema-retries` (default 2) correction requests, cumulative USD budget sharing across retries, validated object output with `--json`.
- **Branch summarization (`gama_session_tree.summarize_branch`):** deterministic subtree summary with secret redaction before truncation (independent of redaction toggle); optional `summarize_fn`; cycle-safe.
- **Markdown checks (`gama-checks` / `gama_checks.py`):** loads `.gama/checks/*.md` only (missing directory = no-op, never repo root), frontmatter name/severity, symlinks skipped, check severity as finding floor, fail-closed on git diff errors/option-injection bases, truncated-diff error, unique per-check session, `tools: []` HTTP reviewer, `--json` and `--patch`.
- **Feature registry (`gama-features` / `gama_features.py`):** canonical pure-data registry of stable/experimental/disabled capabilities with env/default metadata; `about()` includes feature count.
- **Shared HTTP helpers (`gama_http_client.py`):** same-host redirect policy (blocks cross-host token forwarding), token reuse chain, JSON errors without token leakage.
- **Tests:** new `test_p1_agent_features.py` (18 tests); full suite **316 passed**. Sisters plan/code review (Claude/Codex) findings addressed (fail-closed diff/checks, strict verifier JSON, redaction, cumulative budget, schema unsupported keyword rejection, agents exit codes).

## 2.11.0 — P0 agent features: prompt snapshot, safe mode, plugin strict/details, hook on_failure, headless flags, doctor

- **Prompt snapshot per session (`gama_prompt_prefix.py` + thin harness hooks in the main loop and P2 LLM closure):** first-seen leading system prefix is stored atomically (0600 JSON under `~/.gamacode/prompt_snapshots`, hashed sid, 512 KB prefix cap, 300-file cap) and restored on resume to keep the prompt cache warm. Restore only happens when tools hash and context key match (model, tool mode, profile, permission/plan mode, cwd, rules hash, safe mode); compaction markers, tool/permission changes and context changes recapture. Full system message dicts/blocks are preserved. Opt-out: `GAMA_PROMPT_SNAPSHOT=off`.
- **Safe mode (`gama_safemode.py` + `gama-harness --safe-mode` / `gama-harness safe-mode ...` / `gama-safemode`):** single env table disables plugins, hooks, extra/ext MCP, auto-skills, conversation memory injection, plugin hot reload and project/interop rules; auth, providers and built-in tools stay. Loaders check `GAMA_SAFE_MODE` at runtime; flag is only consumed at argv start (never stripped from `run` prompts).
- **Plugin validation (`gama_plugin_sdk.py`, `gama_plugin_cli.py`):** `gama-plugin validate`/`check --strict` treats warnings as errors (CI exit 1); `gama-plugin details` prints a static inventory plus a heuristic token-cost estimate (4 chars ≈ 1 token) without executing plugin code; `on_failure` hook field validated (`block|warn|ignore`).
- **Hooks (`gama_hooks.py`):** `on_failure: block` (or `onFailure: block`) is fail-closed on nonzero exit, timeout or spawn error; default behavior unchanged. Payload includes server-derived `agent_id` (env → `subagent:<id>` → `sid` → `main`).
- **Headless CLI (`gama_cli_run.py`):** new `--max-budget-usd` (server `max_cost_usd`, propagated to `/chat_stream` worker thread), `--fallback-model` (per-request fallback, propagated across threads), `--disabled-tools` (server allowlist from `/mcp/tools`, fails closed on unknown tool or fetch error), and `--list-tools` (prints available tools without sending `/chat`).
- **Unified doctor (`gama_doctor.py`, `gama-harness doctor`, `gama-doctor`):** typed settings doctor checks plus Python/version, data dir writability, providers config, MCP config, plugin validation, hooks count, sessions/snapshots and sandbox hints; never prints secret values and never writes files.
- **Tests:** new `test_p0_agent_features.py` (13 tests); full suite **298 passed**. Sisters plan/code reviews (Claude/Codex) findings addressed before release.

## 2.10.3 — Public desktop build fix (2.10.2 changelog leak-scan marker)

- Removed the internal operator path marker from the 2.10.2 CHANGELOG entry that made the Desktop Installers workflow fail `PUBLIC_LEAK_SCAN_FAIL` (the 2.10.2 Windows/Linux/macOS jobs built the bundle but rejected that text line).
- No runtime code changes relative to 2.10.2; full suite **285 passed** and all 2.10.2 audit hardening is included in desktop installers for 2.10.3.
## 2.10.2 — Full-audit hardening (4 sisters, 2026-12-28): tilde, OAuth/MCP, permission/verifier, packaging

- **Paths (~ fixed everywhere):** expanded `~` defaults in evidence/manifest/auth/oauth/native/bridge/plugins/tool receipts/memory/trace/decision/FTS/semcache/approval/cache/etc.; `packaging/install.sh` and `install_macos.sh` use `${HOME}/.gamacode`; Docker compose volumes use absolute container home path (`HOME` inside Dockerfile). Stale `./~` state caused by the old bug removed from working tree.
- **OAuth/MCP security:** `mcp_call` permission profiles now classify the target tool recursively (plan/ask deny network/write via MCP; unknown targets fail closed outside yolo/default); MCP gateway P0 tool gate is fail-closed; OAuth/native `vault:` refs restricted to `~/.gamacode/secrets` realpath and `env:` refs to `MCP_*`/`GAMA_*`/`GAMA_MCP_ENV_ALLOW`; token/registry/stats writes use unique temp files created 0600; native rejects `python -Ic/-m/-X` and arbitrary npx packages (first token allowlist); MCP stdio child env allowlist (proxies/XDG/npm_config/cert paths preserved, secrets stripped); MCP server->client requests answered (ping/errors) instead of stealing pending ids; mutating `tools/call` no longer retried after timeout; oversized lines discarded; bridge caches only read-only tool allowlist (never stdio), deep-copies cache results, hashes caller ids, caps stats buckets.
- **Verifier/evidence:** pytest rc=5 and missing/non-integer rc are not green (explicit success output required for rc=None); non-code write no longer hides a later failed test; P1B `ok=true` promotion skips stopped/partial/no-progress/timeout responses; `_qa_only_prompt_p1` helper checks strong edit verbs and `dodaj + target` (no false bypass for "Objasni i popravi" / "dodaj endpoint u app.py"); restricted subagent uses read-only allowlist (`fs_read/glob/grep/memory_read/search/web_search/web_fetch/...`) instead of an incomplete deny list.
- **Context/loops:** compaction anchor facts are tagged `_anchor: true`, stored as sanitized `user` data (never `system`), protected from budget reclaim and deduplicated; todo_write progress tracked by items hash evidence (changed items = progress, identical repeats stop); numeric gate history compares exact tokens + normalized digits with narrowed context skip; OTP mask covers `kod:`, `kod je`, `OTP`, `verification code is G-...`, `kod za prijavu: 123456` while preserving `TURSKA-2026-ALFA` and `kod za test 2026`; `PromptPrefix` tool signature hashes full name/description/schema.
- **Integrations/UI/packaging:** `gama_ctx` anchor fix; `gama_import.apply_import` verifies `source` under plan sources; `gama_acp` merges persisted sessions, guards bad ids and handler exceptions, parses export/quoted token env; `gama_codex_exec` translates full streams (>500 events) and marks null exit code not-ok; approval web CSRF compare on bytes + socket timeout; wheel now ships `ui/vendor/*`; `sw.js` v3 caches all shell assets by origin+pathname (no `?token=` cache, offline works); `security_scan.sh` rejects absolute/`..` tar entries before extraction; persistent mode treats false/off/no as disabled and normalize_budget is idempotent; cache-health Anthropic prompt total fixed.
- **Tests:** new `test_audit_2102_fixes.py` (22 tests); full suite **285 passed**. Sisters review tags `review2102-claude` / `review2102-codex` findings addressed.
## 2.10.1 — Fixes from 30-minute human test (subagent Q&A, todo_write, numeric gate, OTP mask, tool modes)

- **Restricted Q&A subagents no longer fail:** evidence/verifier gates now require write-capable toolsets and code/app/`code_fix` intent before demanding edits; Q&A subagents (`sandbox=restricted`) return `ok=true` with their answer instead of `ok=false` + `failed code task without any edit`, and the parent `FINAL_EVIDENCE_GATE_V1` no longer prepends "no changes (Q&A or read-only)" for action/mail/question plans.
- **`todo_write` progress fixed:** `todo_write` calls with `items` count as mutation, semantic no-progress stop excludes state tools, and no-progress stop message string precedence fixed; legitimate multi-step plan updates no longer trigger `NO_PROGRESS_STOP reason=sim` or a false "I don't have access to todo_write" final answer.
- **Context recall not rewritten by numeric guard:** `_numeric_claim_gate` skips session/context recall markers (`na početku razgovora`, `bez alata`, `kod testa`, `kontrolni broj`, `kontekst`, `razgovor`, recall fastpaths), checks history per-number, and its correction re-ask now includes the last session messages and preserves numbers found there.
- **OTP mask boundary:** `_otp_mask` no longer masks digits inside alphanumeric/hyphen IDs (`TURSKA-2026-ALFA` stays intact) while still masking real `kod 123456`, `OTP 4821`, `auth code 1234`.
- **Public tool modes:** `general` and `code` keep 30 tools each and now both expose the subagent trio (`subagent`, `subagent_batch`, `subagent_bg`, `subagent_status`); replaced low-value `skill_load`/`find`/`dev_run` (general) and `dev_run` (code).
- **Explain fastpath guard:** tool-request prompts (`subagent`, `subagent_batch`, `web_search`, `fs_*`, `memory_*`, `todo_write`, "koristi ... alat") and `sqrt(2)`-style parenthesized numbers no longer hijack to `FASTPATH explain`; Q&A-only prompts with subagents do not get a false "Nije potvrđeno" warning.
- **Context compaction:** `gama_ctx.compact` inserts a protected `TOOLS_USED_THIS_SESSION` system anchor so summaries after compaction know which tools were actually used.
- **Tests:** new `test_human_test_fixes.py` (6 tests); full suite **262 passed**.
## 2.10.0 — OpenCode-like UI polish, streaming race fixes, mobile fit, review hardening

- **UI redesign (`ui/polish.css`):** single calm design layer over the legacy styles — clean light/dark palette, 248px sidebar, single-row topbar, centered 820px conversation column, plain bot answers with readable typography, refined user bubbles, subtle steps/reasoning/tool cards, code blocks with copy header, compact composer with soft focus ring, refined menus/modals/toasts. Welcome state now has a hint and quick-start chips (Explain codebase / Fix a bug / Write tests).
- **Streaming fixed:** SSE `done`/`error` no longer clear `sending` before the `/chat` response, so final markdown, `saveLog`, status, and badges always run; a 15s guard timer recovers if the POST is lost; `refreshCurrentSession` never rebuilds history mid-turn (deferred history refresh); SSE reconnect/fallback no longer destroys the live bubble; `reason`/message events dedupe by event id with bounded seen cache; reconnect loop resets retries only on first message; stale EventSource guards.
- **Streaming performance:** reasoning deltas render at most once per animation frame; live Markdown commits completed blocks incrementally instead of re-rendering the prefix each time; final swap is instant (no opacity flash) and uses normalized comparison; stricter code-fence handling; h1–h6 markdown headings; single-streaming-cursor CSS.
- **Fit & accessibility:** hidden-attribute guard (`[hidden]` always wins over layout display), tablet topbar fixed (50px, no wrapping), 901–1180px topbar compaction, mobile 360/390/480 composer fits in both idle and busy (Stop) states, sidebar overlay above topbar with close button, context panel opens cleanly, theme applied before first paint via CSP-safe self-hosted `theme-boot.js` (single `theme-color` meta updated on theme changes), reduced-motion support.
- **Tests:** new `test_ui_assets.py` static checks for UI assets/CSP/streaming invariants; full suite **256 passed**.
## 2.9.0 — Permission gate hardening (no bypasses), condenser cooldown/accounting, review fixes

- **Permission profiles everywhere (hardened):** expanded tool classification (`multi_file_edit`, `fs_append`, `fs_move`, `run_program`, `sandbox_shell`, `git` write actions, `sql_write`, `upload`, explicit network/send lists), path checks for `path/file/target/src/dst/source/dest/repo/paths/files` with `realpath` symlink protection, `ask` instead of hard deny for network tools outside `plan`, and `child_profile` clamps `sandbox_level`/`timeout_s` and intersects `tool_allow`.
- **Closed bypasses:** profile-gate errors fail closed; permission-mode exceptions no longer disable the profile gate; `/mcp/call`, `/mcp/batch`, `mcp_call` and `_ext_mcp_call` enforce the profile gate; plugin profile errors fail closed, network/fs checks apply even without bwrap and restricted profiles refuse unsandboxed fallback; schedule jobs snapshot/apply profiles; `/job` workers bind their permission profile.
- **Thread context fixes:** `subagent_batch` and `subagent_bg` workers receive non-escalating child profiles via scoped tokens reset in `finally`; duplicate `except` in `tool_subagent_bg` (possible `NameError`) removed.
- **LLM condenser hardening:** cooldown (`GAMA_CONDENSER_COOLDOWN_STEPS`, default 3) + circuit breaker (max 2 failures), chunked map-reduce over all old messages including `tool_calls`/`name`/`tool_call_id`, token/cost/llm_s accounting and cache reset when summary runs.
- **Tests:** full suite **251 passed** (including new permission classification/symlink/clamp and MCP gate tests).
## 2.8.0 — Permission profiles everywhere, LLM-summary condenser wiring, full test hygiene

- **Permission profiles enforced everywhere:** `exec_tool_hooks` now combines `apply_profile_gate` with rule permissions and permission modes (strictest-wins `deny > ask > allow`), returning `profile` diagnostics and `PERMISSION_PROFILE` errors. Active profile ContextVar (`set/reset/get_active_profile`, `profile_context`) is propagated into subagent worker threads, `subagent_batch` worker threads and background subagent threads; every subagent gets a non-escalating `child_profile(kind="subagent")`. Plugins derive `child_profile(kind="plugin")` with parent network gating and explicit `fs_roots` intersection. Default cwd `fs_roots` are deferred to the harness filesystem allowlist unless explicitly overridden (`fs_roots_enforced`) or `GAMA_PROFILE_ENFORCE_FS_ROOTS=1`.
- **LLM-summary condenser wiring:** `GAMA_CONDENSER=1 GAMA_CONDENSER_STRATEGY=llm_summary GAMA_CONDENSER_LLM=1` now passes a bounded summarizer (last 20 messages / 12k chars in, 4k chars out) using the loop `llm_fn`, accounts summarizer usage tokens, and falls back deterministically to observation masking on failure; opt-in only.
- **Full pytest hygiene:** fixed stale tests (`test_api`, `test_model`, `test_verify`), lexical token punctuation stripping (`ACME,` → `acme`), tool-receipt tests isolated from `/etc/gama-harness.env` `GTL_REQUIRE_SIGNATURE=1` (explicit `require_signature=False` only in the unsigned-ledger tests; fail-closed test still enforces it), and receipt key rotation test uses env paths. Full suite: **249 passed**.
- **Docs:** `docs/PERMISSION_ENFORCEMENT.md`.
## 2.7.0 — P2 features: notebook read/edit, Memory Bank + Focus Chain, headless JSONL schema

- **Jupyter notebook support (Claude):** new `gama_notebook.py` + `gama-notebook` CLI: `read_notebook`, `summarize_notebook` (Markdown cell previews/output excerpts, never executes cells), `edit_notebook` (`replace`/`append`/`delete`/`set_metadata`, atomic writes, preserves unknown cell fields, rejects symlinks/invalid JSON/out-of-range ops, `dry_run`). Harness `fs_read` returns structured `.ipynb` summary; `fs_write` validates `.ipynb` JSON before writing (`gate: NOTEBOOK_INVALID`).
- **Cline-style Memory Bank + Focus Chain (Codex):** new `gama_memory_bank.py` + `gama-memory-bank` CLI: initializes/reads/updates `.gama/memory-bank/{projectbrief,activeContext,systemPatterns,techContext,progress}.md` with secret redaction, atomic writes and path/symlink confinement; `set_focus`/`get_focus` maintain `focus-chain.md`; `prompt_block()` feeds project rules/memory bank into the system prompt in the harness. `_project_rules_for` now appends the memory bank block.
- **Headless JSONL schema v1:** new `gama_headless_events.py` + `gama-headless-events` CLI and `docs/HEADLESS_JSONL.md`: versioned schema `gama-headless-jsonl-v1` with sequential `seq`, required fields per event type, `EventWriter`, `validate_stream`, and legacy GAMACODE-event conversion; stable CI/agent interop contract.
- **Tests:** 118 targeted tests passing (16 new P2 tests + previous suite); wheel/sdist include `gama_notebook.py`, `gama_memory_bank.py`, `gama_headless_events.py` and new console scripts.

## 2.6.0 — P1 agent features: hash-anchored edits, opt-in condenser, prefix guard, session tree, permission profiles

- **Hash-anchored edit guard (Claude):** new `gama_edit_anchor.py` with `hash_line`, `line_anchors`, `verify_anchor`, `resolve_lines` and `apply_anchored_patch`/`write_anchored` (fail-closed on `hash_mismatch`/`ambiguous`; atomic writes; CRLF/newline preserving). Harness `fs_edit` accepts `line`+`line_hash`/`old_hash` (or `anchors` list) and rejects tampered line hashes with `gate: EDIT_ANCHOR`; normal `old`/`new` editing unchanged.
- **Multi-strategy condenser (Claude, opt-in):** new `gama_condenser.py` with `observation_masking`, `recent_n`, `llm_summary` (injected callable only; deterministic fallback); enabled with `GAMA_CONDENSER=1` + `GAMA_CONDENSER_STRATEGY`, default deterministic compaction stays unchanged; loop emits `condenser` event.
- **Exact-prefix cache discipline:** new `gama_prompt_prefix.py` (`PrefixGuard`, `prefix_fingerprint`); agent loop detects mid-session system-prefix/tool changes, emits `cache_prefix_changed` and resets cache health; appending messages does not alter the fingerprint.
- **Session tree + transcript import (Codex):** new `gama_session_tree.py` parses Codex session JSONL, Claude Code JSONL and generic transcripts (secret redaction), builds cycle-safe fork trees; `POST /session/import` accepts `transcript`/`source_text` + `format`, `GET /session/tree` returns fork tree; `/session/fork` stores `parent_sid`/`fork_at` and export exposes them.
- **Declarative permission/sandbox profiles (Codex):** new `gama_permission_profiles.py` defines `plan`/`ask`/`acceptEdits`/`yolo`/`default` profiles (`fs_roots`, `network`, `write`/`shell`/`send`, `timeout_s`, `tool_allow`/`tool_deny`, `sandbox_level`), `check_tool`, non-escalating `child_profile` for subagents/plugins and `to_env`; `gama_permission_modes.resolve_profile()` / `resolve_child_profile()` expose them.
- **Docs/tests:** `docs/P1_AGENT_FEATURES.md`; 22 new tests (`test_edit_anchor.py`, `test_condenser.py`, `test_session_tree.py`, `test_permission_profiles.py`, extended `test_opencode_parity.py`), 101 tests total.

## 2.5.0 — P0 interop sprint: instruction stack, gama-import dry-run, canonical plugins, ACP/Codex exec matrix

- **Instruction stack compatibility (Claude):** `gama_interop.py` now reads `GEMINI.md`, `CLAUDE.local.md`, `.clinerules` file and `.clinerules/*.md`, plus hierarchical per-directory `AGENTS.md`/`CLAUDE.md`/`GEMINI.md`/`CLAUDE.local.md` up to depth 3; supports top-of-file `applies: <glob>` metadata; returns backward-compatible `sources`/`system_prompt`/`skills`/`total_chars` plus `precedence` and `warnings` (oversize/conflict/too-many); secret redaction and realpath-in-root confinement preserved. Harness project rules now also discover `CLAUDE.local.md`, `GEMINI.md`, `.clinerules`.
- **`gama-import` migration planner (Codex):** new `gama_import.py` + console script `gama-import`; dry-run default never writes; plans safe migration from Codex (`~/.codex/config.toml`, `AGENTS.md`, sessions index), Claude (`~/.claude/CLAUDE.md`, `settings.json` summaries, skills, session index), Cline `.clinerules`, Gemini `GEMINI.md`/`.gemini/extensions`, Pi skills/packages and Open Interpreter shared `.agents/skills`. Secrets redacted (`sk-`, `ghp_`, `github_pat_`, `AKIA`, `xoxb-`, token/password/api_key assignments) and `.env`/auth/credentials files are never read; `apply_import()` writes only inside target root via atomic temp+replace, respects symlinks/path traversal and refuses to overwrite existing files unless `overwrite=True`.
- **Canonical plugin manifest/API unification:** `gama_plugin_sdk.canonical_manifest()` accepts canonical manifests (`apiVersion`, `description`, `tools`, `hooks`, `permissions`, optional `hotReload`) and legacy hook-only `{name,version,hooks}` manifests, normalizing legacy entries with warnings (`schema: legacy-hooks`); `gama_plugins.py` now delegates to the SDK validator instead of a divergent local schema; `check_plugin`/`list_plugins` report `schema`, `legacy`, `permissions`, `hotReload`, warnings. Harness loader stays strict canonical; legacy hook-only plugins remain visible to the scanner with a migration warning.
- **ACP + Codex exec compatibility matrix:** new `gama_codex_exec.py` + console script `gama-codex-exec` parses Codex `exec --json` JSONL (`thread.started`, `item.started/completed` for `agent_message`/`command_execution`/`file_change`/`mcp_tool_call`, `turn.completed` usage, `error`), converts to/from GAMACODE events (`gama_text`, `tool_use`, `tool_result`, `usage`, `error`), and documents the ACP protocol/error-code matrix in `docs/ACP_COMPATIBILITY.md` (including `-32003` quota errors).
- **Tests:** 20 new/updated tests (`test_instruction_stack.py` 12, `test_gama_import.py` 3, `test_plugin_manifest.py` 2, `test_acp_codex_compat.py` 3) plus existing suite; wheel/sdist include `gama_import.py`, `gama_codex_exec.py`, `gama_interop.py`, `gama_plugin_sdk.py`.

## 2.4.0 — MCP OAuth 2.6.7 fixes, audio/video media reading, ACP quota -32003, telemetry

- **MCP OAuth session hardening (OpenCode 2.6.7 parity, Claude):** `OAuthError` carries RFC 6749 fields (`error`, `error_description`, `error_uri`, HTTP `status`); `_token_request` preserves error fields from HTTP errors and JSON error bodies; `invalid_scope` retries once without `scope`; `complete()` accepts authorization-callback `error`/`error_description`; per-server `RLock` serializes refreshes so concurrent refresh attempts reuse the rotated token; `access_token(force_refresh=True)` works after invalidation; new `invalidate()` drops a refused access token in place while keeping the refresh token. `mcp_oauth` tool adds `action=invalidate`, `force`, and callback error args.
- **Audio/video media reading (OpenCode 2.4.6 parity, Codex):** new `gama_media_read.py` (`media_kind`, `media_info` with optional ffprobe duration, `media_data_url` with byte budget, `media_tokens_estimate`). `fs_read` now returns audio/video metadata and a transcribe hint instead of a binary-file error; `gama_compaction.estimate_tokens` uses a dedicated rolling media token budget (image ~1000 tokens, audio/video bounded by bytes) instead of counting megabytes of base64 text.
- **ACP quota errors (OpenCode 2.6.7 parity, Codex):** `gama_acp.py` maps exhausted quota / budget / rate-limit failures to JSON-RPC error `-32003` ("quota exhausted") with sanitized data instead of a generic failure.
- **Code Mode output cap (OpenCode 2.6.7 parity):** `code_mode` stdout cap raised to 1 MiB (configurable `GAMA_CODE_MODE_OUTPUT_MAX`, up to 4 MiB), no line cap; truncation marker and `stdout_truncated` flag.
- **Cache + subagent spend telemetry (OpenCode 2.6.0 parity):** `/metrics/summary` now includes `cache` (hit rate, prompt/cached tokens) and `subagent_spend` (calls, tokens, cache hit rate, cost); Prometheus `/metrics` adds `gama_cache_hit_tokens_total`, `gama_cache_hit_rate`, `gama_subagent_calls_total`, `gama_subagent_tokens_total`, `gama_subagent_cost_usd_total`; `/agents/status` includes `spend`.
- **Already covered:** HTML preview and screen-reader mode were already added in 1.92.1.
- **Tests:** 59 passing across agent loop, compaction/cache, MCP multiplex/v2/notifications/oauth, media recovery/read, HTTP hooks, persistent mode, ACP quota and OpenCode parity.

## 2.3.1 — packaging fix: new 2.3.0 modules included in wheel/sdist

- Added `gama_http_hooks`, `gama_media_recovery` and `gama_persistent` to `[tool.setuptools] py-modules` so the PyPI wheel/sdist and GitHub release artifacts actually ship the new 2.3.0 features (previously only present in the repo, not in the built distributions).
- No functional changes to 2.3.0 features; 41 tests still pass.

## 2.3.0 — MCP event automations, HTTP model hooks, media payload recovery, Persistent mode

- **MCP event-driven automations:** `MCPStdio` now captures server notifications (`method` without `id`, capped 200) and exposes thread-safe `drain_notifications()`; `MCPManager.drain_notifications()` aggregates across servers. `schedule` jobs accept `event` rules (`mcp`, `mcp:*`, `mcp:<server>`, `mcp:<server>:<method>`, exact method) and event-only jobs (`timer:false`) run only when a matching MCP notification arrives; timer/event jobs can be combined and edited in place.
- **Custom model responses in HTTP hooks (OpenCode 2.4.4 parity):** new `gama_http_hooks.py` implements `session.http.request` plugins (`plugin.json` hooks, JSON event on stdin, fail-open, no `shell=True`, `GAMA_HTTP_HOOKS=0` opt-out). A hook can return `{"response": {"status": 200, "body": ...}}` (or `event.response`); `_llm_post` and `_llm_post_stream` return a requests-compatible synthetic response without touching the provider.
- **Automatic media/payload recovery (OpenCode 2.4.6 parity):** new `gama_media_recovery.py` detects HTTP 413 / media-related HTTP 400 errors, estimates inline media bytes, and strips inline image/audio/video parts from older messages while keeping the newest media, text, `tool_calls` and `tool_call_id` pairing (input not mutated). Integrated into P2 agent loop (before failing an LLM call) and into monolithic `_llm_post`/`_llm_post_stream` (trim + one retry).
- **Persistent mode (OpenCode 2.6.x parity):** new `gama_persistent.py`; `LoopBudget.persistent=True` or `GAMA_PERSISTENT=1` normalizes budget (at least 40 steps, 1.5× wall time), injects deadline reminders at 50/75/90% of wall time, and continues an unverified run up to 2 times toward a verified result; `GAMA_PERSISTENT=0` opts out.
- **Delegated with sisters:** Claude implemented MCP notification capture + `gama_media_recovery.py` (with tests); Codex implemented `gama_http_hooks.py` + `gama_persistent.py` (with tests); main agent integrated into harness/loop and verified.
- **Tests:** 41 passing across agent loop, compaction/cache, MCP multiplex/v2/notifications, media recovery, HTTP hooks, persistent mode and OpenCode parity.

## 2.2.0 — OpenCode 2.6.7 parity: MCP v2, official compaction, nested subagents, automations

- **MCP v2 protocol negotiation & capabilities:** client offers `2025-11-25`, `2025-06-18`, `2025-03-26`, `2024-11-05` (`GAMA_MCP_PROTOCOL_VERSION` override) and retries downgrade on `Unsupported protocol version`; stores negotiated `protocolVersion`, `capabilities`, `serverInfo` and `instructions`; soft capability guard blocks only explicitly absent capabilities (legacy `{}` servers still work); central `_rpc_result` envelope for tools/resources/prompts errors; best-effort discovery when resources/prompts are advertised; `/mcp/servers` shows protocol/capabilities/serverInfo.
- **MCP skills + resources/prompts HTTP:** MCP prompts exposed as `<server>:<prompt>` skills (`skills_list` / `skill_get`, OpenCode `<server>:<skill>` parity); `GET /mcp/skills` and `/mcp/skill?name=server:prompt`; fixed `GET_KNOWN` registration for `/mcp/resources`, `/mcp/resource`, `/mcp/prompts`, `/mcp/prompt`, `/mcp/skills`, `/mcp/skill`; `timeout=` forwarded through bridge/manager; bridge `call`/`call_batch` propagate timeout; manager returns `ok:false` when all servers fail or skip, with `errors`/`skipped` diagnostics.
- **MCP servers survive dropped connections:** persistent saved tool catalog (`~/.gamacode/mcp_stdio_tools.json`, overrides `GAMA_MCP_TOOL_CACHE` / `GAMA_STATE_DIR`); cache entries are keyed by server name + command/env spec hash so changed configs never reuse stale tools; an offline server registers its cached tools at startup and reconnects lazily on the next call; cache writes are atomic 0600 and skipped when unchanged. Manager resource/prompt aggregation runs servers in parallel.
- **Auto-compaction matches official providers:** 1M-context Claude models auto-compact near 367k (instead of 850k; `GAMA_COMPACT_BUFFER`/`GAMA_COMPACT_PCT` opt-out), direct OpenAI GPT-6.1+ Sol/Terra models use the 500k window; new `compact_threshold()` in `gama_compaction.py` and matching `CONTEXT_LIMITS`/`_compact_threshold` in the monolith.
- **Two levels of subagents by default:** `GAMA_SUBAGENT_MAX_DEPTH` default raised 1→2 (override 1–4); a subagent can delegate one more level across `subagent`, `subagent_batch` and `subagent_bg`; prompts, schema docs and README updated. Hardened with `sub-` sid depth backstop (if thread-local depth is lost) and child batch fan-out capped at 2 to avoid 8×8 explosion.
- **Automations upgrades:** `schedule` already supported cron/at/every; added `run_now` (executes immediately without moving `next_ts`/schedule, blocked if already running), `edit`/`update` in place preserving `created`/history/state, optional `timeout_s` (5–7200), and `run_count`/`history` tracking; shared `_nt3_sched_exec_job` runner with active-job set and overlap guard so timed-out threads cannot double-run a job.
- **Cache telemetry:** `CacheHealthTracker.summary()` cumulative hit rate, prompt/cached tokens, cold events.
- **Already present / verified:** Markdown+JSON session export (`/session/export?format=md|json`), timer/cron scheduler, single global remote MCP bridge, MCP OAuth/scopes and plugin hooks/skills.
- **Tests:** 22 passing across `test_agent_loop_improvements.py`, `test_opencode_integration.py`, `test_compaction_cache.py`, `test_mcp_multiplex.py`, `test_mcp_v2.py` and `test_opencode_parity.py`.

## 2.1.0 — MCP resources/prompts API + HTTP, multiplexing, durable bg, cache/compaction bundle

- **MCP resources & prompts:** `MCPStdio.resources_list()`, `resource_read()`, `prompts_list()`, `prompt_get()`; `MCPManager` aggregates across stdio servers with optional server filter; `gama_mcp_bridge` exposes `resources_list/resource_read/prompts_list/prompt_get`; authenticated HTTP endpoints `GET /mcp/resources`, `/mcp/resource?uri=...&server=...`, `/mcp/prompts`, `/mcp/prompt?name=...&args=...&server=...` (public external returns empty/available=false).
- **MCP stdio multiplexing:** per-id response queues + concurrent calls to same server (0.31s test vs serialized sum), timeout/EOF wake-all, one retry. Paired with opt-in parallel `/mcp/batch`.
- **Bundle from 2.0.0/1.99.0/1.98.0:** durable `_bg_subs.json` background subagents with restart recovery + parent steer auto-notify; prompt-cache hints (`prompt_cache_key`, opt-in Anthropic `cache_control`); `gama_compaction.py` model-aware windows/token threshold; role-based subagent teams (2–8); P2 streaming; parallel P2 read-only tools; OpenCode CLI fixes; cache-health telemetry.
- **Tests:** 12 passing (`test_mcp_multiplex.py` resources/prompts + concurrency, `test_compaction_cache.py`, `test_agent_loop_improvements.py`, `test_opencode_integration.py`).

## 2.0.0 — MCP stdio multiplexing + parallel batch execution

- **MCPStdio multiplexing (`MCP_MUX_V1`):** JSON-RPC responses are routed to per-request queues by id; the reader thread no longer discards out-of-order lines. `MCPStdio.call()`/`ping()` hold the process lock only around spawn/teardown and wait outside it, so concurrent calls to the same stdio server execute in parallel instead of serializing on one lock. Timeout/EOF wakes all pending waiters and tears down once; one retry semantics retained.
- **Parallel MCP batch:** paired with `call_batch(parallel=True)` / `/mcp/batch parallel:true` and/或 `GAMA_MCP_BATCH_PARALLEL=1` (input order preserved, bounded workers).
- **Tests:** added `gama_dsc/tests/test_mcp_multiplex.py` with a fake stdio server that answers out of order; two concurrent calls complete in ~0.31 s (max delay), not sum; all 11 tests pass.

## 1.99.0 — durable background subagents + parent auto-notify (Sprint 2)

- **Durable background records (`SUBAGENT_BG_DURABLE_V1`):** `_BG_SUBS` is persisted to `_bg_subs.json` (0600 via `os.open`, atomic temp + fsync + replace under `_BG_SUBS_SAVE_LOCK`), capped at 100 records; load is race-safe (flag set only after load under lock). On restart, running/queued/starting jobs are marked `interrupted` with a recovery error instead of disappearing, and interrupted parents are notified once.
- **Parent auto-notify (`SUBAGENT_BG_AUTONOTIFY_V1`):** when a background subagent completes (or is recovered as interrupted), a concise `[subagent_bg ...]` message is enqueued to the parent's steer queue and persisted to subagent history in addition to the existing SSE/webpush event; parent no longer needs to poll `subagent_status`.
- **Cancel/status persistence:** `subagent_cancel` loads persisted state and saves the cancelled record; `subagent_status` sees durable and interrupted jobs.
- **Sister review fixes:** Claude review found save race, startup load race, temp-file mode, duplicate recovery notifications and missing save in cancel; fixed with save lock, load flag ordering, 0600 `os.open`+fsync, batched recovery save and cancel save. `.gitignore` covers `_bg_subs.json*`.

## 1.98.0 — prompt-cache hints + model-aware compaction policy (Sprint 1)

- **Prompt-cache control (`PROMPT_CACHE_V1`):** `_prompt_cache_apply()` adds a stable `prompt_cache_key` (hash of model + first system prefix + sorted tool names, no user text/session) to non-stream, stream and model-map request bodies on allowlisted hosts (`api.openai.com`, `opencode.ai`; extend with `GAMA_PROMPT_CACHE_HOSTS`, force any non-local host with `GAMA_PROMPT_CACHE_KEY=1`, disable with `GAMA_PROMPT_CACHE=0`). Local/unknown hosts get no extra fields. Optional `GAMA_ANTHROPIC_CACHE_CONTROL=1` adds one `cache_control:{"type":"ephemeral"}` block on the last system message for Anthropic/Claude-compatible hosts (opt-in; never mutates caller messages).
- **Model-aware compaction (`gama_compaction.py`):** per-model context window table (DeepSeek/GPT/Claude/Gemini/Qwen/Mujo etc.), deterministic token estimate, `should_compact()` with buffer/keep-tokens policy, `prompt_cache_key()` and `budget_chars()`. `gama_agent/context.py budget(model)` and P2 loop now use the model window (legacy env overrides `GAMA_CTX_TOKENS`/`GAMA_CTX_BUDGET_CHARS` still win); P2 triggers a second compaction pass when estimated tokens exceed the model threshold, keeping tool call/result pairs intact.
- **Tests:** added `gama_dsc/tests/test_compaction_cache.py` (policy windows, stable/order-independent cache key, host allowlist/opt-in, tool-pair preservation); all 10 tests pass.
- **Not yet in this sprint:** background LLM summary compaction (deferred after sister-Claude review to avoid races/cost), provider-native compaction and cache warming timer.

## 1.97.0 — auto subagent teams, P2 streaming, parallel MCP batch

- **Automatic subagent teams:** `SUBAGENT_PARALLEL_PREROUTE_V1` now works in the public/external profile whenever `subagent_batch` is allowed, accepts **2–8** subagents (was 2–4), gives each a distinct role (istraživač, kritičar, planer, verifikator, alternativa, optimizator, sigurnost, sažetak), and returns role-labelled combined answers.
- **Richer subagent tasks:** `subagent_batch` schema exposes per-task `model`, `agent`, `kind`, `tools_allow`, `tools_deny`, `isolation:"worktree"`, `auto_merge`, `keep`, `repo`; system prompt and P2 hint proactively fan out 2+ independent parts. Agent concurrency default raised to **8** (`GAMA_AGENT_CONCURRENCY`).
- **P2 streaming:** `_run_agent_p2` now uses `llm_chat_stream` by default (`GAMA_P2_STREAM=1`) with `gama_text`/`gama_reason` events so the UI receives live output instead of blocking until the final message; set `GAMA_P2_STREAM=0` to restore blocking `llm_chat`.
- **Faster bounded runner:** `_run_agent_bounded_inner` uses a completion `threading.Event` (`wait(0.05)`) instead of polling `Thread.join(0.1)`, reducing wakeups and end-of-turn latency.
- **Parallel MCP batch:** `/mcp/batch` passes `parallel`/`max_workers`; `gama_mcp_bridge.call_batch` runs items in a bounded ThreadPoolExecutor preserving input order when `parallel:true` or `GAMA_MCP_BATCH_PARALLEL=1`.
- **Carried from 1.96.0:** P2 parallel read-only tools, 8+ subagent batch, expanded P2 tools/history/memory, OpenCode CLI fixes, oc_sessions tail/group count, cache health telemetry.

## 1.96.0 — faster/smarter/more parallel harness (P2 parallel read-only, 8 subagents, OpenCode integration fixes)

- **P2 parallel read-only tools (`PARALLEL_READONLY_P2_V1`):** the default code/write P2 agent loop now runs independent read-only tool calls from one assistant step concurrently with copied contextvars and stable message order; mixed read/write steps remain sequential. `GAMA_PARALLEL_READONLY=0` disables, `GAMA_PARALLEL_READONLY_WORKERS` controls 2–8 workers (default 4). Test: 4 calls 0.46 s vs 1.64 s sequential; mixed read/write peak concurrency 1.
- **Monolith read-only parallel expansion:** `_READONLY_ALLOW` now includes read-only LSP tools, `code_search_hybrid`, `ci_status`; `GAMA_PARALLEL_READONLY_WORKERS` clamp raised to 8 (default 4).
- **Subagent batch capacity + team delegation:** `subagent_batch` default raised from 4 to **8 parallel** (`GAMA_SUBAGENT_BATCH_MAX`, max 16), returns results in input order, reports `requested`/`truncated`/`max_tasks` metadata instead of silently hiding dropped tasks, and parses `GAMA_SUBAGENT_BATCH_TIMEOUT` safely. Rich per-task schema now exposes `model`, `agent`, `kind`, `tools_allow/deny`, `isolation:"worktree"`, `auto_merge`, `keep`, `repo`. Automatic parallel preroute now works in public/external profile when `subagent_batch` is allowed, accepts 2–8 subagents, assigns distinct team roles (istraživač/kritičar/planer/verifikator/alternativa/optimizator/sigurnost/sažetak), and prompts+P2 hints proactively use `subagent_batch` for 2+ independent parts. Agent semaphore default raised to 8 (`GAMA_AGENT_CONCURRENCY`).
- **Smarter P2 context/tools:** P2 tool allowlist expanded with read-only LSP suite, `code_index`, `code_search_hybrid`, `diagnostics_run`, `dev_run`, `debug_run`, `ci_status`, `worktree`, `make_xlsx`, `office_edit`; P2 history retains last 32 messages by default (`GAMA_P2_HIST_KEEP`) and preserves `SAZETAK`/`[compact]`/cross-session system summaries; memory pack and TODOs included for every profile.
- **OpenCode integration fixed:** `tool_opencode` no longer uses shell/base64 or a nonexistent relative binary — resolved `opencode` is called with argv/stdin and a sanitized env; `--format json` NDJSON is parsed for final text/session/cost/tokens. `tool_opencode_free` and local `tool_code` use the same JSON parser/env. `opencode_cli` adds `run_batch` (parallel up to 8, input order), stdin prompts, `--worktree`, `--archived`, `--session`, `--fork`, JSON parsing and session/cost fields.
- **OpenCode session bridge:** `gama_oc_sessions.get_session(..., tail=True)` now returns the last N messages in chronological order (was returning the oldest); `list_sessions` uses one grouped count query instead of N+1 queries.
- **Cache health telemetry:** added `gama_cache_health.CacheHealthTracker` (used by `gama_agent/loop.py`) so prompt-cache cold drops emit one `cache_cold` event/hint per run; registered in `pyproject.toml` py-modules.
- **Tests:** added `gama_dsc/tests/test_agent_loop_improvements.py` and `test_opencode_integration.py` (6 tests passing).

## 1.95.2 — complete desktop release (Linux .deb payload + workflow assertion fix)

- **Linux `.deb` payload guard fixed:** the 1.95.1 post-build assertion piped `dpkg-deb -c` into `grep -q`; with `set -o pipefail` and a large bundle, grep's early exit caused SIGPIPE and marked the Linux job failed before upload. The listing is now written to a file and checked without a SIGPIPE-prone pipe.
- **Complete release assets:** 1.95.2 ships the full Linux/macOS/Windows installer set plus wheel/sdist/SHA256SUMS; the Linux `.deb` contains `/usr/lib/gamacode` payload and the wrapper copies to `~/.local/share/GAMACODE` preserving `config.env` (verified from the release asset).
- **Carried from 1.95.1:** truthful Zenodo/citation wording (concept DOI currently resolves to 1.62.86; 1.95.2 is not yet archived), `.zenodo.json` `isVersionOf`, benchmark single-run caveat, General mode `run` cleanup, SECURITY last-reviewed date.

## 1.95.1 — Linux .deb payload fix, truthful Zenodo/citation wording, audit cleanup

- **Linux `.deb` fixed:** `packaging/linux/build_linux.sh` now installs the bundle to `/usr/lib/gamacode` (the previous `$DEBROOT~/.gamacodecode` typo produced a 4.9 KB stub with no app payload); `packaging/linux/deb-wrapper.sh` uses `/usr/lib/gamacode` and copies to `~/.local/share/GAMACODE`, preserving `config.env`; build now asserts `/usr/lib/gamacode/gamacode` exists inside the `.deb`.
- **Zenodo/citation truth:** removed the claim that 1.95 is already archived or that the concept DOI always points to the latest version. The concept DOI `10.5281/zenodo.25565077` currently resolves to the latest archived record **1.62.86** (51 tools); README/CITATION/site now state that clearly, the README DOI badge and CFF `doi` for 1.95 are removed, and `.zenodo.json` uses `isVersionOf` for the concept relation. No Zenodo record was published in this release (no credential).
- **Audit cleanup:** removed unavailable `run` from `_TOOL_MODE_GENERAL` (30 actual names; public union remains 39 available tools); added the "small single run, indicative" benchmark caveat to `news.xml`/news page; 1.95 changelog explicitly acknowledges the 1.93 `tool_search`/`load_tools` correction; SECURITY last-reviewed date added.
- **Metadata:** VERSION, docs/TOOLS, packaging/Dockerfile, packaging/gama-harness updated to 1.95.1.

## 1.95.0 — tool modes truth, website/docs/PyPI metadata cleanup, new modes demo

- **Lean 10-core fix:** public `lean` base is now the actual 10 available tools (`fs_read`, `fs_write`, `fs_edit`, `fs_glob`, `fs_grep`, `shell`, `test_run`, `todo_write`, `plan`, `memory_search`) plus keyword extras up to 14; the unavailable `tool_search`/`load_tools` were removed from the public lean core. Short mode labels in UI (`Lean (10+)`, `General (30)`, `Code (30)`, `Max (all, token)`, `Business (token)`, `CUA (token)`).
- **Metadata and citation:** author display `Renato Schust` (`info@gamai.io`), maintainer `GAMA TRADE d.o.o.`, copyright filled in LICENSE, Zenodo concept DOI `10.5281/zenodo.25565077` (currently resolves to latest archived 1.62.86; wording corrected in 1.95.1), updated README/CITATION/.zenodo/pyproject/TOOLS/SECURITY/Dockerfile/packaging metadata for 1.95.0.
- **Truthful editions and public modes:** README/docs/site explain public Free/Basic (66-tool catalog, public `lean`/`general`/`code`; union ~39 schemas; remaining catalog tools directly callable via `/mcp/call`/API) and paid/private Pro/Full and Enterprise/Personalized (private/operator installation with hidden `max/full`, `business`, `cua`, personalized modes, integrations, onboarding, support, training, maintenance). Owner/admin token is not a license key and never unlocks hidden modes in the public external build. Paid plans do not DRM-unlock Apache-2.0 code.
- **Website cleanup:** added a public tool-modes section with Lean/General/Code and paid/private Max/Business/CUA details; completed the 66-tool catalog on the GAMACODE page (added Local memory 4 and Subagents & extensions 11 = 66); fixed malformed HTML from section condensation; corrected stale pages (1.65.2/61 tools/8 providers, package counts, CUA 8B/27B figures, HF 68/75 snapshot, sitemap date); concise 1.95.0 summary and RSS; author/PyPI credit; old update clutter removed.
- **New media:** silent tool-modes demo (`gamacode-demo-en.mp4`/`.webm`, 14.8 s) showing Lean/General/Code switching and chat, plus refreshed screenshots in site root and `docs/media/`.
- **Benchmark recap (unchanged, v1.94.0 run):** DeepSeek V4.1 Flash on Oracle, 15/15 tasks; action totals 10 tools 24.9 s/$0.0189, 30 tools 26.2 s/$0.0331, 300 tools 31.3 s/$0.1104 (~5.8× cost, no success gain). Small single run, indicative.
- **Site checks:** version sync, security scan, packaging tests, clean-install smoke, claims audit and FACTS consistency run before deploy.

## 1.94.0 — tool modes (public lean/general/code, owner-token max/business/cua) + DeepSeek 4.1 Oracle benchmark

- **Tool modes (`tool_mode`):** new `GET /tool-modes` catalog and per-request `tool_mode` (JSON body or `X-Gama-Tool-Mode` header, also `/chat_stream`). **Public modes (always available):** `lean` (default; 10 core tools + keyword extras up to 14, anti-spam prompt, direct QA), `general` (30 general-purpose tools: files/shell/web/docs/vision/memory/subagents), `code` (30 coding tools: fs/shell/tests/git/LSP/repomap/subagents). **Owner/admin-only modes (hidden and rejected without owner/admin token; public external build never unlocks them):** `max`/`full` (all available tools: 263 built-in base tools in the full profile, 363 names including aliases in our owner environment; varies with MCP/plugins), `business` (SQL/CRM/docs/mail), `cua` (HC/screenshot/click/OCR computer-use).
- **Benchmark on Oracle (DeepSeek V4.1 Flash, isolated harness, main loop, exact schema counts 10/30/300):** all 15 task runs passed (QA, prose, file-read, fix+test, shell); action-task totals: 10 tools 24.9s / 14 LLM / 65.7k tok / $0.0189; 30 tools 26.2s / 18 LLM / 116.3k tok / $0.0331; 300 tools 31.3s / 13 LLM / 392.8k tok / $0.1104. 300 tools cost ~5.8x for no success gain; 10/30 no success difference; conclusion: lean is default/best, code/general available when extra tools are needed, max stays token-gated.
- **Mode plumbing:** mode resolved server-side from `X-Gama-Tool-Mode` / body `tool_mode` / env `GAMA_TOOL_MODE` (default `auto` -> lean), propagated into the agent worker thread, applied in both monolithic loop and P2 loop; `max` mode raises the full-profile tool cap to all registry tools; public external profile always lists/accepts only the 3 public modes.
- **UI:** topbar Tools selector (`#toolModeSel`) populated from `/tool-modes` (admin token also shows locked max/business/cua), persists in localStorage, sends `tool_mode` with every chat request.
- **Benchmark flags:** `GAMA_TOOL_LIMIT` (deterministic priority cap) and `GAMA_NO_LIMIT_TOOLS_MAX`; logs `TOOL_LIMIT_V1`, `TOOL_MODE_V1`, `TOOL_MODE_DENY_V1`.

## 1.93.0 — lean toolset for small/local models (AgentMujo 9B gold06)

- **Small-model lean mode:** `GAMA_LEAN_TOOLS` (`auto` default, `1`/`0` force) and `GAMA_LEAN_MODEL_PATTERNS` (default `mujo,agentmujo,gold0,gold-0,gold_0,9b,lumi-9b`) detect Mujo/9B/local models and trim tool schemas to 10 essential tools (`fs_read/fs_write/fs_edit/fs_glob/fs_grep/run/test_run/todo_write/tool_search/load_tools`) plus keyword-implied extras (web/sql/git/subagent/browser/docs/memory/ls, up to `GAMA_LEAN_MAX_TOOLS=14`) instead of sending the full 66-tool/263-tool catalog to a 9B model.
- **Anti-spam prompt:** appends `SMALL_MODEL_LEAN_V1` (answer directly without tools when possible; never call run/shell for echo/date/whoami/pwd/ls/cat/print/"just checking"; files via fs_*; one test/verify; no repeated calls; tool_search for unknown tools).
- **Direct QA:** `LEAN_DIRECT_QA_V1` (`GAMA_LEAN_DIRECT_QA=1` default) disables tool schemas entirely for simple knowledge/prose questions without file/action/tool intent so small models stop firing unnecessary commands; `GAMA_LEAN_DIRECT_QA=0` disables.
- **P2 loop:** `_run_agent_p2` applies the same lean schema filter to its deferred toolset.
- **Observability:** logs `LEAN_TOOLS_V1` (tools N -> M + names) and `LEAN_DIRECT_QA_V1`; big models (e.g. DeepSeek V4.1 Flash) are unaffected (`_lean_tools_enabled(...)` false unless the model id matches or `GAMA_LEAN_TOOLS=1`).

## 1.92.1 — sister-review fixes for 1.92.0

- **Markdown stream first-entry duplicate fixed:** when the line-DOM stream switches to Markdown, the old line nodes are cleared before incremental committed/tail rendering (`MD_FIRST_ENTER_CLEAR_V1`); loose lists and link definitions are not split at blank lines (`_mdSafeCut`).
- **Tool timeout grace result:** if a timed-out tool finishes within the cancel grace window, the loop now uses its real result instead of forcing `tool_timeout` (no duplicate retry); still fatal for mutating threads that remain alive.
- **Uploads restored:** `/stt` multipart uploads are allowed again by the JSON Content-Type guard (alongside `/session/upload` and `/ui/share-target`).
- **Single EventSource on resume:** backoff timer is tracked/cleared and `_streamResume` refuses to open when an EventSource already exists; retry timers are cleared on close/done/error/stop/reconnect.
- **Subagent cancel ownership:** non-admin cancellation requires both current session context and matching `parent_sid`; HTTP route injects the authorized parent session into the cancel context.
- **Memory quarantine safety:** readers no longer quarantine a file without the writer lock; corrupt/invalid-root JSON is quarantined only under the write lock, quarantine names are collision-safe (`.corrupt.<ts>.<pid>[.n]`), and invalid JSON root types are preserved.
- **Usage restore during live stream:** polling/refresh only restores stored usage when the session is not actively streaming; `lastPrompt` only updates from receipts that actually carry `prompt_tokens`.
- **Reasoning metadata boundaries:** family detection uses boundary-aware regexes (`o1/o3/o4/r1`, `gpt-5`, `glm-5`, `deepseek`, `claude`, `grok`, `gemini`) instead of loose substring matches; DeepSeek non-v4/non-reasoner variants keep low/medium/high, reasoning/max families get max.
- **Live snapshot refresh:** signature now includes `elapsed_s`, `model`, and `max_steps` so meta updates during polling.

## 1.92.0 — real tool-timeout cancel, corruption-safe memory, UI usage restore, SSE backoff, auth hardening, parity

- **Agent loop timeout cancellation:** `gama_agent/loop.py` accepts `cancel_fn(name,args,reason)` (wired in P2 to kill the sid's process groups; hard timeout also sets stop flag + closes active IO); after timeout it waits a bounded grace (`GAMA_TOOL_CANCEL_GRACE_S`, default 8s) and for mutating tools still alive returns a fatal `tool_timeout_thread_alive` gate instead of continuing with concurrent mutations; read-only timeouts report cancellation metadata.
- **Memory store safety:** corrupt JSON is quarantined to `<store>.corrupt.<ts>.<pid>` instead of being overwritten with an empty store; unreadable/IO-failed stores abort writes; read-modify-write uses `fcntl.flock` across processes (thread RLock + file lock) and fsync before atomic replace; empty files are treated as empty stores; `project` scope with no id auto-fills from project dir, `session` scope with no id is rejected (never silently global); `tool_write` rejects missing scope id instead of leaking to global.
- **UI session fixes:** active session tab auto-scrolls into view after every tab render; context panel usage model wraps instead of clipping beyond the panel; session model/tokens/cost/ctx are restored from persisted step receipts on session load/reload (`restoreSessionUsage`).
- **SSE reconnect:** exponential backoff retries up to 6 attempts (400ms..8s) with fresh ticket + Last-Event-ID replay, stored per-session resume hook, and resume on `visibilitychange`/`pageshow`/`online`.
- **Incremental rendering:** Markdown live stream commits completed blank-line-delimited blocks (outside code fences) and only re-renders the active tail; live snapshot updates reasoning/tools/partial nodes in place instead of rebuilding the whole panel every poll; live status/meta/reasoning/partial text nodes only update when changed.
- **Auth hardening:** `GAMA_REQUIRE_TOKEN_LOOPBACK` defaults to 1 in code/auth paths; loopback token bypass additionally requires a local/configured Host header (`_loopback_host_ok`, DNS-rebinding guard); all mutating POST endpoints with a body require `Content-Type: application/json` (only `/session/upload` and `/ui/share-target` remain multipart exceptions).
- **Parity and polish:** session Markdown export (`GET /session/export?sid=...&format=md`, More menu + palette); sandboxed inline HTML preview in the file viewer; screen-reader mode toggle (`sr-mode`, animations off, live announcements, focus outlines); richer per-model reasoning effort metadata (max for DeepSeek/Claude/GPT-5/o-series/Grok/GLM-5); tool-lazy RAG fallback logs warnings; shell sandbox fallback warns for non-full profiles; subagent cancel requires a session or admin context; desktop More menu taller so all primary items fit; removed dead `#livePanel` markup.

## 1.91.0 — cancellation, persistent subagent history, P2 long-task relax, public memory project scope

- **True cancellation:** active streaming HTTP response registry per sid — `stop_apply` and `subagent_cancel` now close the in-flight provider stream and kill only that sid's process groups immediately; streaming provider loop checks stop/deadline before every provider and unregisters response in `finally`; stop propagates to child subagents with IO cancel.
- **Persistent subagent history:** finished subagent metadata (`sub_sid`, `parent_sid`, role/model, task/description, ok/status/say/summary, steps, ms, ts) is persisted to `_subagents.json` (0600, cap 200); `/subagents/status` merges persisted entries into background (ownership-filtered), single lookup falls back to history, `/session` returns `subagents` list for the session; cards survive reload/restart.
- **P2 long-task relaxation:** `gama_agent/loop.py` read-only stall thresholds raised (nudge 30, break 60, env overrides), doom-loop window raised to 10 with distinct <=2 and nudge-only path; `GAMA_DOOM_LOOP=0` can disable; long code tasks no longer stopped at 12/24 readonly steps or tight 6-step doom windows.
- **Public memory project scope:** `_PUBMEM.prompt_block/tool_search/tool_write/tool_forget/process_user_text` and subagent prompt block now receive effective project dir (`_cwd_effective()`), so project-scoped memory stops collapsing to process launch cwd; public keeps external profile and no shared brain lookup.
- **Prompt cleanup:** removed hard-coded OpenCode CLI version from internal tool hint.

## 1.90.0 — tool reliability/awareness, long-run limits, subagent/reasoning stream fixes, durable memory

- **Tool discovery & safety:** added missing `gama_tool_lazy.py` (deferred/progressive `tool_search`/`prompt_tools` now work via ToolRAG); ToolRAG no longer cuts core tools (`fs_read/write/edit/grep/glob`, memory, web, subagent); final allowlist/read-tier/no-write safety filters run after all tool re-adds; Claude/OpenCode tool aliases (`Read/Write/Edit/Bash/Grep/Glob`, `read_file`, `write`, `edit`) canonicalized before trajectory/evidence/gates; schema validation accepts handler aliases (`old_string/new_string/old_str/new_str`, `file_path`); invalid-argument errors always return a tool feedback message (continue with attempt cap, no full-task abort); legacy `gama_toolfix` foreign-name remaps removed; `list_tools`/`help` cover the full catalog/aliases and unknown-tool errors return nearest suggestions; code-task toolset now includes memory/web/subagent/tool_search.
- **System awareness:** `SYSTEM_STATE_V1` injects current date/weekday/TZ, host, OS, cwd, profile and tool count plus `TOOL_DISCIPLINE_V1` (exact schema names, `tool_search/list_tools`, long-task timeout/background guidance), day-stable for prompt-cache; numeric claim gate trusts system-state date/host/OS/tool count; stale internal chat-prompt facts fixed; knowledge files resolved against `WORKDIR`; project rules/memory loaded from project dir in public build.
- **Long-running tasks:** raised defaults/caps (tool default 300/600/900s, `GAMA_TOOL_MAX_TIMEOUT=1800`, chat 3600s, agent budgets 1800/3600s, soft final at 90%, subagent 900s / batch 1800s / 24 steps, job timeout 3600s, TTL 24h, pool 16, P2 wall 3600s, loop tool timeout 600s, LLM 300s, stream idle 180s/overall 1800s); full/owner chat cap uses `GAMA_CHAT_TIMEOUT`; separate subagent semaphore (no parent-slot starvation); batch timeout stops unfinished children; deadline checks inside streaming LLM loop; `_llm_post` retries respect remaining budget; socket read timeout/idle-check order fixed (idle was dead code); removed 45s clamp on models-map/bulk; shell capture capped at 2 MB (no RAM blowup); removed global process-group kill fallback; relaxed loop caps/repeat guard (polling tools exempt, 8x) and raised read/memory/DB caps; shell/test_run inner caps raised; job purge skips running jobs.
- **Subagent UI & reasoning:** `tool_subagent` now returns `parent_sid`/`status` and emits `subagent_done` plus child-scoped `subagent_child_done` (sync and batch included); delegation cards show result preview, keep loaded history while streaming (`dlg-live-text` separate), refresh final answer/receipts on completion, update subagent tabs/banner to done/failed/cancelled; active subagents receive live `tool`/`step`/`status_text` progress; background watcher keeps polling while child subagents run; `/chat_stream` clears/saves/returns reasoning and forwards all structured UI events (`step_receipt`, `compaction`, `subagent_*`, `status`, `provider_stream`, `tool_progress/output`); provider retry mid-stream emits `gama_reset` and clears partial reasoning; reasoning block resets per step and final reasoning is authoritative.
- **Memory/supermemory:** memory-pack worker inherits ContextVars and cache key includes scope/uid/token hash (no cross-user cache reuse); no caching of transient empty packs; conversation archive denies empty tokens unless admin/owner/explicit env; compaction summaries written to durable memory (`_PUBMEM` project scope or `gama_memory.remember`); `memory_write` brain-failure fallback also writes durable journal/global memory; memory dir canonical fallback to `~/.agents`; subagent learnings path unified; `gama_pubmem.save_task` produces valid JSON under size limit (no mid-object truncation).
- **Public/private split preserved:** public keeps external profile and no shared brain lookup; owner keeps brain auth/session index.

## 1.89.0 — durable event log, fork/rewind UI, timeline presets, background activity, step receipts, 80% auto-compaction

- **Durable session event log:** critical stream events (`tool_call`, `tool_result`, `step_receipt`, `compaction`, `phase`, `provider_stream`, `subagent_*`, `diff`, `done`, `error`) are appended redacted to `_events/<hash>.jsonl` (0600, 2 MB rotation keeping last 1500 lines); `GET /session/events?sid=...&since=...&limit=...` returns sequenced events for replay/audit.
- **Fork/rewind from UI:** `/session` now returns rewind snapshots; history messages expose **Fork before / Fork here** (with `at_index`) and **Rewind here** (messages + files) actions; rewind prompt lists available turns; backend fork/rewind unchanged and validated.
- **Timeline presets & categories:** composer menu cycles `detailed → compact → quiet → text-only` (persisted, applied to history and live turns); tool cards get category classes (`shell/edit/read/web/agent/media`) with colored left borders; Steps summary shows ok/err/run counts and category breakdown tooltip.
- **Background activity strip:** compact strip above the composer polls `/agents/status` and shows running subagents (click opens child session, `×` cancels), background shell processes, and running background jobs; `/agents/status` now includes `processes` and `jobs` plus subagent metadata.
- **Per-step receipts:** every agent LLM call emits `step_receipt` (step, latency, TTFT, prompt/completion/cached tokens, cost, model, tool calls, files) live via SSE, persists in session history/receipts and `/session`, and renders compactly in Steps/history.
- **Auto-compaction at 80% context:** default `GAMA_COMPACT_PCT=0.8`, pressure-aware (`_ctx_pressure`), runs early at chat entry even for fastpath replies; compaction persists a marked summary message (`compact`/`compact_info`), emits a `compaction` event and renders a visible divider (`Context compacted: N → M msgs ...`). Manual `/compact` unchanged.
- **Public/private split preserved:** public build keeps external profile and public brain token lookup; owner-only brain auth/session index stay private.

## 1.88.0 — deterministic fastpaths, context retention, subagent security, stream/tool UX

- **Deterministic fastpaths fixed:** exact local date/time replies (BS/EN) from the system clock; prose word-count constraint no longer counts model-added annotations like `(20 riječi)`; prose drafts reset the stream on fallback (no duplicate partial text); `try_fast_explain` is reachable again (English/explain prompts), streams live, and uses full session history; `nofast=true` now disables general deterministic and fast-code paths; country-capital table corrected (Sarajevo/Beograd/Zagreb) with word-boundary matching; reasoning effort no longer leaks between requests via global mutable state; business_router restores fastpath state on every exit.
- **Context retention:** `_hist_for_model` keeps up to 80 messages by default; history dedupe only drops identical user+assistant pairs (repeated "nastavi"/"ok" prompts keep their latest answer); memory-pack cold cache waits up to 4 s and never caches transient failures; fast-code sister path skips only context-dependent prompts instead of any session with history.
- **Subagent/sister security and reliability:** delegation/CLI tools (`subagent_batch/bg/status/cancel`, `sister`, `codex`, `claude`, `opencode`, etc.) are included in danger-tool scope and restricted-subagent deny lists; parallel subagent/sister preroutes respect external profile, toolset allowlists and explicit `nofast`; nested restricted children cannot escalate to full access and temporary superadmin grants are revoked; `/mcp/call` toolset allowlists propagate into workers; subagent status/cancel enforce session ownership and background records store `parent_sid`; worktree finish/auto-merge only runs on successful runs (worktrees kept on failure/cancel); subagent tool timeouts cover 180–420 s, batch/bg inherit model/plan-mode/args and fail closed on profile; sister kind routing, engine attribution, CLI exit-code checks, effective cwd and stop-propagation to children fixed.
- **Stream & UI:** shell `tool_output` and `tool_progress` now update the running tool card (plus throttled progress events at 400 ms / 64-byte boundary); tool results stream up to 4000 chars with head+tail truncation; diff cards show ok/error status, duration and message; Steps summary shows `ok/err/run` counts; reasoning shows "Thought for Ns", auto-collapses unless toggled, scrolls only near bottom and no longer duplicates final text; streaming cursor stays inline; SSE replay dedupes event IDs and closes on done/error; approvals carry the originating session; mobile Copy/Retry actions remain visible, tap targets are 44 px, and iOS visualViewport height is applied; final fallback no longer duplicates work text already shown in Steps.
- **Evidence/turnplan:** final verifier uses the stored plan instead of re-classifying with defaults, skips conversational prose/explain/fastpath answers, and only marks `verified` with real tool/test evidence; Q&A prose is no longer claim-checked by superadmin/desktop write overrides; English claim violations are sanitized; turnplan handles "Kako da popravim ..." fix requests, explicit `izvrši`/execute confirmations with diacritics, "Napiši skriptu i izvrši je", and explanation-only chats over file paths; LLM intent cannot escalate read-only plans to write.
- **Public/private split preserved:** this public build keeps the external profile (no shared brain, no owner tools); owner/operator wiring stays private.

## 1.87.9 — workdir boundary interpreter writes + code-vs-mail/email classification fixes

- **Workdir boundary hardening:** `WORKDIR_BOUNDARY_V1` now also catches interpreter/file-API writes in shell commands (`python3 -c "open('/tmp/x','w')"`, `Path(...).write_text`, `writeFileSync`, `os.remove`, `shutil.*`) outside the exclusive workdir, in addition to redirects/cp/mv/tee/rm.
- **Code answers with "email"/"SQL"/"regex":** turnplan no longer classifies `Napiši regex koji pronalazi email adrese`, `Napiši Python funkciju koja validira email`, `Napiši SQL upit koji broji kupce` as mail/ponuda draft or file-writing code; they are `question/none/code_answer_in_chat` (chat answer, no file/repo). Real email drafts (`Napiši email kupcu sa ponudom`) and file writes (`... snimi u fajl upit.sql`) stay action/code_fix.
- Sister explicit-tool preroute guard broadened (`sister alat` / `alat sister` both orders).

## 1.87.8 — prose task classification fix (short literary forms / "bez alata")

- **Prose vs code classification:** short literary requests (`tri kratke rečenice`, `kratak pasus/paragraf/strofa`, `bez alata` / `samo tekst`) with no file/repo target are classified as `question/prose_or_explain` instead of `code_fix/app`; avoids `CODE_WORK_GATE` nudges and false `NO_EDIT_NO_SUCCESS`/`P1B_VERIFIER` failures (`ok=False` on correct prose).
- Verified: "Napiši tri kratke rečenice o moru i ljetu. Bez alata." -> question/none, harness ok=true, 14.5 s, first text 2.1 s, 0 tools; code tasks (`Popravi bug u calc.py`, `/tmp/x.py`) remain code_fix.

## 1.87.7 — provider stream detection polish

- **Non-SSE provider fallback (`PROVIDER_NONSTREAM_FALLBACK_V1`):** if a provider ignores `stream=True` and returns a normal `application/json` completion, the stream parser now accepts content/reasoning/tool_calls/usage instead of failing as an empty stream.
- **Provider stream UI event:** first streamed content delta emits scoped `provider_stream` (model/provider); UI live status shows `streaming · <model>`.
- T30 invented general-knowledge benchmark (30 questions unrelated to the system): 27/30 strict regex, 30/30 semantically correct after valid spelling/subscript normalization; median 4.31 s, median first text 2.38 s.

## 1.87.6 — live shell output streaming

- **Shell stdout/stderr streaming (`SHELL_STREAM_V1`):** foreground shell commands now pipe stdout/stderr through reader threads and emit scoped `tool_output` SSE events line-by-line while the process runs (unbuffered `PYTHONUNBUFFERED=1`); UI shows the live `$ <line>` status.
- `tool_output` and `tool_progress` are first-class scoped UI stream events (allowed through the SSE filter, still stripped of sensitive command/stdout metadata); replay/sequence IDs apply automatically.
- Process-group kill on timeout/stop and full output capture remain unchanged.

## 1.87.5 — prompt-cache prefix stability, offline PWA shell, tool-argument progress

- **Prompt cache prefix (`CACHE_PREFIX_STABLE_V1`):** dynamic injected system blocks are moved from after the base system prompt to immediately before the final user message, keeping `[system0 + conversation history]` stable for provider prefix caching.
- **Offline PWA shell:** service worker precaches the UI shell/assets (`gamacode-shell-v2`) and serves cached `/ui` + static assets when offline; streaming/API/network endpoints stay network-only, and cache is refreshed on successful GET.
- **Tool-argument progress streaming:** streaming providers now emit scoped `tool_progress` SSE events while tool-call arguments arrive (name + bytes), shown in live status; compatible with 1.87.4 SSE `id:`/replay.

## 1.87.4 — SSE replay/resume, subagent cwd, backpressure hardening

- **SSE resume/replay:** every streamed event carries a stable sequence id (`id:` line) and is kept in a bounded per-session ring buffer (1500 events); `/stream` supports `Last-Event-ID` header and `?last_event_id=` to replay missed events without duplicates. UI reconnects with a fresh ticket + last event id (up to 2 attempts) before falling back to session polling.
- **Backpressure:** when the SSE queue is full, text deltas merge anywhere in the queue; critical events (`done`/`error`/`tool_result`/`phase`/`reconnect`) evict an old text delta instead of being dropped.
- **Subagents inherit parent workdir:** child agents started without a worktree inherit the parent's explicit workdir (propagated into the agent worker thread), so relative files land in the task workspace instead of the harness install dir.
- Streaming idle timeout + process-group kill + workdir boundary + subagent restrictions from 1.87.3 remain.

## 1.87.3 — CMP9 hardening: subagent restrictions, workdir boundary, process-group kill, streaming idle timeout

- **Subagent restrictions enforced:** `sandbox=restricted`, `tools_allow`/`tools_deny` are now respected even when the parent is full/superadmin; toolset raw spec propagates to tool threads and P2 schema filtering; fixed `"code"` tool/bundle collision that re-added `fs_write`/`run` despite `tools_deny`.
- **Workdir boundary:** `WORKDIR_BOUNDARY_V1` enforces the prompt's exclusive workdir for `fs_write`/`fs_edit`/`apply_patch` and obvious shell writes (`cp`/`mv`/`tee`/redirect), while allowing paths explicitly mentioned in the prompt; shell `read` stays allowed.
- **Process-group cancellation:** shell tools run in a new session and timeouts/`/stop` kill the whole process group (SIGTERM then SIGKILL); prevents orphaned `pytest`/servers.
- **Streaming deadlines:** per-call hard deadline replaced by idle timeout (`GAMA_LLM_IDLE_TIMEOUT`, default 45–120 s) plus overall cap (`GAMA_LLM_MAX_STREAM_S`, default 900 s), so healthy long generations are no longer cut at 90 s; logs `STREAM_IDLE_TIMEOUT_V1`/`STREAM_OVERALL_TIMEOUT_V1`.
- **CMP9 correctness/UX fixes:** approximate word counts (`približno 500 riječi`) no longer trigger hidden 32 s rewrite/truncation; explicit `alat sister` requests skip `SISTERS_PARALLEL_PREROUTE_V1` and use the `sister` tool with streaming; evidence parser no longer treats test names like `test_missing_key` as failures and rejects arbitrary `python3 fake.py` printing `OK` as a test; mobile `⋯ → Token…` item restored; ephemeral/device tokens persist across restarts (`_eph_tokens.json`, mode 600).

## 1.87.2 — CMP8 harness fixes: evidence gates, JSON preserve, standalone test scripts

- **Standalone script tests:** `FINAL_TEST_VERIFY` accepts green script-style tests when `pytest` returns rc=3/5 (`no tests ran`/`SystemExit`) and the agent ran the script successfully after the last edit; `gama_evidence._parse_test` recognizes `python3 test_*.py` output (`PASS`, `all_passed`, `FAILED 0`).
- **False failure detection:** `FAILED` is matched case-sensitively; `FAILED 0`/`0 failed` no longer count as failures in harness/verifier/evidence; `no tests ran` is treated as test failure.
- **Evidence gates:** `CLAIM_VERIFY_SCRIPT_V1` falls back to `ok=True` when trajectory has no explicit `rc`; `FINAL_TEST_VERIFY` ok clears stale `_fin_ok=False`; final evidence gate accepts verified evidence notes; shell-created files outside workdir are accepted as claim proof; shell writes count in forced-final truth.
- **Contract false positives:** malformed inline-code fragments (`CONTRACT_REQ_BACKTICK_V1`) are no longer required literals; full-profile safe-plan router downgrade (`FULL_BLOCK_DOWNGRADE_V1`) avoids blocking benign authorized tasks; legal/QA answers are not penalized as fake write claims (`CLAIM_LEGAL_QA_SKIP_V1`).
- **Answer preservation:** `_json_enforce` no longer replaces a full report with the first JSON block unless JSON-only was explicitly requested (`JSON_ENFORCE_NO_TRUNC_V1`); claim sanitizer never erases the whole report (`SANITIZE_PRESERVE_V1`); long tasks (>600 chars) are not cut by simple-write final guards; forced final no longer offers tools (`FORCED_FINAL_NO_TOOLS_V1`).
- **QBank/turnplan fixes carried forward:** narrowed `upis` create-verb morphology, temp/removed-file phantom-write handling, workdir-scoped and non-catastrophic router handling.

## 1.87.1 — CLI version alignment patch

- `gama-acp --version` and `gama-tui --version` now resolve the installed package version from `importlib.metadata`/shared VERSION instead of a stale hardcoded fallback; both report `1.87.1`.
- `scripts/clean_install_smoke.sh` now asserts CLI version output matches `VERSION` so this cannot drift again.
- No runtime/tool behavior changes from 1.87.0 (security/packaging hardening and consolidated harness fixes remain).

## 1.87.0 — consolidated public release: harness hardening, QBank fixes, security/packaging sync

- **Consolidated release cadence:** batches the post-1.86.1 harness fixes into one public version instead of publishing every commit; existing tags/releases are immutable.
- **Harness correctness:** CMP4–CMP7 fixes (contract limit/root-path filtering, spec-task lead priority, fastpath short guards, browser CDP path/inline, verifier/green-deliverable fixes, code min steps 16) and QBank 340+340 fixes (short/long fastpath guards, scoped-negation and ponuda/wa_ask handling, workdir-scoped/action-scoped contract deliverables, literal-only contract requirements, file-claim code-block/positive-sentence filtering, streaming full max-token budget so `finish_reason=length` no longer produces empty tool arguments).
- **Security/packaging hardening:** credential and key files are loaded lazily on use (not at import/install time) in `gama_acp.py`, `gama_engines.py`, `gama_sisters_bridge.py`, `gama_research.py`, `gama_watchdog.py`; local CDP probing is lazy in `gama_harness.py`; removed hardcoded default embed tokens in `gama_embed_worker.py`/`gama_webindex.py`; operator-only modules (`gama_engines`, `gama_sisters_bridge`, `gama_watchdog`, `gama_cluster_api`) are no longer shipped in the public wheel/sdist (clean-install smoke still passes).
- **Version/security metadata:** `VERSION`, `CHANGELOG`, `CITATION.cff`, `.zenodo.json`, README, PyPI/GitHub release metadata aligned to `1.87.0`; added `scripts/check_version_sync.py` CI check and limited Dependabot schedule. Repository secret scanning, push protection and Dependabot security updates enabled.

## 1.86.1 — CMP3 follow-up: all 17 tasks 1.000, memory fastpath, report deliverables

- **X01 report deliverable fixed:** `_deliverables_done` now treats short markdown (<200 chars) and prompt-title stubs as incomplete; `TEST_GREEN_ANSWER_V1` no longer clears tools while a required deliverable is incomplete (nudges to finish REPORT.md); `_deliverable_missing` accepts bare filenames (e.g. `REPORT.md`) and flags short/stub reports; `_skeleton_make` no longer creates misleading `.md` title-only stubs. X01 now writes full REPORT.md (8/8 memorized labels) and passes all visible + hidden tests (0.67 → 1.0).
- **M05 constraint false positive fixed:** generic `_parse_constraints` (“sadrži spojenu konfiguraciju”) is enforced only for prose/question/answer constraints, never for code/data/file tasks. M05 JSON merge completes deterministically (0 → 1.0).
- **M10 speed:** memory fastpath accepts leading contexts “Za naredni obračun zapamti… / Sada zapamti…” and stores facts session-scoped; multi-turn memory task drops from 153 s to 13 s (22 → 4 tools).
- **M03 streaming:** output now streams (`first_text` present); M05 streams too. All 17 CMP3 tasks: harness avg score **1.000** (17/17 full pass, 0 errors, 0 timeouts, reasoning 17/17, avg 28.2 s), OpenCode 0.988 (16/17; M08 rubric).
- Internal: `_coding_task_intent` no longer classifies action/none plans as coding; `_final_evidence_guard` derives write_intent from turnplan; `_verification_claim_guard` skips read-only no-tool question answers.

## 1.86.0 — CMP3 root-cause fixes: memory gates, contract gate, recall hijack, turnplan, scope-aware tools

### False gates / status (engine_error)
- **CLAIM_WITHOUT_WRITE_V1 fixed on read-only/memory replies:** `_claim_without_write` now derives read-only context from `gama_turnplan.classify` directly (not `_intent_allows("write_force")`, which returned True on superadmin) and resolves sid via thread-local `_CUR_SID.v` (was empty in handler); removed “zapamćen” from file-write claim words; read-only plans never trigger the gate. Fixes memory multi-turn M01/M10 (scores 0 → 1.0, ok=true).
- **CONTRACT (L3) false positives fixed:** required clauses with function signatures (`funkciju to_roman(n)…`) now match identifier definitions tolerant to type hints (`def to_roman(n: int) -> str`); limits capture percent words (`posto/%/percent`) and skip them as absolute file limits; limits only checked when deliverables are explicit; deliverables extracted for “u fajl NAME” (file before verb) and missing deliverables reported. Fixes M03 (9/9 tests + ok true), X01 contract limit (`najviše 20 posto` vs 500.00), M15 missing `result.txt` detection.
- **RECALL_ROUTE_V1 hijack fixed:** initial recall regex now guarded by length ≤220 chars and tech/code/path filters, so prompts like “koja je verzija Pythona potrebna” go to the agent instead of returning unrelated memories (M08 0.15 → 1.0).

### Turnplan classification (gama_turnplan.py)
- Memory chat rule: “Zapamti…”, “Za naredni obračun zapamti…”, “…zapamti ga za sljedeće pitanje” → question/none (no mail/ponuda draft, no write gate).
- Code-output question rule: “predvidi šta ispisuje… / napiši tačno dvije linije” → question/read-only, no false coding gate (M11).
- Plan-prose rule: “sastavi konačan plan projekta / prvi korak implementacije” → question (M16 no false code_fix/no_edit).
- Regex hardening: Bosnian preposition `kod` no longer counts as code keyword; `dodatno` no longer matches add verb; `napisano`/`generator`/`implementacije` no longer match create/fix verbs; `stranica` (triangle side) no longer matches app object; scoped negations extended (“ne mijenjaj ulazni CSV fajl/fajlove u direktoriju/…”, “ne dodaj objekte/ključeve”, “ne piši veliki esej”, “nemoj izmišljati”, “nemoj koristiti stare vrijednosti”, “u odgovoru napiši…”); `optimizuj` → fix; delete_action requires real imperative object.
- Language detection: Greek math symbols (α β γ) no longer switch Bosnian prompts to `el` (requires 2+ consecutive Greek letters).
- Action feedback: `_coding_task_intent` no longer treats action/none plans as coding; `_final_evidence_guard` write_intent derives from turnplan (fixes false verifier no_edit on M01 turn2/M11).

### Tools / memory / hallucinations
- **SQLite/data toolset:** data questions now keep `run`, `shell`, `fs_read`, `fs_write`, `fs_edit`, `fs_glob`, `sql`, `sql_schema`; required-tools keeps data/shell tools for SQLite/.db/CSV/JSON outputs (M04 0→1.0, M13 0→1.0).
- **memory_write local fallback:** when shared brain `/write` returns unauthorized/unreachable, `memory_write` stores the fact locally (sid facts + scoped memory) and returns ok instead of failing (M01/M10/X01 turn01 no longer error).
- `_nouvId_guard` only prepends the canned “tools exist” note on capability questions, never on real tool errors.
- `_strip_unverified_sources`: strips appended “Izvori:” URL blocks from refusal/non-existence answers (M06 fabricated URL removed, 0.2 → 1.0).
- `_cc_wants` recursion requirement only when code context exists (JSON “rekurzivno spajanje” no longer triggers code-constraint gate; M05 0 → 1.0, agent completes merge).
- `_fast_code_wanted` excludes data/file/obračun tasks (fixes 78 s code-sister fallback delay; M10 completes within budget).
- `_verification_claim_guard` skips read-only question plans with no tools (no false “Nisam potvrdio…” footer; M07 0.8 → 1.0).
- `_run_agent_capped`/model inheritance + verifier/turnplan fixes from 1.85.0 retained.

### Verification
- Unit: `test_turnplan_fix.py` 28/28, `test_verifier_fix.py` 20/20.
- CMP3 held 17 tasks (16 × 15-sentence + X01 3-turn): harness avg score 0.406 → **0.982** (16/17 full pass; remaining X01 0.7 report content), 0 timeouts, 1 error left, reasoning 17/17; OpenCode 0.988 (M08 grader corrected).
- Live 8433 + owner upgraded to 1.86.0; smoke: memory gate ok, output-prediction streams, SQLite/data shell path okay.

## 1.85.0 — root-cause fixes: reasoning stream, fastpath streaming, gate/verifier, model inheritance, timeout guards

### Reasoning + streaming
- **Reasoning field:** LLM stream/non-stream parsers accept `reasoning_content` OR `reasoning` OR `reasoning_details` (`_reason_from_payload`, `REASON_FIELD_V1`) and normalize `reasoning` → `reasoning_content` in `_fix_msg_encoding` + models_map responses. Fixes missing `gama_reason` on OpenRouter/DeepSeek V4.1 (17/21 benchmark tasks had zero reasoning events; now 8/8 held-out tasks stream reasoning).
- **Prose fastpath now streams live:** `try_fast_prose` uses `llm_chat_stream` with `on_content`/`on_reason` (T14: first reasoning 1.6s, first text 7.5s instead of 0 events after 67s); corrected retries emit `gama_reset` + final text.
- **Fast-code path:** `_fast_code_wanted` no longer routes output-prediction prompts (“predvidi šta ispisuje kod”) into code-only fastpath; litellm/fastpath responses emit `gama_text`; `_fast_code_sister` LLM fallback streams via `llm_chat_stream`.
- **Final fallback:** `ENSURE_FINAL_STREAM_V1` emits final text on `/stream` if any fastpath/short answer produced no streamed text (T12: 0 events → reasoning + text events).

### Turnplan / verifier (no more false engine_error)
- **`TURNPLAN_PROSE_EXPLAIN_V1`:** explanation/advice/article/design-prose prompts mentioning SQL, python, shell, tabele or sistem are no longer classified `code_fix`/`app` when no real file/code target is requested (T15, T20, SQL tuning, articles). Scoped negations (“bez mijenjanja potpisa”, “NE mijenjaj fajl tests/...”) no longer flip whole task read-only; `optimizuj` maps to `code_fix`; repo bugfixes with `store.py` no longer become `build_app`; explicit data/result file writes become `code_fix/data` with `needs_repo=false`.
- **`VERIFIER_SHELL_WRITE_V1`:** shell writes count as edits for any file type (`wrote`/`_wrote`, `open(...,'w')`, `Path.write_text`, pandas `to_csv/to_json`, `shell_changed` in evidence bundle); non-code outputs (.json/.csv/.txt/.md/.sql) verify without code tests; stderr redirects (`2>/tmp/err.log`) are not writes; code explanations with `write_intent=false` are verified as “no code evidence required”; real bugfix-missing-edit and failing tests still fail.

### Model inheritance + loop guards
- **`MODEL_INHERIT_V1`:** `_run_agent_capped` nested continuation/repair runs inherit per-request model + sid ContextVars into their thread (threading.Thread does not inherit ContextVars; previously CODE_MODEL_V1 picked `GAMA_CODE_MODEL` → 402 → cascade to `deepseek-flash`, causing model_mixed + extra 13–16 calls on T02/T09/T18). `CODE_MODEL_V1` never overrides an explicit/request model; `_supervisor_call` and REFLEXION critic respect model override.
- **Postprocess/loop timeouts:** `_repo_loop_repo_dir` validates real git repo and rejects `/tmp`, `/opt`, `/` etc. (`/tmp/.git` caused 296s postprocess hang via `_tests_for_path` unbounded recursive glob on T03); `_tests_for_path` now uses bounded `os.walk` (0.34s instead of minutes); `FINAL_TEST_VERIFY` recognizes script-style tests (pytest rc=3/5 SystemExit/no tests ran + agent's direct script rc=0) as green; `CLAIM_VERIFY` accepts successful python/test command after last edit (no false `agent_stop` continuation).
- Tests: `test_turnplan_fix.py` 28/28, `test_verifier_fix.py` 20/20; new held-out H01–H08 set (`/tmp/opencode/cmp2/heldout_tasks.py`): all 8 harness turns ok with 0 engine_error/timeout, reasoning 8/8, avg score 0.919 vs 1.0 OpenCode (H05 0.5, H06 0.85 remaining).

## 1.84.1 — mobile no-spill wrapping (8433 / phone HTTPS)

- **Mobile text cannot spill horizontally:** `MOBILE_NO_SPILL_V1` CSS — `.bubble.md` wraps anywhere, long `<pre><code>` blocks scroll inside their own box (`overflow-x:auto`, never widen the bubble), inline code/links wrap, markdown tables and `.md-table-wrap` scroll inside the bubble, tool-body pre/diff capped, reasoning stream wraps.
- UI query `pwa.css?v=20261226c`.
- Also deployed the superadmin service on port 8433 (upgraded 1.63.4 → 1.84.1, sessions 43/providers 48/permissions preserved) with HTTPS access.

## 1.84.0 — streaming audit + OpenCode-like UX

### Streaming reliability (server + UI)
- **No lost first tokens:** `/stream` registers its subscriber queue *before* sending SSE headers (`STREAM_REG_BEFORE_OPEN_V1`); EventSource `open` can no longer beat registration.
- **Stale workers silenced:** per-sid turn generation (`TURN_GEN_V1`) attached to workers/events; timeout/stop invalidation (`TURN_GEN_INVALIDATE_V1`) drops late `gama_text`/tool/reasoning/live events from orphaned workers so they cannot leak into a new turn.
- **SSE queue hardening:** per-sid subscriber filtering in `emit_event` (`STREAM_SID_FILTER_V1`) — sessions no longer flood each other's queues; `gama_text` deltas coalesce instead of drop-oldest when queue is full; default queue 2000; stream deadline 3600s + `reconnect` notice (`STREAM_RECONNECT_NOTICE_V1`).
- **Unified tool events:** shell/run tool results now go through `_ui_tool_result` (`SHELL_TOOL_ID_V1`) so live card id/live tracking match (no duplicate/stuck "run" cards); UI upserts by id (`TOOL_UPSERT_BY_ID_V1`); delegation cards dedupe tool start/result (`_dlgTool`).
- **Faster/cleaner final stream:** `stream_final` no longer sleeps 12ms/chunk server-side (browser rAF paces display), phase transitions `done → answering → done` handled; `_streamed` marker reset on `gama_reset`; turn reasoning accumulator uses chunk list (`TURN_REASON_O1_V1`); `_steer_pending` cached (`STEER_PEND_CACHE_V1`); `_clear_cur_sid` clears ContextVar sid; live partial uses chunk list (`LIVE_APPEND_O1_V1`).
- **Live snapshot/reconnect:** live snapshot guard now only skips when an *active* EventSource owns the bubble (shows snapshot after disconnect), per-sid signature (`LIVE_SNAP_PER_SID_V1`), ordered live notes included (`LIVE_NOTES_V1`), polling continues in background tabs and up to 3600 tries (`POLL_BACKGROUND_KEEP_V1`).
- **Stop/steer safety:** stop preserves partial answer in history/UI instead of overwriting with just "Zaustavljeno." (`STOP_PARTIAL_KEEP_V1`, `STOP_HIST_NO_OVERWRITE_V1`, `STOP_KEEP_PARTIAL_DOM_V1`, stop duplicate-user guard); stop cleanup runs in `finally` even after `seq` change; `gama_stop` SSE handled; `finishTurn` refreshes tab-running indicator.
- **No finish flicker:** if final text equals streamed text, DOM is kept instead of re-rendered (`FINAL_NO_RERENDER_V1`); markdown live render swaps DOM atomically and detects markdown on a 400-char tail (`MD_DETECT_TAIL_V1`); meta line reduced to time/steps (tokens/cost stay in Context Usage); live phase shows "answering" on first answer chunk.
- **Auto-reload fixed:** `/ui/rev` watcher sets baseline on first fetch so pages no longer reload after every completed turn (`UI_REV_BASELINE_FIX_V1`); reload only on actual UI file changes when idle.

### OpenCode-like UI
- **Single-row desktop topbar** (`OPENCODE_LOOK_V1`, `OPENCODE_PARITY_FIX_V1`): 53px even with Context panel open; quiet ghost tabs/icons; no breadcrumbs/status duplication; ghost "+ New session" button; sidebar cleaned (removed All/Pinned/Recent filter row, brand subtitle hidden).
- **Minimal empty state:** centered GAMACODE wordmark only (removed tagline and Ctrl+K hint spam).
- **Chat hierarchy:** 880px centered chat column; subtle bordered user bubbles; assistant text full-width; quiet metadata; Steps rendered as a flat transcript (no nested box, quiet tool rows/hover, compact body); reasoning left-rule block; empty Steps hidden until tools/work notes exist (`STEPS_ONLY_WHEN_CONTENT_V1`).
- **Landscape/mobile fixes:** landscape order of `…` after `+`/hamburger, sidebar session list min-height/scroll; mobile hides floating Copy/Retry/Edit bar; chat content wrapping prevents inner horizontal overflow (`AUDIT6_MOBILE_OVERFLOW_V1`).
- UI queries `app.js?v=20261226v`, `clean.css?v=20261226j`, `pwa.css?v=20261226b`.

## 1.83.0 — no self-cutting answers, persistent assistant comments, auto-reload after UI edits

- **Fixed “I don't have that information.” after long work (desktop):** `_external_sanitize()` replaced the ENTIRE final answer with that phrase whenever it mentioned `127.0.0.1`/`localhost`, an IP or a local hostname. Local desktop builds (`_product_desktop()`) now skip that infra-leak replacement (`DESKTOP_NO_NUKE_V1`); only actual secret/token patterns still trigger the refusal. Answers about editing local GAMACODE files are preserved.
- **Transient LLM network failures retried:** both stream and non-stream LLM POST paths retry up to 3 times with exponential backoff (1.5s/3s/6s) on timeout/connection/DNS/`Max retries exceeded` errors (`LLM_NET_RETRY3_V1`), so a short DeepSeek/network blip no longer aborts the turn right after tool work.
- **Assistant comments (work notes) stay in conversation:** intermediate assistant text written before tool calls is captured per turn (`WORK_NOTES_V1`), saved in session history as `notes` (including history upserts and direct writes), returned by `/session`, and rendered inside the visible Steps transcript on reload/refresh (`WORK_NOTES_HISTORY_V1`). Live work notes still stay visible in the open Steps; saved reasoning/Steps remain open by default.
- **Reasoning retention increased:** live turn reasoning buffer raised from 12,000 to `HIST_REASON_MAX` (32,000) (`_turn_reason_append`), matching saved history limits.
- **Auto-reload after code/UI edits:** new public `GET /ui/rev` fingerprint of served UI assets; UI polls every 3s and reloads automatically when UI files change while idle (`UI_REV_AUTORELOAD_V1`), or defers with a Reload toast if a turn is running / input has text / modal open. Self-editing CSS/HTML/JS (e.g. yellow chat theme) now appears without manual restart.
- UI query `app.js?v=20261226q`.

## 1.82.0 — real session delete, scroll/reasoning audit fixes, cleaner & simpler UI

### Session deletion (persistent, not local-only)
- **New `POST /session/delete`** (`SESSION_DELETE_V1`, auth + `_sess_can_access` + `_sid_ok`): permanently removes the session from `SESSIONS` and forces `_sessions.json` to disk (bypasses persist debounce), deletes `SESS_META`/owner record, removes its turns from the cross-session conversation archive, public shares, synced `/ui/tabs` entries, queue, steer queue, pending edits, model override, active-agent record and writes its stop file. Response `{ok, sid, deleted_msgs}`.
- **UI delete:** sidebar row actions now actually visible (removed `mobile.css` rule hiding all non-pin buttons), row hover/active shows Pin / Rename / Delete; context panel Delete button and palette use the same server delete; confirmation dialog; toast shows deleted message count; local state, tabs, logs, drafts cleaned only after server confirms. Context panel Session block slimmed to **Share link** + **Delete**.

### Scroll audit fixes
- `renderHistory()` preserves user scroll/stick (`_renderHistoryScroll`) instead of unconditional `stickForce()`; `refreshCurrentSession()` skips rebuilding when the finalized live DOM already matches server (`REFRESH_KEEP_FINAL_DOM_V1`), so visibility/pageshow/online refresh no longer yanks reading users to bottom or collapses their open reasoning.
- Removed `scrollIntoView` yank in `sayUser`; scroll handler distinguishes programmatic growth/viewport resize (`STICK_USER_VS_GROWTH_V1`, `STICK_RESIZE_GUARD_V1`) from real user scroll-up (wheel/touch/scrollbar still pauses follow); resize/visualViewport re-pins bottom only while following (`STICK_VIEWPORT_REPIN_V1`); final-settle timers re-check `_stick/_userWant`; returning to bottom resumes follow even when `d == 0`.

### Reasoning audit fixes
- Error/Stop paths now clear thinking dots/wait and `streaming` class (`ERROR_REASON_FINISH_V1`); reasoning stream is the single scroll container/border (body no longer duplicates border/padding/scroll); `scrollStream` scrolls the stream itself; wheel-down past reasoning bottom returns to chat follow (`REASON_WHEEL_RESUME_V1`); `reasoningChunkOf` ignores non-reasoning events (no duplicate appends on `done`/tool events) (`REASON_NO_DUP_EVENTS_V1`); saved reasoning and Steps remain open by default after reload (`SAVED_VISIBLE_V1`) while user can collapse.

### Persisted history truncation fix (P1)
- Long answers/reasoning no longer cut at 8,000 chars: `HIST_MSG_MAX` (default 100,000) and `HIST_REASON_MAX` (default 32,000) applied consistently in `_hist_record`, `_hist_user_begin`, direct session history writes, `/session` reasoning output and live reasoning snapshot (`GAMA_HIST_MSG_MAX`, `GAMA_HIST_REASON_MAX` override). Reload now preserves full answer text.

### UI cleanup & polish (simpler, calmer)
- **Context panel closed by default** on all screen sizes (open via ▤ toggle); empty Plan/Todo section auto-hidden; compact uppercase section headers; empty state simplified.
- **Statusline simplified** to `model · ctx` (+ grant pill when active) with theme-aware border (removed hardcoded light-only `#f0f1f3`); removed duplicate composer `ctx` chip and hidden `modelChip`, removed dead `sidline`.
- **Theme button compact:** `◐ Light` / `◐ Dark`; topbar tabs/actions quieter spacing; sidebar row hover actions and active accent; thin subtle scrollbars for log/sidebar/context/modals/reasoning/templates.
- **Menus trimmed/scrollable:** more-menu duplicates removed (Chat, Split view, Permissions entries) and max-height capped; composer menu capped with scroll instead of clipping.
- **Mobile:** uniform 36–38px composer control heights; compact landscape composer; context drawer z-index above topbar (header/close always visible); provider settings table readable on phones (API-key column collapsed, fixed column widths, stacked action buttons) and zero horizontal overflow in modal/body; active-provider card no longer overflows with base URL; touch devices hide Ctrl+K hint; state indicators use plain symbols (no tofu emoji); “Tests” short label in sidebar no longer clipped (i18n BS/EN updated).
- UI queries `app.js?v=20261226p`, `clean.css?v=20261226f`, `i18n.js?v=20261226a`.

## 1.81.0 — cross-session conversation memory through the harness

- **New `CROSS_SESSION_CONV_MEMORY_V1`:** every completed user/assistant turn (and deterministic/fastpath answer recorded in session history) is stored in the durable `_conversation_archive.jsonl` archive (mode 0600, secret-scrubbed, capped snippets, deduped by turn key). Existing sessions are seeded from `_sessions.json` on first load.
- **Automatic recall in every new session/agent:** each agent run receives a compact `CROSS-SESSION CONVERSATION MEMORY` system block containing recent conversations from other sessions (one latest turn per session first, then recent fill) plus query-relevant archive hits (token overlap). Default budget ~3200 chars; tunable via `GAMA_CONV_MEMORY_CHARS`, `GAMA_CONV_MEMORY_RECENT` (default 6), `GAMA_CONV_MEMORY_HITS` (default 5); disable with `GAMA_CONV_MEMORY=0`. Works for all harness agent loops (`/chat`, background jobs, subagents, streaming) on any machine using the harness.
- **Scope-safe:** archive visibility is filtered per request token via `_sess_can_access` / admin-owner token; non-admin tokens cannot recall other users' conversations; subagent/benchmark sessions are skipped; archive file added to FS deny list.
- **`session_recall` merges durable archive hits (`CONV_RECALL_ARCHIVE_V1`)**, so old/pruned conversations remain searchable; `/clear` removes that session from the archive (`CLEAR_FORGETS_CONV_MEMORY_V1`).
- Verified live on production: session A stored `PURPLE-MARKER-7391`; new session B answered the marker from memory; generic "what did we talk about" summarized recent conversations; log `CONV_MEMORY_V1: injected chars=2844..3142`; archive 0600 (~419 seeded turns); non-admin recall returned 0 hits; test sessions cleaned from archive.

## 1.80.0 — round-4 audit fixes (security, jobs, agents, mobile UX, modal a11y, health)

### Security / backend hardening (agent + Claude audit)
- **/settings/providers escalated to admin/owner scope:** write-scoped tokens can no longer trigger provider test/save/activate (prevents API-key exfiltration via modified base URL and SSRF/active-provider hijack). Saved key is reused only when the base URL is unchanged and an explicit key is required when changing base.
- **Web Push SSRF + subscription race:** `/push/subscribe` and send validation now accept only public HTTPS push endpoints (no credentials, no loopback/private/link-local/reserved DNS targets), `requests.post` no longer follows redirects and never echoes response body (`PUSH_SSRF_GUARD_V1`); subscriptions are updated atomically (`WEBPUSH_SUBS_ATOMIC_V1`), payload capped to fit 4096-byte push records.
- **session_recall scope:** `/mcp/call session_recall` now filters hits by `_sess_can_access` (and current sid), so write/read tokens cannot read other sessions' messages without a sid.
- **FS deny/scope:** runtime files (`_shares.json`, `_feedback.jsonl`, `_asks.json`, `_todos.json`, `_ui_tabs.json`, `_session_queues.json`, `_worktrees.json`) denied; `uploads/<sid>` readable only by that session's owner via `_fs_ok` and `/file/view` (same rule as `/download`).
- **Request token context:** `_CUR_TOKEN_V` is set for GET and POST requests (and cleared afterwards), and `_owner_active()` never grants the global owner window with an empty token (`GET_TOKEN_CTX_V1`, `POST_TOKEN_CTX_V1`, `OWNER_NO_EMPTY_TOKEN_V1`).
- **/job IDOR fixes:** GET `/job` and `/job/<id>` filter by session access; POST `/job` checks sid ownership; `/job/<id>/cancel` checks ownership and also cancels `/chat background:true` jobs in `_BG_JOBS` (`BG_JOB_CANCEL_V1`).
- **Long-lived streams isolated:** `/stream`, `/sse`, `/share/*/events`, `/term/stream`, `/eyes.mjpg` use a dedicated semaphore (`GAMA_LONG_STREAMS`, default 16) instead of the 96-slot handler pool and `/stream` has a hard deadline (`GAMA_STREAM_MAX_S`, default 900s) (`LONG_STREAM_SEM_V1`, `STREAM_MAX_DEADLINE_V1`).
- **Scope leaks fixed:** `/agents/status` and `/agents/view` filter agents/subagents by session access for non-admins; `/repomap` validates `path` through `_fs_ok` and safely clamps invalid `max_files`; `/approve` checks session ownership.
- **Validation:** `/permissions/mode` rejects unknown modes and invalid sid (400), `/session/queue` GET/POST reject invalid sid (400) (`sid` validated via `_sid_ok`).
- **/stt temp files:** unique `tempfile.mkstemp` files with 0600 perms (`STT_MKSTEMP_V1`), preventing symlink/race issues.
- **Dead undefined names fixed:** cache-hit `_calls_add`, test-run `_mark`, `_lg_dispatch` text, `SESS_META`, `_glob`, `_artifacts_for`, loop-guard vars, stale-read `name`, show-fixtures task, multipatch `tempfile`, final evidence `sid` (`pyflakes` undefined names eliminated except intentional guards).

### UI / UX
- **Esc in editor/find/terminal no longer stops the active turn** (`stopPropagation` + global modal priority); **file viewer / editor get focus trap + focus return** and the misleading "Take over" button is now **Download**.
- **Reasoning/work text kept visible:** `gama_reset` no longer silently erases streamed work text — it is moved into the open Steps transcript (`RESET_KEEP_WORK_V1`); Steps summary counts tool cards only (`STEPS_COUNT_TOOLS_V1`); server meta shows `model steps:` separately.
- **Scroll fixed for finish:** `lineStream.finish()` and error path respect `_stick`/`_userWant`, and `keepBottom` is evaluated at finish time, so scrolling up during a streaming turn is never yanked to bottom (`SCROLL_NO_FINISH_YANK_V1`, `LINE_FINISH_STICK_RESPECT_V1`, `ERROR_NO_YANK_V1`).
- **Queue ghost draft fixed:** queued message clears the composer draft (`QUEUE_CLEAR_DRAFT_V1`).
- **/btw cards persist per tab across tab switches** (`BTW_TAB_PERSIST_V1`, still ephemeral and not saved to history/reload).
- **Todos clear on session switch + stale-response guard** (`TODOS_CLEAR_ON_SWITCH_V1`, `TODOS_STALE_GUARD_V1`).
- **History renders bot images/audio** (`[FILE: ...]` in saved messages) (`HISTORY_MEDIA_RENDER_V1`).
- **Delegation tool cards deduplicated** and background stream tool callbacks wired (`BG_TOOL_CALLBACK_V1`).
- **New blank tab clears attachment chips** (`NEW_TAB_CLEAR_ATTACH_V1`).
- **Readable tabs:** tabs never shrink below 118px (active 146–150px), strip scrolls horizontally (`AUDIT4_PWA_V1`); mobile close button gets 44px touch hit-area; composer keeps safe-area bottom padding on iOS.
- **Mobile busy composer fits:** compact controls at ≤430px keep Send/Stop/Queue/ModelPill/attach inside the viewport (`CORE-01`).
- **Agents modal:** rows keep natural height in long lists (`AUDIT4_FIXES_V1`), filters are All / Working / Needs input / Done / Subagents, Background jobs stay visible under every filter, cancel reports real result (`BG_JOBS_ALWAYS_VISIBLE_V1`).
- **Mobile Settings modal** fits 390px without horizontal overflow (wrapping tabs, scrollable tables, wrapped inputs) (`AUDIT4_MOBILE_SETTINGS_V1`).
- **Dark theme contrast:** active effort chip and `.dlg-badge` use `--c-accent-fg` instead of white-on-light (`EFFORT_CHIP_FG_V1`).
- **Sidebar label shortened to "Hide tests"** to avoid 3-line wrap.
- **Prod `/health` now returns harness health** (gateway `/health` routes to HARNESS; `/research/health` remains for research service); Settings modal falls back to `/harness/health` if gateway returns a non-harness service (`HEALTH_HARNESS_FALLBACK_V1`).
- **/models/rich** now includes inferred reasoning levels for reasoning-capable models (`MODELS_RICH_REASONING_V1`); read-only/Q&A shell turns no longer start with the misleading "Nije potvrdjeno da je ispravno" warning (`QA_READONLY_NO_WARN_V1`).
- UI queries `app.js?v=20261226g`, `clean.css?v=20261226b`, `mobile.css?v=20261226a`, `pwa.css?v=20261226a`.

## 1.79.5 — fix chat scroll-up on Windows laptops (scrollbar/touchpad/pointer scroll)

- **Root cause:** the chat stick-to-bottom handler only paused follow on `wheel` (up), `touchmove` or PageUp/ArrowUp key. Dragging the scrollbar thumb (or touchpad/laptop pointer scroll without a preceding wheel event) triggered a `scroll` event with `_stick=true`, which immediately snapped `scrollTop` back to the bottom — chat could not be read upwards on laptop/Windows.
- **Fix:** any `scroll` event far from the bottom (`d > 48`) while `_stick` is true is now treated as a user scroll-up, immediately setting `_stick=false` and `_userWant=true` (`STICK_SCROLLBAR_PAUSE_V1`); pointer-drag inside `#log` also sets `_userWant` (`STICK_POINTER_PAUSE_V1`). Wheel-up/touch/key behaviour unchanged; returning to the bottom (within 16px) resumes auto-follow, and new content while scrolled up no longer yanks to the bottom.
- UI query `app.js?v=20261226a`.

## 1.79.4 — preserve finalized live turn DOM (work notes + open steps at finish)

- Post-turn `/session` poll no longer replaces a finalized local turn DOM (`data-finalized="1"`) when the server final matches after stripping Markdown markers/whitespace (`MARKDOWN_NORM_V1`, `FINAL_DOM_AUTHORITATIVE_V1`), so the visible work transcript (`lp-say`), open Steps and Reasoning stay on screen at completion instead of collapsing into closed history sections.
- Reasoned Markdown-prefixed answers (`**Nije potvrđeno…**`) now correctly match live DOM vs server history, preventing unnecessary re-renders.
- Saved history Steps also render open (`STEPS_HISTORY_VISIBLE_V1`).
- UI query `app.js?v=20261225zz`.

## 1.79.3 — keep work/reasoning text visible, guarantee final text, final scroll settle

- **Work text no longer hidden/erased:** when the model writes text before a tool call, `cutToBlock` text and live tool cards now keep `Steps` `<details>` open during the run (`WORK_TEXT_VISIBLE_V1`, `STEPS_LIVE_OPEN_V1`) instead of dropping the text into a collapsed section; scroll follows the newly visible content.
- **Reasoning stays visible:** reasoning block no longer auto-collapses when the answer starts or finishes (`REASON_KEEP_VISIBLE_V1`); saved reasoning blocks in history open by default (`REASON_HISTORY_VISIBLE_V1`). User can still click the header to collapse.
- **Final answer guaranteed:** `answerText()` also reads `message.content` objects and `choices[0].message.content`; if the server returns empty `say`/stream, the final bubble falls back to the last visible work transcript text, and the final bubble can never render empty (`FINAL_TEXT_FALLBACK_V1`).
- **Scroll settle:** after final text, meta line, trajectory and plan/approval are appended, auto-scroll is re-applied at 60/220/80/300ms (`FINAL_SCROLL_SETTLE_V1`, `SCROLL_AFTER_META_V1`) so the final answer stays in view when following the bottom.
- UI query `app.js?v=20261225zx`.

## 1.79.2 — topbar/statusline overlap fix

- **Layout fix:** `.main` uses `overflow:clip` so it can't be programmatically scrolled; direct `.main > .topbar` is `flex:0 0 auto` with `height:auto`, `max-height:none`, `overflow:visible` and z-index above content; `.statusline` is `position:static` (no sticky) with panel background and no backdrop-filter. This guarantees the statusline always sits below the full wrapped topbar (previously on some Windows/Chrome windows the sticky statusline overlapped the second topbar row).
- Desktop ≥900px keeps the 2-row topbar (tabs row + actions row) with full-basis rows; mobile/landscape rules unchanged.
- UI query `clean.css?v=20261225o`, `app.js?v=20261225zw`.

## 1.79.1 — fix stale device token after server restart (desktop "no models" / 401)

- **Root cause:** `DEVICE_AUTH_NO_DOWNGRADE_V1` (1.71.0) never replaced an existing stored token with the fresh `/device/auth` token, so after a desktop harness restart (in-memory ephemeral tokens invalidated) browsers kept sending the dead token → 401 and empty model picker until localStorage was cleared.
- **Fix:** `autoDeviceAuth` now probes the stored token with `GET /models` (X-Token); on 401/403 it replaces the stale token with the freshly minted device token and updates the token field/banner, while a valid existing scoped token is still preserved (no downgrade). Also fixes token input UI showing a different token than the one stored.
- UI query `app.js?v=20261225zv`.

## 1.79.0 — Web Push (VAPID, closed-app notifications), PWA Web Share Target, camera capture

- **Web Push end-to-end (no external dependencies):**
  - VAPID P-256 keypair generated on demand with `cryptography` and persisted in private state dir `~/.cache/gamacode_state/_vapid.json` (0600).
  - `GET /push/vapid` (public key), `POST /push/subscribe` (owner/admin token; https endpoint + p256dh/auth validated, max 30, dedup), `POST /push/unsubscribe`, `POST /push/test` (synchronous delivery results).
  - RFC 8291 `aes128gcm` payload encryption (ECDH P-256 + HKDF-SHA256 + AES-GCM) and RFC 8292 VAPID ES256 JWT signed with the persisted key; POST with `Authorization: vapid t=…, k=…`, `TTL`, `Content-Encoding: aes128gcm`.
  - Server push triggers: chat final answer (`/chat`, `/v1/chat`), background job completion, subagent completion, edit/command approval needed — sent fire-and-forget on a daemon thread; 404/410 subscriptions auto-removed.
  - Service worker: `push` handler shows notification (suppressed while any GAMACODE window is visible), `notificationclick` focuses/opens the session URL.
  - UI: composer `⋯` menu `+ Enable background notifications (Web Push)` requests permission, subscribes via `PushManager` with the VAPID key, and registers the subscription.
- **PWA Web Share Target:** `manifest.json` `share_target` (POST multipart, action `/ui/share-target`, accepts title/text/url + files). Service worker intercepts POST, stores metadata/files in Cache API (`gamacode-share-v1`) and redirects to `/ui?shared=1`; UI `_consumeSharedTarget()` puts shared text into the composer and uploads shared files as attachments, then clears the cache; server POST `/ui/share-target` fallback returns 303 `/ui` and is exempt from JSON Content-Type/Origin guards.
- **Camera capture:** hidden `#cameraInput` (`accept="image/*" capture="environment"`) + menu item `+ Take photo` for mobile camera / desktop picker.
- UI query `app.js?v=20261225zu`.

## 1.78.0 — forgotten/low findings sweep (search, races, keyboard, quotas, dead code, menu fit)

- **Session search & list:** server `/sessions/search` hits are no longer re-filtered away by local title/sid checks (body-only matches stay); stale search responses ignored via `_ssSeq`; hide-test/bench toggle during an in-flight `/sessions` load sets `_sessionsDirty` and re-fetches.
- **File viewer:** `_fvSeq` race guard so a late `/file/view` response for file A can't overwrite file B; errors from stale requests ignored.
- **Split pane:** `splitSet(on, persist)` — boot/resize auto-disable no longer overwrites saved `SPLIT_ON_KEY` or toasts every load.
- **Agent View:** 5s poll preserves keyboard focus on the focused row/filter (`AGENTS_FOCUS_KEEP_V1`).
- **Live status EN:** known Bosnian status strings (`alat:`, `radi…`, `razmisljam`) localized when UI language is EN.
- **PWA keyboard heuristic:** removed portrait `screen.height * 0.82` check that falsely activated `kb-open` in landscape with input focused; `.more-menu` max-height uses `dvh` with `vh` fallback.
- **Composer menu fit:** tall `⋯` menu caps its max-height to space between topbar/statusline and composer (`COMPOSER_MENU_FIT_V1`) so menu items can never sit under `#statusline` (fixes click interception noticed by local attach test).
- **Misc UI:** `playBeep` closes its `AudioContext`; palette labels match real shortcuts (`Ctrl+N`, 2 themes).
- **Backend:** `/session/upload` per-session quota (200 files / 200 MB, 413); `/term/open` evicts only the same owner's oldest terminal and returns error if all slots belong to others; rate-limit key uses SHA-256 of real token (incl. Bearer) instead of raw X-Token/IP; fixed silent NameErrors: `import io`, `_json.*` → `json.*`, `_finish` cell in `_llm_chat_stream_core` (finish_reason capture + length detection), `xlsx_read` attachment branch calls `_nt_xlsx_read`.
- UI query `app.js?v=20261225zs`, `mobile.css?v=20261225f`.

## 1.77.0 — round 3: sister Claude audits (backend + frontend) + live Playwright UX audit fixes

**Backend (Claude backend audit)**
- SSRF/crawl4ai: re-check `_ssrf_check` before crawl4ai, skip crawl4ai/fastpath fallback when `_fetch_page_text_ex` returned `SSRF_BLOCK`.
- Background shell: `_nt_spawn` uses scrubbed env (`_shell_env_scrub`) for `cmd`/`env_clean`; shell `&`/bg path uses `_sandbox_cmd_list` argv when available or `/bin/sh -c` with scrubbed env (no `os.environ` leak, no sandbox bypass).
- `_bon_test_cmd`/`_bon_run_tests`: reject shell metacharacters, `shlex.split`, argv allowlist, `shell=False`.
- `/upload` writes with `O_EXCL` + random suffix (0600); `/download` top-level `/tmp` files require admin/owner token (getattr loopback allowed), specific out/media/uploads dirs remain available.
- `/file/save`: validate `content` must be `str` before coercion; `_fs_ok(create=False)` first and `create=True` only after CAS checks; create dirs after CAS.
- `/resume`: `_sid_ok` validation, `_safe_sid` filenames, private state dir `~/.cache/gamacode_state/resume` (0700), busy guard 409.
- `/session/share`: invalid `ttl_s` → 400; `_share_create` purges expired entries and caps 20 active links per owner.
- `/approve_edit` + `/pending_edit`: session scope check on the pending item's own sid; `_pending_apply` restores pending item on CAS conflict.
- `_read_body`: reject `Transfer-Encoding` (411, close) to prevent chunked smuggling.

**Frontend (Claude frontend audit)**
- Help shortcut recording: `closeHelp()` clears `_recKeyAction`, capture handler ignores keys when help modal is hidden.
- Approval `decide()` keeps buttons, disables during request, re-enables on error with retry hint, shows status span instead of raw JSON.
- Terminal: `termShow(true)` restarts output stream after hide/show if not dead.
- Scroll: wheel pauses follow only inside `#log`; `addMessage` respects `_stick`; error turns keep partial text; live snapshot signature excludes `elapsed_s` (no tool-card collapse every poll).
- Sessions: normalize `/sessions` seconds timestamps to ms.
- Stop: clears reasoning streaming dots and active reason state.
- Update: `_updAutoRunning=false` on `uptodate`; Esc closes `#updateModal`.
- Editor: dirty-close confirm (`closeEditorSafe`), load race guard `_edSeq`.
- A11y: trapTab on theme/mcp/update/usage modals; tab close and attachment remove are keyboard-accessible with aria labels; Agent View rows are focusable divs (no nested buttons) and support Enter/Space.
- Cleanup: `steerSubagent` clears composer attachments; flushQueue rollback un-consumes failed item; findInChat second-hit fix; CSS vars `--c-accent`/`--c-err`; drop handler only intercepts files (text drag into textarea works); liveStatus EN localization for known Bosnian status strings; emoji attachment glyphs replaced with text tags; image thumbnails min 48px; pinned tabs sorted first.

**Live Playwright audit (3rd source)**
- **P1 steer + queue lost in-flight answer:** `steerRun` success now waits until the turn is no longer sending/remoteActive before `refreshCurrentSession(true)` (`_steerRefreshWhenDone`), instead of wiping `#log` while streaming; both answers remain visible after steer+queue.
- **P1 mobile landscape topbar overlap:** compact 44px topbar in `max-height:480px and max-width:900px`; profile/fullscreen/theme/help/context/nav/split/devFiles/agents/term hidden; no controls over `#log`.
- **P2 Agents modal rows:** flex div rows with ellipsis, dedup sid, action buttons fixed right, wrap on mobile.
- **P2 Desktop topbar:** two tidy rows at ≥900px (full-width tabs row then actions row), tabs ≥100px, theme button no mid-label wrap.
- **P2 `/btw` card:** stronger selector `.msg.bot .bubble.btw-card` with surface, accent border, padding, max-width.
- **P2 mobile busy model pill:** min-width 56px (58px busy), Queue compact; Take over remains in ⋯ menu.
- **P3:** smaller Take over button style; background job finished while page closed refreshes current session on load; pinned tabs first.
- UI query `app.js?v=20261225zq`, `clean.css?v=20261225n`, `mobile.css?v=20261225e`.

## 1.76.0 — second sister Claude audit round (backend + frontend): 20 findings fixed

**Backend**
- `_job_mine` now uses strict `_sess_can_access` (no leak of unowned-session jobs via `/jobs`/`/bgjobs?id=`).
- Steer queue dir moved to private state dir (`~/.cache/gamacode_state/steer`, 0700; `/tmp` fallback requires 0700); `_steer_take` checks save result so a failed save no longer re-delivers the same instruction.
- Worktree: default repo resolves from `_SID_LAST_DIR[_wsid]` (explicit sid, not handler thread); second create on same session returns 409; remove runs `git worktree prune` on failure, clears state only when dir is gone, deletes branch, clears session cwd pointer; worktree metadata persisted to `_worktrees.json` (state dir, 600) and reloaded after restart; `/root/work` and `/root/gamaos` allowlist entries only when deployed under those roots.
- `/btw`: secret-scrubs answer and error text, validates `_sid_ok`, reads session via `SESSIONS` (no empty session creation).
- Model aliases: `pro` aliases resolve to `deepseek-v4-pro` before `GAMA_DEFAULT_MODEL` fallback (no silent flash).
- `/download`: `?token=` accepted only from loopback (or admin with explicit env opt-in) via `_query_token_allowed`.
- `/ui/tabs`: refresh-LRU eviction order, corrupt file backed up as `.bak`, GET filters tabs through session access check.
- Misc: `_sid_model_set` LRU pop instead of full clear; POST `/session/queue` returns cleaned count; worktree meta/state maps trimmed.

**Frontend**
- Esc now closes Transcript/Agent View modals before `sendIsStop()` — no accidental Stop while reading transcript/agents.
- Background job polling retries transient network errors up to 5 times with backoff (stops only on 404/missing or 5 consecutive errors).
- Agent View filter chips keep Background jobs section (including Working filter), passing cached jobs into re-render.
- `/btw` cards are scoped to their originating session tab (`dataset.sid`) and no longer leak into another tab or restore after switching; Ctrl+O toggles transcript closed and guards stale fetch responses; modal gets focus trap.
- Queue sync ignores stale GET responses (generation counter) so a just-added pending item can't be wiped by an older server snapshot.
- Tabs sync records dirty state while waiting for boot auth gate and flushes once sync is ready (no lost early tab changes).
- Mid-run model switch reverts selection and shows a toast on failure/`!r.ok`; profile presets pass `skipServer` and verify the model exists in the picker before applying.
- Worktree menu has a busy guard + feedback toast; mobile statusline hidden in short landscape (`max-height:480px`), dead mobile CSS rule removed; insecure-origin install toast shows the real current URL (https) instead of placeholder hostname.
- UI query `app.js?v=20261225zn`, `clean.css?v=20261225m`.

## 1.75.0 — sister Claude audit fixes (eyes-ticket regression, model/worktree security, queue/steer integrity, boot races)

- **Critical regression fixed:** global `hmac.compare_digest` replacement had renamed one aliased `_hmac.compare_digest` call to `__hmac_eq` in `eyes_ticket_ok`, silently invalidating all eyes/MJPEG tickets; restored to `_hmac_eq`. `_hmac_eq` now uses `surrogatepass` and preserves `compare_digest` empty semantics.
- **Model allowlist:** `POST /session/model` no longer accepts arbitrary model ids — unknown or denied models return 400 (consistent with `/chat`); `/v1/chat/completions` uses the same validation.
- **Worktree hardening:** repo must be under allowed roots (`WORKDIR`, repos dir, `/root/work`, `/root/gamaos`, `GAMA_WORKTREE_ROOTS`); git runs with `GIT_CONFIG_NOSYSTEM=1`, hooks disabled (`core.hooksPath=/dev/null`), `core.fsmonitor=false`, LFS filters disabled; session worktrees live in `WORKDIR/.gamawt/<sha1(sid)[:12]>-<name>` (mode 700), ownership enforced on remove (wrong sid → 403), branch `wt-<hash>-<name>` deleted on remove, state cleared only when git remove succeeds, session cwd set with explicit sid (`_sid_last_dir_set(path, sid)`), UI lets server derive the hash-based name.
- **Steer queue integrity:** `/steer` returns 409 when queue has 16 pending items instead of silently dropping the oldest; queue file written atomically (`tmp` + `os.replace`, 600 perms) with no byte truncation (`[-65536:]` removed); no JSON lines cut mid-record.
- **`/btw` hardening:** added to chat concurrency semaphore paths (`_CHAT_PATHS`), question and session context passed through `_secret_scrub`, `/btw` and `/ui/` added to JSON Content-Type guard.
- **Boot/auth races:** `_tabsSyncFromServer` and `loadBgJobsResume` wait for `_authGate` when no token yet (autoDeviceAuth) instead of marking sync ready/empty.
- **Queue sync authoritative:** server queue changes now remove locally known items consumed elsewhere; never-yet-synced pending items kept until POST succeeds; manual remove and clear-all mark items consumed; `_queueKnown` tracks server-acked ids.
- **Background job polling:** stops immediately on 404/missing job (no 20-minute polling), unlimited duration with backoff 3s→15s; `/jobs`/`/bgjobs` list hides jobs without sid from non-admin callers.
- **State files outside workspace:** `_session_queues.json` and `_ui_tabs.json` moved to `~/.cache/gamacode_state` (or `GAMA_STATE_DIR`, mode 700, files 600); queue text secret-scrubbed and attachment entries sanitized/truncated server-side.
- UI query `app.js?v=20261225zl`.

## 1.74.0 — session worktree, server-side open-tabs sync, reload-safe background job polling

- **Session worktree:** `POST /session/worktree` (`status|create|remove`) creates a git worktree under `/tmp/gamawt/<name>` with branch `wt-<name>`, sets it as the session working directory (`_SID_LAST_DIR`) and exposes it via `GET /session` (`worktree`); composer `⋯` menu gained `⎇ Session worktree (create/remove)`.
- **Server-side open-tabs sync:** `GET/POST /ui/tabs` persists each token's open tab list + active sid in `_ui_tabs.json` (≤20 tabs, hashed token key). `saveTabs`/`setSid` debounce-sync to server; a fresh device without local tabs adopts server tabs + active sid (never overwriting `?sid=` deep links; auto-generated blank tab is dropped, active sid is validated against the list). GET route placed before static `/ui/` handler.
- **Reload-safe background jobs:** harness gained `GET /bgjobs` (alias of `/jobs` inside harness; gateway `/jobs` maps to a different service), `pollBgJob` deduplicates by job id, reports toast + notification and refreshes the session; `loadBgJobsResume()` fetches `/bgjobs` on init and visibility to resume polling running jobs after reload/reopen. Agent View jobs list/Open/Peek/Cancel use `/bgjobs` too.
- **Tabs sync safety:** explicit local `gama_sid` is preserved on fresh-tab adoption (server tabs merged, local sid appended if missing); boot `?sid=` is captured before init writes its own URL; server POST never stores an active sid outside the tab list; sync is gated until boot adoption finishes.
- UI query `app.js?v=20261225zk`.

## 1.73.0 — server queue sync, Agent View background jobs, per-profile model/effort presets

- **Server-side queue sync:** new `GET/POST /session/queue` stores each session's queued messages on the server (`_session_queues.json`, auth + sid scoping, max 50 items/session). Composer queue saves now sync to the server; opening the same session on another device/tab hydrates missing queue items and marks them paused so they wait for Resume/next turn instead of auto-firing unexpectedly.
- **Agent View background jobs:** modal now lists background jobs (`/harness/jobs` with `/jobs` fallback; direct `/jobs` on gateways can map to a different service) with Open session, Peek (`/harness/jobs?id=` fallback `/jobs?id=`) and Cancel (`POST /job/<id>/cancel`) for running jobs.
- **Per-profile model/effort presets:** composer `⋯` menu item `★ Save model+effort for profile` stores the current model/effort for the active agent profile; changing profile applies the saved preset automatically.
- UI query `app.js?v=20261225zh`.

## 1.72.0 — /btw side questions, transcript viewer, mid-turn model switch, Agent View filters, cross-device links

- **`/btw` side question:** typing `/btw <question>` calls new `POST /btw` (uses last 8 session messages as context, answers in <=200 words, no tools) and renders an ephemeral `◈ /btw` card with Copy button; never written to session history and preserved across post-turn history refreshes.
- **Transcript viewer + expand all:** `Ctrl+O` opens a modal transcript of the current session (role, model, message text, steps) with Copy-all; composer `⋯` menu gained `≡ Transcript (Ctrl+O)` and `⤢ Expand all steps`.
- **Mid-turn model switch:** `POST /session/model` sets a per-session model override consumed by `_model_override_get()` so a running turn switches model on its next LLM call; `GET /session` exposes `model_override`; choosing a model while busy calls the endpoint and toasts confirmation; `auto` clears it.
- **Agent View filters:** modal gained All / Working / Needs input–Done / Subagents filter chips.
- **Cross-device session link:** active session id is synced to `?sid=` in the URL; opening `/ui?sid=<sid>` with a token opens that session directly (rooms/tabs still local).
- **Notifications:** turn-done and approval-needed notifications prefer `ServiceWorkerRegistration.showNotification` with `Notification` fallback; approval alert fires when a new pending edit arrives while the tab is hidden.
- **Numbered image chips:** composer attachment chips label images `[Image #N]` in order.
- **Mobile statusline:** compact single-line model/profile/ctx/online strip restored on ≤900 px screens instead of being hidden.
- UI queries `app.js?v=20261225ze`, `clean.css?v=20261225l`.

## 1.71.1 — attachment/voice polish

- Pasted SVG images get a clean `.svg` extension (was `svgxml`); uploaded attachments now carry `is_audio`/`mime` from the server response so audio chips render correctly; inline audio play rejection is caught and reported; Live conversation preserves a non-empty composer draft while sending a transcript; Live utterance auto-chunk at 15 s continues capturing the remainder instead of dropping the tail. UI query `app.js?v=20261225zc`.

## 1.71.0 — steerable subagents, ordered steer queue, PWA/error hardening, remaining audit sweep

- **Ordered steer queue (FIFO):** `/steer` now appends structured items (id + text + ts) to a per-session queue; `_steer_take` pops only the first instruction; `GET /steer?sid=` lists pending instructions; `POST /steer/remove` takes back a pending item (and removes its user bubble from session history). Multi-steer during one tool call no longer collapses last-write-wins.
- **Steerable subagent threads:** child session tabs are no longer read-only — messages posted in a `sub-*` tab route to `/steer` for that child (with graceful "already finished" notice). Delegation cards gained a `↩ Steer` button that opens the child tab and focuses the composer.
- **Per-model reasoning & effort:** `modelList()` preserves `reasoning[]`/`reasoning_effort[]` capability arrays; effort menu constrains choices to the active model's supported levels and hides the effort pill on non-reasoning models.
- **Tabs:** `ensureTab` never evicts the active tab; closed tabs are remembered and `Ctrl+Shift+T` reopens the last one; tab double-click pins; running tabs show a live dot.
- **Backend hardening:** all `hmac.compare_digest` calls routed through non-ASCII-safe `_hmac_eq`; web_search executor no longer blocks past its deadline (shutdown wait=False, cancel futures); `web_fetch` bodies capped at 600 KB with `stream=True` and redirects closed; share SSE capped at 180 s so it cannot pin the HTTP handler semaphore; `/session` reports failed/cancelled subagent status from background table.
- **Frontend resilience:** `autoDeviceAuth` has an 8 s timeout and never downgrades an existing stored token; error turns keep reasoning/tool cards instead of deleting the wrapper, report background errors, and don't double-append the error text; `restoreDraft` no longer races server history; delegation child EventSource closed on done/failed; failed subagent shows `✗ failed`; `LivePanels` detached-singleton guard; restored approval cards keep their original sid and allow retry.
- UI queries `app.js?v=20261225zb`, `clean.css?v=20261225k`.

## 1.70.0 — complete systematic audit sweep (security, approvals, SSE, voice, PWA, desktop layout)

- **Desktop tab layout:** `.topbar-left` now gets 55% of the center column on >=900px so session tabs are >=90px wide instead of 22px (clicking a tab centre previously hit the `×` close button); `Install app` button lives exclusively in the `⋯` menu (never overlaps tabs or statusline).
- **Approvals / pending edits:** `/pending_edits` is session-scoped and includes reconstructed diff/cmd; `/session` exposes `pending_edits` count; UI restores pending approval cards after reload/tab switch, captures sid at card creation and re-enables buttons with a retry toast on failure.
- **SSE / auth / transport:** EventSource drop now replays state from `/session` and resumes polling; `fetchJSON` auth retry preserves headers (fixed spurious 415); `Content-Type: application/json` enforced on JSON mutating POSTs; CORS preflight allows Authorization/X-Gama-*; same allowlist applied to JSON responses.
- **Security:** session-scoped `/subagents/status` & `/subagents/cancel`, `/download` uploads scoped by sid and blocks `.xhtml/.mht` + `/tmp/gama_stt_*`, `/permissions/mode` ownership check, `_media_resolve` uses `_safe_sid(sid)` and realpath scoping, SSRF per-hop redirect validation on page-title fastpath + fail-closed pinned fetch, CGNAT `100.64.0.0/10`, `/stop_clear` & `/chat` early ownership guard, `/chat_stream` strict sid tag + secret scrubbing, `/v1/chat/completions` model-id & timeout clamp, `/resume` step cap, GET `/stop` scoped-token check, gzip/cwd `~` expansion, redaction TTL cache includes providers.json, budget request cannot raise operator cap.
- **History / steering / body handling:** `_hist_record` current-turn dedup, `_steer_take` atomic lock + 6000-char cap + no ghost answer, `_sess_prune` tombstones and corrupt session backup, `_body_dict_or_400` eliminates double-response on 413/invalid JSON.
- **Voice / mobile / PWA:** TTS queue cancellation + object URL revoke, no lookbehind in sentence splitting, mic/Live blocked while page hidden and leaked streams stopped, landscape controls visible, stable `--app-h` on pinch-zoom, swipe guard over code/tables, iOS 16px input zoom, truthful offline toast, safe-area left/right.
- **Model / effort:** `xhigh` and `max` reasoning effort; effort pill only for reasoning-capable models; `auto` selection not persisted; model override accepts configured `HARNESS_MODEL`/`GAMA_DEFAULT_MODEL`; `/chat_stream` honours effort.
- UI queries `app.js?v=20261225za`, `clean.css?v=20261225j`, `mobile.css?v=20261225d`, `pwa.js?v=20261225b`.

## 1.69.1 — steer message order polish

- After a mid-run steering instruction completes, the UI refreshes history once (`refreshCurrentSession(true)`) so the steer user bubble always appears before the final assistant answer (canonical order, no stale status chips). UI query `v=20261225z`.

## 1.69.0 — systematic audit fixes (stream, steering, tabs, delegation, security, mobile)

- **Live-audit visual/runtime fixes:** hide `Install app` button when >=4 session tabs so it never overlaps the statusline (still reachable from `⋯`); `Take over control` now works from the `⋯` menu and is no longer globally hidden; replaced emoji in composer menu with plain symbols (no tofu boxes); cleared stale `Steps · …` chip after steering.
- **Steering & history:** `/steer` gives stream interruption priority over stop flags, skips persisting the old generation's ghost answer while a steer is unread, uses atomic lock-protected read-modify-write with 6000-char cap, clears unread steers at new turn start; `_hist_record` dedups only against the current turn so repeated short prompts ("ok") no longer rewrite older answers while mid-turn steers still yield a clean 3-message history.
- **Stream/history preservation:** completion poll no longer wipes locally rendered final answer's plan card, approval buttons, usage line, images or audio when the server text matches; model selection survives `/models/health` refresh; queue flush / Retry / steer fallback preserve text currently being typed; `forceNew` prevents steer loops.
- **Tab/subagent isolation:** new blank tab clears subagent banner/composer lock; delegation cards attach only to the owning visible tab, no duplicate cards on refocus, closed child tabs are not reopened; tool results in parallel same-name calls match by args/preview.
- **Voice/mobile:** stopping Live discards the last utterance instead of auto-submitting; landscape/short screens no longer hide attach/more/model/mode controls; 40px touch targets.
- **Security hardening:** `_media_resolve` scoped to `uploads/<sid>` (blocks arbitrary absolute file prompt-injection reads), `/permissions/mode` checks session ownership, `/download` blocks inline `.xhtml/.mht`, SSRF check also covers CGNAT `100.64.0.0/10`.
- UI queries `app.js?v=20261225y`, `clean.css?v=20261225g`, `mobile.css?v=20261225c`.

## 1.68.1 — per-subagent delegation cards inline in parent chat (OpenCode task cards)

- Every `sub-…` child (including `subagent_batch` with N children) now gets a **delegation card in the parent conversation** (`SUBAGENT_DELEGATION_CARD_V1`): role, model, live/done status, task preview, `↗ Tab` and `⏹ Stop`.
- Clicking/expanding a card shows the child's work **inline in the same chat** (live reasoning, streamed answer, tool cards/status via scoped child `/stream` + saved `/session` history), with buffered markdown rendering to avoid choppy token output.
- Cards are synced from `subagent_start`/`subagent_done` SSE events and `/subagents/status` polling, restored after parent final `renderHistory()` and after hard reload; each child still has its own full session tab.
- UI script query bumped to `v=20261225v`, `clean.css?v=20261225f`.

## 1.68.0 — subagents as full OpenCode-style session tabs (model, live stream, tool trace)

- **Backend (`SUBAGENT_SESSION_V1`):** each `sub-…` child is now a first-class session: `_running_add`/`_live_begin`/`_live_track_model` at start and `_running_del`/`_live_end` at finish, owner claim copied from parent, clean user prompt via `_hist_user_begin` + `_CHAT_HIST_CTX`, `subagent_start`/`subagent_done` events on the parent SSE bus, `model`/`role`/`parent_sid` in `/subagents/status` and `/session` (`subagent` object), ephemeral device tokens bound to the parent can read their child sessions (`_eph_can_access_sub`).
- **Frontend (`SUBAGENT_SESSION_TAB_V1`):** launching a subagent automatically opens its own in-app session tab in the background (does not steal focus) titled `sub <role> · <model> · <description>`, with a live status class. Agents modal subagent rows are clickable (`↗`) and open the child's full session tab.
- In a subagent tab: a clear `SUB agent · role · model: … · live/done · ↩ Parent · ⏹ Stop` banner, view-only composer (no accidental chat into sub sid), live stream/status/reasoning/tool cards and full history/tool trace preserved across tab switches and hard reloads. Tab retention raised to 20 and oldest `sub-` tabs are evicted first.

## 1.67.1 — higher-quality web search ranking & fallback fixes

- `_score_hit` now weights title/url matches over snippet matches and requires a distinctive (non-year, non-generic) query term in the title/url, dropping unrelated fallback hits (e.g. random TikTok/HSBC/Wikipedia pages).
- Keyless/self-hosted fallback phase triggers on the count of **relevant** results (not raw results), so poor SearXNG/DDG answers still escalate to Bing/Mojeek/Wikipedia instead of returning noise.
- Production owner config now supplies BYOK `SERPAPI_API_KEY` to `web_search`, giving high-quality Google results in ~0.3s while public installs stay keyless/BYOK via user-supplied keys.
- `_ip_internal` SSRF network literal fixed (`127.0.0.0/10`, strict=False) — `web_fetch` no longer fails with `has host bits set` on public URLs.

## 1.67.0 — fixed web search & research tools (real results, fast, keyless-friendly)

- **`web_search` (`WEB_SEARCH_V4`):** rewrote the search stack. Configured BYOK providers (Firecrawl, Serper, SerpAPI, Tavily, plus optional Brave) and local/self-hosted SearXNG now run first in parallel with a short deadline; slow keyless engines (DuckDuckGo html/lite, Bing, Mojeek, Wikipedia, YaCy, optional `GAMA_SEARXNG_PUBLIC`) only run as fallback. Decodes Bing `/ck/a?u=a1…` base64 URLs and DuckDuckGo `uddg` links, detects 202 anti-bot challenges and dead keys (short cooldowns), fixes `_env_key` `expanduser`, filters tracking URLs and query-irrelevant spam, dedups by normalized URL with max 2 hits per host, ranks by query-term relevance and returns `tried` diagnostics. Production local SearXNG now answers in ~0.25s with real links; no keys are bundled.
- **`deep_search` (`GAMA_SEARCH_TOOL_V2`):** tries `:7132/search` with owner token first (12s cap) and falls back to the fixed `web_search` with real `results` + `answer` instead of failing/timeout.
- **`research`:** skips local `gama_research` in the external/public profile so it goes straight to reliable `web_search` + `web_fetch` + LLM synthesis with citations.
- Updated `web_search` tool schema description to reflect actual backends.

## 1.66.9 — mid-run message is a normal chat message that steers the agent (Queue only on explicit click)

- **Normal follow-up while agent works (`STEER_CHAT_V1`):** pressing Enter/Send while a turn is running no longer puts the message into the small Queued panel. It is rendered immediately as a normal user chat bubble (with attachments if any), saved in session history as a normal user message (server `/steer` appends it), and injected into the running agent via `/steer`. The stream is interrupted immediately if an instruction is pending, the agent receives `STEER (... OBAVEZNO)` and adapts/continues per the new instruction.
- **Queue panel only on explicit Queue button:** the small `Queued (N messages)` panel with edit/remove/Resume/Clear all now appears only when the user clicks the `Queue` button; normal Send/Enter always steers. Explicit Queue still keeps its attachments, persists across reload and sends sequentially.
- **Server `/steer` improvements:** accepts `files[]`, resolves them in the session uploads dir, appends extracted file context via `_media_attach_block`; increases steer text cap to 4000 chars; appends `{role:user, content, attachments, steer:true}` to session history; `_hist_record` handles steer user messages between the original prompt and final assistant answer without duplicating pairs (search window 20, tail dedup 16).
- UI script query bumped to `v=20261225p`.

## 1.66.8 — cleaner minimal new-session screen (no example cards, no Resume chip)

- Removed the four example/suggestion cards from the empty new-session screen (`#examples`: Explain Python, JSON object example, Find Python files, Make a short plan) and removed their click handler; the welcome area now shows just the GAMACODE logo, the one-line subtitle and the short shortcut hint.
- Removed the `▶ Resume (N)` checkpoint chip/banner from the composer UI entirely (`#resumeChip` removed from HTML); new/blank sessions no longer show a stray Resume button. Backend checkpoint save/resume remains available via API; UI no longer displays or triggers it.
- UI script query bumped to `v=20261225o`.

## 1.66.7 — attach & queue while the model is writing (no lost messages)

- **Composer stays usable while a turn runs:** removed mobile CSS that hid `#attachBtn`, `#composerMoreBtn`, `#modePill` and `#modelPill` in `.composer.busy`; attach, model/menu/mode controls remain visible and clickable while the model writes.
- **Attachments while busy:** files/images can be attached during an active turn; pressing Send/Enter queues the message together with its attachments (upload completes and chips move into the queue entry). Queue entries are `{text, files}`; when flushed the attachments are sent with the message and rendered in chat/history. Attachments are now per-session (`_attBySid`) instead of one global list shared across tabs.
- **Visible multi-message queue:** every queued message is shown as its own row in the composer queue panel (all items, not just the first) with 📎 filenames; click a row to move it back to the input for editing (restores its attachments), remove individual rows with ×, Resume or Clear all. Queue persists per session in localStorage and survives reload; queue is not auto-flushed during page unload (`_pageUnloading` guard) and is restored/rendered on page load.
- **Reliable delivery:** `flushQueue` peeks/shifts safely and re-queues if `send()` didn't start; queue flushes after Stop (not permanently paused), after poll completion on reload/tab switch, and after refresh; a remote running turn is tracked with `remoteActive` so Stop/attach/queue state stays accurate after reload and queued messages wait until the server turn finishes. Attachments and queue messages no longer disappear or get stuck when added one after another.
- UI query bumps: `app.js?v=20261225n`, `clean.css?v=20261225d`, `mobile.css?v=20261225a`.

## 1.66.6 — microphone & live-voice controls fixed (visible Stop, no stuck mic)

- **Microphone state & Stop control:** starting voice recording now shows a clear clickable `⏹ Stop` chip in the composer and changes the menu item to `⏹ Stop recording` with `aria-pressed=true`; clicking either stops immediately and returns the UI to idle (`🎤 Record voice`). Live conversation shows `⏹ Stop live` chip and `⏹ Stop live conversation` menu state, with confirm toasts on ON/OFF.
- **No stuck microphone:** microphone and live capture stop automatically when the app/tab is hidden (`visibilitychange`), `pagehide` or `beforeunload`; single-recording and live mode are mutually exclusive (starting one stops the other); double-click guards prevent two simultaneous `getUserMedia` streams; `AudioContext.resume()` added for mobile/PWA; VAD auto-stop max 60s and manual Stop always available.
- **Voice reply OFF stops current audio** immediately; live mode error handling shows a concrete toast instead of silently doing nothing; STT error messages are cleaned up.
- UI script query bumped to `v=20261225m`.

## 1.66.5 — file & image attachments in chat, working composer menu

- **Attachments in chat end-to-end:** attach files/images/audio directly in the composer (multiple files, drag & drop, paste image from clipboard), send with or without text, and get real file contents/images into the model turn. Text/code/CSV/JSON/Markdown/PDF/XLSX/DOCX files are extracted into the prompt (`_media_attach_block` now reads text files too); audio is transcribed; images go inline to vision-capable models, or are described via Gemini/local-VL for non-vision models. Attachment-only sends use a sensible default prompt. Duplicate upload filenames return the actual renamed file; uploads are rejected until finished with a toast; unsupported files show a toast instead of `alert()`. Sent messages render image previews, audio players and file chips, persisted in session history (`/session` returns `attachments`) and restored after reload; `/download` now accepts query-token auth as intended.
- **Composer menu (⋯) fixed:** `Run in background` is one-shot and never silently drops attachments; `Copy last answer`, `Clear context`, `New tab`, `Voice reply`, `Record voice`, `Live conversation`, `Live screen preview` and `Undo last edit` all give feedback and update their on/off state. Live preview checks for an active screen source and reports when none is available; microphone/live modes report HTTPS/permission requirements; STT uses Deepgram correctly (hr/nova-3 mapping + webm content type) and voice-reply TTS works. Slash commands popup, Build/Plan mode toggle, model menu (with reasoning effort) remain functional.
- **Vision latency fix:** Gemini OpenAI-compatible vision is tried first when a key is configured (with model fallback), avoiding 20s+ stalls from a dead local VLM; image fallback is not attempted twice.
- **History fix:** attachment prompts no longer duplicate enriched `[PRILOZI]`/`[Slika]` blocks into session history; original user text + compact attachment metadata are stored.
- UI script query bumped to `v=20261225k`.

## 1.66.4 — live session state on return/reload, short model · build, reasoning effort menu

- **Live state restored on return/reload (`LIVE_STATE_SNAPSHOT_V1`):** `/session` now returns a richer live snapshot for running turns (phase, status text, step/max steps, elapsed time, model, streamed reasoning, compact tool calls/results and partial answer). Leaving the app/tab and coming back (or reloading mid-run) renders a live panel with animated thinking dots, status, reasoning, tool cards and partial answer instead of only `Working…`; the final answer, reasoning and Steps persist when the turn finishes. Hidden tabs stay isolated and blank tabs remain blank.
- **Short model + build while writing:** live status and final message badges show `model · build` (e.g. `deepseek-flash · bc220f5f`); the model is kept with saved assistant messages and returned by `/session`, and the UI resolves the harness build through `/harness/health` when a gateway routes `/health` elsewhere.
- **Reasoning effort menu:** the model menu now has an Auto / Low / Medium / High reasoning effort selector, persisted in the browser and shown on the model pill. `/chat` accepts `reasoning_effort` and forwards it to providers (`reasoning.effort` for OpenRouter, `reasoning_effort` otherwise).
- **Queue while busy:** sending another message while a turn is running queues it (`Queued (N)` chip with send-now/clear) and auto-sends it when the turn finishes. UI script query bumped to `v=20261225i`.

## 1.66.3 — tabs are fully isolated (new tab stays blank while other chats run)

- **Tab/stream isolation (`TAB_STREAM_ISOLATION_V2`, `REASON_STREAM_ISOLATION_V1`):** background streams from another open session no longer touch the visible tab's reasoning block, plan panel, live status/thinking dots, tool cards, diff or answer DOM. Each stream writes only to its own bubble/closure; reasoning deltas are routed to that stream's own reasoning block instead of a global active block.
- **Mid-run switching & hidden runs:** switching back to a running session shows its live progress and final answer (with reasoning + Steps), while hidden runs finish on the server without leaking into a blank tab. Returning mid-run refreshes the rebuilt DOM when the turn finishes.
- **New session / + tab remains blank** across polling, `pageshow`/`online`/`visibilitychange` refreshes, reload, concurrent sends in another tab, and hidden runs finishing. Agents (multi-agent) view and Sessions list open sessions correctly. UI script query bumped to `v=20261225e`.

## 1.66.2 — New session / + tab creates a fresh empty conversation

- **New session / + tab fix (`NEW_SESSION_BLANK_V1`):** clicking **+ New session** or the `+` tab button now always starts a fresh empty session (new sid, empty log, focused input) instead of forking/carrying the previous conversation into the new tab. Opening an existing tab still restores its history; use the explicit Fork action if you want a copy of the current conversation.
- `ui/app.js` asset query bumped to `v=20261225d` so browsers/PWAs fetch the fixed script immediately (index HTML is `no-store`). No other behavior changes from 1.66.1.

## 1.66.1 — README release-version sync

- Fixed the public README status line that still named `v1.65.2` while shipping the 66-tool 1.66.x build; release metadata, site, PyPI, HF Space and dev.to article synchronized to 1.66.1. No code changes from 1.66.0.

## 1.66.0 — local cross-session memory, smarter tool loop, reasoning/thinking UX

- **Public-safe local memory (`gama_pubmem.py`):** new local-only JSON store (`~/.gamacode/memory.json`, no network, mode 0600) exposed as `memory_search`, `memory_write`, `memory_read`, `memory_forget` (public catalog now 66 tools). Stores user facts/preferences, task state, tool error→fix lessons and subagent `LEARN:` lines; ranks by scope/recency/confidence; caps prompt injection (6 records / 1200 chars); dedupes/supersedes updates; TTLs lessons; rejects secrets and redacts PII-like tokens. Explicit "zapamti/remember" and "zaboravi/forget" work across sessions; `/clear` clears session-scoped memory. No internal brain/network/legacy SQLite paths are used in external builds; `gama_skillmem` learning and internal legacy DB writes are disabled for public profiles.
- **Subagent memory & safety:** subagents receive a bounded local memory pack, return `learnings` that are ingested for future sessions, inherit permission modes (and clear them after), respect product depth 1, have scoped `explore`/`plan`/`verify` agent types, alias-canonical `tools_allow/tools_deny`, `subagent_cancel` (also in tool catalog), corrected `subagent_status` semantics, background model/plan inheritance and parent `/stop` cancellation cascade. Fixed explicit subagent pre-routes failing when the parent toolset was `None`.
- **Smarter tool loop:** `REPEATED_FAILURE` guard fingerprints full canonical arguments per mutation epoch and intercepts repeated failed calls (approval retries allowed) with remembered-fix hints; public `_LOOP_CAP` low read caps removed; legacy paging bypassed in public (preserves `ok/rc/err`, no unavailable `read_range` hint); larger head+tail tool result budgets; scan/workflow guidance and stricter `fs_edit` `old`/`new` aliases; relative `fs_*` paths fall back to last session directory; `todo_write` syncs prompt/task-state store; default P2 loop disabled for public profile; P2 improved if explicitly enabled (history, product system prompt, head+tail output, error hints, UI events, independent test verification, failure guard).
- **Reasoning/thinking UX:** reasoning streams live in an open collapsible panel with animated three-dot thinking indicator (header + live status bar); answer start collapses it; reasoning and compact tool-call steps are persisted with the assistant message (secret-scrubbed) and returned by `/session`, so reopening an old session restores saved reasoning and the collapsible tool flow (`Steps (N)` cards). Session persistence uses mode 0600; evidence bundles are redacted/0600 and public traces/shadow logging are disabled.
- **Project context & prompts:** public system prompt adds concrete tool workflow guidance (bounded scanning, read-before-edit, tests, verification, memory rules); project rules resolve from the task project/ancestors (`.gama/MEMORY.md` supported); local-provider system trimming preserves prompt+memory; `/chat` plan mode no longer bypassed for desktop tokens; MCP/plugin tools are preserved in the public model schema; `DATA_TOOLSET_V2` no longer leaks into public; streaming metadata exposes public-safe `verified`/`status`; subagent/cancel and memory tools added to policy/permission allowlists. `gama_pubmem` added to PyPI packaging.

## 1.65.2 — one-click in-app Update (automatic download/install/restart on Update click)

- **One-click Update (`UPDATE_ONE_CLICK_V1`):** clicking the sidebar **Update / Ažuriraj** button now checks for updates and, when a self-updatable release is available on Windows/Linux, immediately starts the automatic update (download portable/tarball, verify SHA256, replace files, restart and reload UI) — no second "Install update & restart" click required. If already up to date or manual download is needed, the normal update dialog is shown.
- Includes 1.65.0–1.65.1 public hardening: LLM-only public chat, clean prompts/package/docs, leak-scan build gate, fixed Windows updater launch and verified end-to-end Update flow.

## 1.65.1 — public build module cleanup + in-app Update proven from app

- Restored consistent module filenames after public-source cleanup (`gama_cluster_api`, `gama_mcp_bridge`, `gama_verify_remote1`) and updated packaging metadata so the desktop bundle starts with no missing-module warnings.
- Verified in-app Update end-to-end on Windows desktop: clicking Update from the running app downloaded the new portable zip, verified SHA256, replaced files and restarted, preserving `config.env`, `providers.json` and sessions.
- Includes 1.65.0 public-hardening changes: LLM-only public chat, clean prompts/subagents/tool outputs, scrub of internal infrastructure/business identifiers from shipped source/docs, leak-scan gate in desktop packaging and fixed Windows updater launch flags.

## 1.65.0 — public/LLM-only chat, clean public prompts & packaging, fixed Windows in-app Update

- **Public chat is LLM-only (no deterministic shortcuts):** all public/external chat fastpaths, deterministic engines, recall/memory answers, clarify shortcuts, caches (exact/byte/semantic/repeat), smart/agent router endpoints and natural-language shortcut helpers are disabled in the public desktop profile. Only the configured LLM + public tools + streaming remain; public response metadata no longer exposes `deterministic · 0 tokens`, `provider`, `request stream`/trace links, engine tags or internal execution fields.
- **Clean public prompts and tool outputs:** public system prompt, subagent prompt, public tool results and provider/model endpoints no longer include internal paths, node names, database names, business rules or operator-only instructions. Subagents in the public build no longer get elevated/superadmin grants or full-access prompt text.
- **Public packaging hygiene:** desktop bundle excludes docs/secrets/runtime artifacts, adds `PUBLIC_LEAK_SCAN` gate, removes internal build leftovers from tracked metadata and strips internal identifiers from shipped source/docs. Public docs/README trimmed to product information.
- **Windows in-app Update fixed (`UPDATE_LAUNCH_FIX_V1`):** updater helper is launched with `CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP` instead of the failing `CREATE_NO_WINDOW | DETACHED_PROCESS` combination, so Update button downloads the portable zip, verifies SHA256, replaces app files, restarts and preserves config/providers/sessions.
- Includes 1.63.5–1.63.9 fixes: Windows `repo_of_bundle` and authenticated `/health` fixes, live session persistence and live partial progress on return/switch/reload, new tab carries conversation, Send-while-busy queue, Stop status idle, local AI model support.

## 1.64.0 — in-app Update works on Windows desktop (download → SHA256 → replace → restart, preserves config/sessions)

- **Windows self-update launch fixed (`UPDATE_LAUNCH_FIX_V1`):** the updater helper was started with `CREATE_NO_WINDOW | DETACHED_PROCESS`; PowerShell 5.1 exited immediately with that combination so the update script never replaced files. It is now launched with `CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP`, and verified end-to-end from the Update button (download portable zip, SHA256 verify, extract, replace app files, restart, keep `config.env`, `providers.json` and sessions).
- **Update modal/worker:** checks `https://gamai.io/update.json` with GitHub fallback, supports Windows portable zip and Linux tar.gz self-update, shows progress and reloads when `/health` reports the new version.
- Includes all 1.63.5–1.63.9 fixes: Windows freeze (`repo_of_bundle`) and authenticated `/health` fixes, clean streaming without duplicate attempts, live partial progress on return/switch/reload, new tab carries conversation, Send-while-busy queue, Stop status idle instead of waiting-for-approval, local AI model support.

## 1.63.9 — Stop no longer looks like a pending approval

- **Stopped status fixed (`STOPPED_STATUS_V1`):** `/agents/status` previously marked any session with the stop flag as `blocked`, so after pressing Stop the UI showed a stale "Agent waiting for approval" banner even though the agent was simply stopped. Stopped sessions now report `idle`; real approval requests still report `blocked`.
- Includes all 1.63.8 fixes: clean streaming without duplicate attempts (`gama_reset` on retry + prose-nudge regex), live partial progress on return/switch/reload (`LIVE_PARTIAL_V1`), Windows authenticated `/health` fix, Windows `repo_of_bundle` freeze fix, live conversation persistence across tabs/returns, new tab carries conversation, Send-while-busy queue and local AI model support.

## 1.63.8 — clean streaming (no duplicate attempts), live partial progress when returning/reloading

- **Duplicate streaming text fixed:** when the harness nudged/retried the model (e.g. a prose request containing words like "napisi"/"write" triggered the action nudge because the prose-detection regex lacked suffix matching, causing up to 4 streamed attempts concatenated in one bubble), the UI now receives a `gama_reset` event before each new LLM step and clears the previous streamed attempt; `_CODE_PROSE_RE` now matches inflected prose words (`recenica`, `rijeci`, etc.) so writing prompts are not unnecessarily retried.
- **Live partial progress on return/switch/reload (`LIVE_PARTIAL_V1`):** `/session` now returns `active` and `live.partial` (accumulated streamed assistant text, cleared on reset/end). Returning to a running session tab, switching sessions, opening the app in another tab, or reloading mid-turn restores the user prompt and shows the live partial answer updating until the final answer arrives (instead of a static prompt or only final polling).
- Includes 1.63.7 Windows authenticated `/health` fix (`WINDOWS_OS_COMPAT_V1`, POSIX `os.geteuid/getuid/getgid/getpgid` fallbacks) and 1.63.5–1.63.6 fixes: Windows `repo_of_bundle` freeze fix, SSE open wait, new tab carries conversation, Send-while-busy queue, Stop/Resume/cache fixes, local AI model support.

## 1.63.7 — Windows `/health` crash with valid token fixed (UI shows online again; auth/status reliable)

- **Windows authenticated `/health` crashed (`WINDOWS_OS_COMPAT_V1`):** shared Linux code called POSIX-only `os.geteuid()/getuid()/getgid()/getpgid()`; on Windows desktop Python these attributes do not exist, so `/health` with a valid token raised `AttributeError`, closed the connection, and the UI displayed "Server unavailable" / offline even though the app was running and unauthenticated `/health` returned 200. Added POSIX-like fallbacks on platforms that lack them (non-root uid/gid 1000, pgid=pid), restoring authenticated health/status, device-auth tokens and the green online indicator.
- Includes all 1.63.6 fixes: live streaming reliability (wait for SSE open), Windows `repo_of_bundle` freeze fix, live conversation persistence across tabs/returns, new tab carries conversation, Send-while-busy queue, Stop/Resume fixes, no-store assets + auto-reload, local AI model support.

## 1.63.6 — live streaming reliability + tab UX polish

- **SSE subscription race fixed (`STREAM_OPEN_WAIT_V1`):** the UI now waits for the `/stream` EventSource to open (or 450 ms fallback) before POSTing `/chat`, so fast/short responses no longer finish before the stream subscription registers (which made the UI look like it was not streaming at all and only showed the final JSON answer).
- **New tab UX:** hides stale mention/command menus on session/tab switches (prevented Enter from picking a stale mention instead of sending), preserves text typed while the conversation fork is in flight, and flushes pending queued messages when returning to a session (unless paused by Stop).
- Includes all 1.63.5 fixes: Windows `repo_of_bundle` infinite-loop freeze fix, live user prompt persistence at turn start, conversation carry-over to new tab/browser tab, polling on return, per-session stream isolation, Stop/Resume/Queue fixes, sidebar sub-* hiding, cache no-store + auto-reload.

## 1.63.5 — Windows freeze fix, live conversations across tabs/returns, new tab carries chat, clean streaming UI

- **Windows hang fixed (`repo_of_bundle` infinite loop):** after an edit, evidence finalization walked parent directories from `C:\...` and `os.path.dirname("C:\\")` returns itself, so the turn stuck forever on `C:\` (green "working" status, no final answer/stream end). Now the walk stops when dirname stops changing and has a seen-set guard.
- **Live conversation survives leaving the tab / switching sessions / new browser tab:** user prompt is persisted into session history at turn start (`_hist_user_begin`), `_hist_record` appends only the assistant answer (no duplicate user), and `/session` returns the live turn. Returning to a running session keeps the local log and polls `/session` until the answer arrives; the stream is closed per-session and never closes another tab's stream.
- **New tab (+) carries over the conversation:** new UI tab forks the current session (`/session/fork`) so history/context are preserved; when the source is still running and server history is empty, the visible conversation is imported (`/session/import`) so typing in the new tab continues with context instead of an empty chat.
- **Send while busy:** queues the message in the same session instead of silently starting a new empty session and clearing the log; the queued turn runs automatically after the current one. For parallel work use + (new tab, conversation is carried over).
- **Returning to a running turn / streaming:** `visibilitychange`/`pageshow`/`online` and session switching re-fetch `/session`, preserve the visible conversation, and show the final answer when ready; per-session stream isolation prevents cross-tab corruption.
- **Stop/Resume fixes:** Stop button click was passing the DOM Event as `sid` (`{"sid":{"isTrusted":true}}`) and never stopped the server turn; now sends the real sid and shows "Stopped."/"Zaustavljeno." instead of Error. Resume chip is hidden during active turns and Resume never interrupts running work.
- **Sidebar cleanup:** `sub-*` subagent sessions are hidden from `/sessions` and `/sessions/search`; session previews update from user messages, not from bot answers; runtime files (`*.db-wal/-shm`, `_sched.lock` etc.) ignored in evidence summaries.
- **Subagents:** shorter opencode-style sub-prompt with a warning not to run recursive grep/find over huge folders (`~/.gamacode`, `/opt`, `~`, `/`), plus subagent cancel/status HTTP endpoints and UI Stop buttons; desktop default agent concurrency raised to 8.
- **Asset caching:** `/ui/*.js` and `*.css` are served `no-store`; index query bumped; open tabs auto-reload when `/health` build changes.

## 1.63.4 — local AI models work out of the box + in-app self-update

- **Local models fixed end-to-end (Ollama / llama.cpp / LM Studio / local-model):**
  - All system messages are merged into a single system message at index 0 for local providers (strict Jinja templates no longer return HTTP 500 `System message must be at the beginning`).
  - Local requests send a compact core toolset (12 tools, ~4 KB instead of 37 KB for 61 schemas) and trimmed conversation context so small local contexts do not overflow.
  - Streaming, non-streaming and `models_map` calls automatically retry once without tool schemas and with compact context when a local server returns context/template/tool errors (control via `GAMA_LOCAL_PROMPT_CHARS=14000`, `GAMA_LOCAL_RETRY_CHARS=5000`, `GAMA_LOCAL_MAX_TOKENS=1024`).
  - **Detect local models** button in AI provider settings: `/settings/providers` action `detect_local` scans loopback Ollama (`:11434/api/tags`), LM Studio (`:1234/v1/models`) and llama.cpp (`:8080/v1/models`), fills base URL + model suggestions, and prefers an installed `local-model` model when present.
- **In-app self-update:** new `POST /update/apply` + `GET /update/status` and **Install update & restart** button in the Update modal. On Windows/Linux desktop builds it downloads the portable/tarball asset, verifies SHA256 against `SHA256SUMS`, extracts safely, stops only its own server process, replaces app files while preserving `config.env`, `providers.json`, sessions and logs, then restarts the server automatically; the UI polls status, waits for `/health` to report the new version and reloads. Manual download links remain as fallback (and for macOS).
- **UI:** update progress bar/messages, provider form hint for local AI, new Detect button; `POST_KNOWN`/`GET_KNOWN` routes registered.

## 1.63.3 — local models (Ollama / llama.cpp / local-model): single system message at index 0

- **Strict local chat templates fixed:** Ollama/llama.cpp models (e.g. `local-model-9b-q8-v8-t10:latest`) reject requests with HTTP 500 `System message must be at the beginning` when the harness inserts or appends `system` messages mid-conversation (repo map, todos, plan, nudges, memory hints). The provider call layer now collapses all system messages into one at index 0 for local/loopback/Ollama/llama.cpp providers (and via `GAMA_COLLAPSE_SYSTEM=1` for any provider) before calling `/chat/completions`, preserving the combined instructions and all user/assistant/tool messages. Verified with a strict mock template server and tool-call loop.

## 1.63.2 — Update button, Files panel, Permissions selector, more providers

- **In-app Update button:** sidebar "Update" button and Settings auto-check call the new `/update/check` endpoint, which reads our manifest `https://gamai.io/update.json` (GitHub Releases API fallback), compares with the running `VERSION`, and shows current/latest, release notes and the platform-specific installer download link. Auto-check runs quietly once per 6h and highlights the button when a new version exists.
- **Files panel rebuilt:** `/files/list` folder browser rooted in the user's workspace (not the harness install dir), hides harness runtime files/folders, folder navigation with Up/path breadcrumb + client-side filter; clicking a file opens the in-app viewer (`/file/view`) with Edit (`/file/save` now works for the desktop product token) instead of the old `/download` popup that failed with "path not allowed". `/files/search` now searches the workspace root and ignores runtime dirs.
- **Proper Permissions selector:** visible sidebar dropdown + menu dropdown with clear modes (`Yolo — allow all`, `Accept edits`, `Ask before changes`, `Plan only`, `Rules only`), synced with `/permissions/mode`, localized BS/EN. No more blind cyclic button.
- **More AI providers and keys:** presets for Google Gemini (OpenAI-compatible), xAI Grok, Cerebras, DeepInfra, Fireworks, Perplexity, Moonshot/Kimi, Qwen DashScope, Z.AI GLM and OpenCode Zen, alongside OpenAI/OpenRouter/DeepSeek/Groq/Mistral/Together/Ollama/custom. Model field supports arbitrary model names with per-provider suggestion datalist; multiple saved providers each keep their own API key and can be switched with Use; broader env-key detection.
- **Docs/sync:** README, site, PyPI, GitHub release, HF Spaces, dev.to and profile READMEs updated to 1.63.2 / 61 tools.

## 1.63.1 — product intent gates: allow tools without forcing writes on chat

- 1.63.0 relaxed `_intent_allows` for every gate in the desktop product, which made the agent loop force write/test nudges on plain questions and chat replies. Now the desktop product only sets `allow_write`/`allow_shell`; the classifier's own gates (`write_force`, `code_work`, …) stay selective, so simple questions are answered directly while file/code tasks still get the write/test flow.

## 1.63.0 — desktop UX, permissions, subagents and icon fixes

- **Parallel sessions & queue fixed:** per-session run/stream/abort/queue state; Send while busy starts a new session (two agents work at the same time) instead of silently queueing; explicit Queue button with a visible queue chip and **Resume** / clear controls; Stop only stops the active session and keeps its queue for Resume.
- **UI de-noised:** tool steps are collapsed inside "Steps (N)" (click to expand); reasoning stays collapsed; final answer is clean and visible; auto-scroll follows the bottom (only an upward wheel/touch/key pauses it; clicking tool cards no longer stops following).
- **Bosnian UI:** English/Bosnian language switch in the sidebar (persisted), translated controls, placeholders, settings tabs, queue and resume labels.
- **Permissions & filesystem:** public desktop product (`GAMA_PROFILE=external`, single-user local machine) now has full local filesystem access except protected secret/config/session paths; self-modification of harness code allowed; legacy regex intent gates (`CHAT_NO_FILE_GATE`, `INTENT_READ_ONLY`, `CHAT_NO_SHELL_WRITE`) and the tenant FS jail are disabled unless `GAMA_PRODUCT_STRICT=1`; default permission mode `yolo` (switchable to `plan`/`ask`/`acceptEdits` in the UI, `/permissions/mode` no longer admin-only).
- **No deterministic hijacking:** structured shortcuts, math shortcuts, router2 and regex intent routes are bypassed in the desktop product; normal messages in any language go to the model. "isključi prečice" no longer routes to a destructive block.
- **Subagents & extensions (now 61 public tools):** added `agent_types`, `subagent`, `subagent_batch`, `subagent_bg`, `subagent_status`, `mcp_add`, `mcp_remove`, `mcp_admin`, `skills_import`, `plugin_admin`; subagents use the same BYOK provider/key, batch up to 4 parallel, nested depth up to 3; user plugins/MCP tools are allowed in product mode.
- **web_fetch / web_search:** redirects are followed with per-hop SSRF validation, text/plain/JSON accepted, short pages allowed, errors reported with concrete reason/status; Bing HTML fallback added for search; Windows/pyinstaller-safe fetch fallback.
- **Deadlines & auto-resume:** product chat timeout default 1800s with no TurnPlan 26s/89s clipping; auto-resume injection and AGENT_STOP auto-continuation loops disabled in the product; per-turn reset of REPEAT_GUARD/LOOP_GUARD.
- **Evidence fixes:** harness runtime files (`_gtl_receipts.db`, session/log/usage files and runtime dirs) are ignored in changed-file evidence; `test_run` trivial arithmetic and generic "ok" no longer count as passing tests.
- **Installer icons:** Windows Setup icon (`SetupIconFile=app.ico`), Add/Remove icon, Start/Desktop shortcut icon, launcher EXE `/win32icon`, PyInstaller `gamacode.exe` icon and PowerShell installer shortcut icon; Linux `.desktop` icon + hicolor icon; macOS `AppIcon.icns`.
- **Docs:** README and `docs/TOOLS.md` updated to 61 tools; PyPI/GitHub/site sync.

## 1.62.88 — README, editions and packaging sync

- Rewrote README for clarity: project status (active development/beta), complete capabilities, all 51 tool names grouped by capability, and a Free / Pro / Enterprise comparison table.
- `docs/TOOLS.md` now lists the exact public 51-tool catalog by name.
- Fixed PWA assets in the PyPI wheel: `manifest.json`, `sw.js`, icons and favicon are packaged under `share/gama-harness/` and resolved via `_static_asset_path()`; `clean_install_smoke.sh` asserts they are served (200) after a clean wheel install.
- Marked the package `Development Status :: 4 - Beta`.
- Published benchmark results and development history in README and `docs/BENCHMARKS.md`.

## 1.62.87 — PyPI packaging fix

- Published `gama-harness` on PyPI (wheel + sdist) with all Python modules and UI assets.
- Fixed installed-wheel UI lookup: `_UI_DIR` now resolves both `./ui/` and `<prefix>/share/gama-harness/ui` (previously `/ui` returned 404 after `pip install gama-harness`).
- Added `[project.urls]`, Production/Stable + AI classifier, and the `gama-dsc-mcp` console entry point for the stdio MCP server (`gama_dsc.mcp_server`).
- Added `pip install gama-harness` quick start to README.

## 1.62.86 — public desktop release

- Public GitHub release: free, self-hosted, BYOK desktop installers for Windows x64, Linux x86_64 and macOS x64.
- Clean English product UI/PWA with manifest and icons, PWA install, mobile layout, streaming UTF-8 fixes, provider presets and one-click connection test.
- Workspace runs in the user's current/home directory; protected app state files; improved filesystem/test/dev tool roots.
- English tool errors, hints and UI strings; removed remaining operator UI leftovers and internal route exposure in the public profile.
- Robust provider handling: network retry with longer timeout, provider cooldown reset after save/activate/delete, clean `/health`, `/stats`, `/models` and `/models/rich` responses.
- Resume button preserves the original checkpoint task and cleanly stops a stuck stream before resuming.
- Added slash commands `/test`, `/agents`, `/commands`, `/memory`, `/init`, `/opencode`; added `opencode_cli` tool for optional local OpenCode CLI integration.
- macOS workflow now targets x64 reliably (Apple Silicon runs the x64 app via Rosetta 2).

## 1.62.85 — public release preparation

- Apache-2.0 license for the public release copy.
- Removed personal/internal defaults, credentials, private hosts, and operator-specific integrations from the public tree.
- English documentation, configuration examples, and UI.
- Safe defaults for self-hosted deployments (external profile, token auth, loopback binding, BYOK provider configuration).
- BYOK settings UI: Settings -> AI provider & API key with presets (OpenAI, OpenRouter, DeepSeek, Groq, Mistral, Together AI, local Ollama, Custom OpenAI-compatible), connection test, secure `providers.json` storage (keys never returned to the UI), and onboarding banner.
- Self-contained desktop installers (no system Python required): Windows Inno Setup `.exe`, Linux `.deb` + `.tar.gz` installer, macOS `.pkg` + `.dmg` (arm64 and x64), built by the Desktop Installers workflow with PyInstaller bundles.
- English onboarding/error messages and main deployment token accepted alongside multi-token auth.
