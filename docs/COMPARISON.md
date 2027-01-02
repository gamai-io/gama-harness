# GAMACODE vs other coding agents

_Date: 2026-12-30. Applies to GAMACODE 2.18.5 / current `main`._

**Read this first.** GAMACODE facts below come from this repository. Competitor entries are a **public-feature assessment** (documentation, release notes, public reputation). They are **not our benchmark**: we have not run these tools head-to-head, and they change quickly. Verify against each vendor's current docs before deciding.

## GAMACODE facts (as of this date)

- 2.18.5 is public (PyPI/GitHub). Beta; releases are batched.
- 66-tool catalog; public per-turn modes `lean` (default), `general`, `code`.
- Test suite: 28270 passed, 97 skipped.
- Safe default permission mode for public/desktop builds: `acceptEdits` (workspace-scoped edits allowed; outside-workspace writes ask; shell/send/network ask). `yolo` is explicit opt-in.
- Local coding benchmark (`benchmarks/gamacode_bench.py`): 12 small Python repair tasks (9 single-file + 3 multi-file). Latest committed runs on 2027-01-01 (server 2.18.5 build `bc9473163652809e`, public 7125): **12/12 passed** with DeepSeek Flash in 396.9 s (`benchmarks/results/2027-01-01-deepseek-flash-2.18.5.json`) and **12/12 passed** with NVIDIA Nemotron 3 Ultra 550B (NIM free-credit tier) in 411.3 s (`benchmarks/results/2027-01-01-nemotron-ultra-2.18.5.json`), both sanitized with provenance; earlier 2026-12-30 DeepSeek Flash run was 12/12 in 255.8 s on build `2023392925a6827e`, and the earlier nine-task run was 9/9 (`2026-12-30-deepseek-flash-2.18.3.json`). Earlier historical runs exposed real harness bugs (stuck `run` tool, stale `test_failed` gate), both fixed. It is a smoke test, not a leaderboard.
- **No official/public leaderboard SWE-bench or Terminal-Bench results.** A local host-venv live grader increment (`benchmarks/swebench_adapter.py --live`) runs SWE-bench Verified mini20 subsets with hidden tests withheld: initial 2-instance subset on DeepSeek Flash = 1 resolved / 1 unresolved (`benchmarks/results/2027-01-02-swebench-mini20-deepseek-flash-subset.json`); a later `psf__requests-5414` run produced a patch + predictions JSONL (F2P 1/1, P2P rc=4 → unresolved). All 20 env specs are configured and 19/20 locally validated (17 live prepare-only incl. pylint-4551/4604 on 2027-01-02 + 2 live subset; `psf__requests-1724` quarantined); official Docker-harness cross-check remains a dry-run plan (`benchmarks/swebench_docker_grader.py`, `swebench` package not installed). Local same-model subset comparison (`compare_opencode.py`, 2 tasks) both GAMA and OpenCode 2/2 passed; not a leaderboard.
- VS Code extension: v0.3 feature set (selection context, new session, permission mode, open UI), **read-only, unpublished** (not on the Marketplace; `package.json` version is 0.3.0).
- Single-tenant by design. Core approvals are not hostile multi-tenant isolation.
- Enterprise auth building blocks: scoped multi-token RBAC (`viewer`/`developer`/`approver`/`admin` roles mapped to `read`/`chat`/`write`/`approvals`/`admin` scopes) and offline OIDC/JWT bearer verification (`gama_rbac.py`: HS256 with a configured secret, or RS256 against a local JWKS/PEM file; validates signature, `exp`/`nbf`, issuer and audience, and maps role/group claims). There is no interactive SSO login/authorization-code flow, IdP discovery or managed policy; tokens are still checked per request against local configuration by this single-tenant server.
- Core is a monolith: `gama_harness.py` is ~5.1k lines, alongside ~686 extracted `gama_*.py` helper modules.
- GitHub: 1 star at the check date.

## Comparison

Legend: **+** GAMACODE stronger or distinctive, **=** roughly parity, **−** gap. Ratings are judgments about public features only.

| Category | GAMACODE | Competitors (public features) | Verdict |
|---|---|---|---|
| Agent quality evidence | Local 12-task smoke benchmark; no public SWE-bench/Terminal-Bench; 1 star, little independent validation | Claude Code, Codex CLI, Gemini CLI, Cursor and Aider have vendor or community results and large user bases (Aider publishes its own leaderboards) | **−** Largest gap. Quality is unproven publicly |
| UI / TUI | Local web UI/PWA, streaming, session panels; a TUI module exists but the web UI is primary | OpenCode, Claude Code, Codex CLI and Gemini CLI have mature terminal UIs; Cursor is a full IDE | **−** for terminal polish, **=** for web workbench |
| IDE / ecosystem | VS Code extension v0.3 is read-only and unpublished; ACP stdio bridge | Cursor is an IDE; Cline is a VS Code extension; Claude Code, Codex and Gemini CLI have IDE integrations; OpenCode has editor integrations | **−** |
| Providers | BYOK, 18 presets plus any OpenAI-compatible endpoint, local models (Ollama/llama.cpp), optional native Anthropic/Gemini adapters | OpenCode, Cline and Aider are also broad multi-provider; Claude Code, Codex CLI and Gemini CLI are mainly tied to their vendor's models | **=** vs OpenCode/Cline/Aider, **+** vs vendor CLIs |
| MCP / hooks / skills / subagents | MCP client and REST gateway, ACP, hooks, skills, plugins, parallel `subagent_batch` | Claude Code has a mature hooks/skills/subagents/plugins ecosystem; the others cover MCP and varying subsets | **=** on feature breadth; maturity and community content are **−** |
| Permissions / sandbox | Modes `plan`/`ask`/`acceptEdits`/`yolo` with workspace-scoped default edits, `permissions.json` rules, secret redaction; OS sandbox only if `bwrap`/`srt` is present; no sandbox on Windows/macOS | Codex CLI and Claude Code ship OS-level sandboxing; others vary | **=** on modes, **−** on sandbox |
| Sessions / memory | Session history/search/fork/export/rewind, checkpoints, local memory tools | Comparable across the CLIs; Cursor has project memory/rules | **=** |
| Enterprise | Scoped multi-token auth with RBAC roles, offline OIDC/JWT bearer verification (HS256/RS256, local secret/JWKS, role/group claim mapping), OTel; single-tenant only; no interactive SSO login/IdP discovery, no managed policy, no support contract | Vendor products offer managed SSO login, admin policy, audit and support | **−** |
| Distribution | `pip install gama-harness`, installers, local server; no extension marketplace or large-scale update channel | npm/brew/native installers and marketplaces | **−** |
| License / cost | Apache-2.0, free, no telemetry by default; you pay your model provider | OpenCode, Cline, Aider and Codex CLI are open source; Gemini CLI is Apache-2.0; Claude Code is proprietary; Cursor is a paid product | **=** vs open-source peers, **+** vs proprietary tools on openness |
| Adoption | 1 GitHub star, single maintainer | Large communities and many contributors | **−** |

## Where GAMACODE is a reasonable fit

- Self-hosted, BYOK, local-first use with a web UI and a broad tool catalog.
- Experimenting with local or cheap models (lean tool mode, compact toolsets).
- An HTTP/ACP/MCP-addressable agent you control.

## Where to prefer others

- Proven coding quality, mature TUI/IDE experience, vendor sandboxing, enterprise controls, or community support.

## Caveats

- The monolithic core makes review and contribution harder; see [ARCHITECTURE.md](ARCHITECTURE.md).
- The latest benchmark run above is on the full twelve-task suite (12/12); earlier nine-task runs (9/9) are historical and do not support claims of parity with other agents.
