# GAMACODE vs other coding agents

_Date: 2026-12-30. Applies to GAMACODE 2.18.0 / current `main`._

**Read this first.** GAMACODE facts below come from this repository. Competitor entries are a **public-feature assessment** (documentation, release notes, public reputation). They are **not our benchmark**: we have not run these tools head-to-head, and they change quickly. Verify against each vendor's current docs before deciding.

## GAMACODE facts (as of this date)

- 2.18.0 is public (PyPI/GitHub). Beta; releases are batched.
- 66-tool catalog; public per-turn modes `lean` (default), `general`, `code`.
- Test suite: 1036 passed, 1 skipped.
- Safe default permission mode for public/desktop builds: `acceptEdits` (edits allowed; shell/send/network ask). `yolo` is explicit opt-in.
- Local coding benchmark (`benchmarks/gamacode_bench.py`): 9 small Python repair tasks. A historical real run on the earlier 6-task suite: **5 passed, 1 timeout error** (2026-12, single run, DeepSeek Flash on the public 7125 instance; report not committed). A timeout pointed to a stuck `run` tool step, not a test bug. It is a smoke test, not a leaderboard.
- **No public SWE-bench or Terminal-Bench results.**
- VS Code extension: v0.2 feature set (selection context, new session, permission mode, open UI), **read-only, unpublished** (not on the Marketplace; manifest still says 0.0.1).
- Single-tenant by design. Core approvals are not hostile multi-tenant isolation.
- Core is a monolith: `gama_harness.py` is ~97.7k lines, alongside ~250 `gama_*.py` modules.
- GitHub: 1 star at the check date.

## Comparison

Legend: **+** GAMACODE stronger or distinctive, **=** roughly parity, **−** gap. Ratings are judgments about public features only.

| Category | GAMACODE | Competitors (public features) | Verdict |
|---|---|---|---|
| Agent quality evidence | Local 9-task smoke benchmark; no public SWE-bench/Terminal-Bench; 1 star, little independent validation | Claude Code, Codex CLI, Gemini CLI, Cursor and Aider have vendor or community results and large user bases (Aider publishes its own leaderboards) | **−** Largest gap. Quality is unproven publicly |
| UI / TUI | Local web UI/PWA, streaming, session panels; a TUI module exists but the web UI is primary | OpenCode, Claude Code, Codex CLI and Gemini CLI have mature terminal UIs; Cursor is a full IDE | **−** for terminal polish, **=** for web workbench |
| IDE / ecosystem | VS Code extension v0.2 is read-only and unpublished; ACP stdio bridge | Cursor is an IDE; Cline is a VS Code extension; Claude Code, Codex and Gemini CLI have IDE integrations; OpenCode has editor integrations | **−** |
| Providers | BYOK, 18 presets plus any OpenAI-compatible endpoint, local models (Ollama/llama.cpp), optional native Anthropic/Gemini adapters | OpenCode, Cline and Aider are also broad multi-provider; Claude Code, Codex CLI and Gemini CLI are mainly tied to their vendor's models | **=** vs OpenCode/Cline/Aider, **+** vs vendor CLIs |
| MCP / hooks / skills / subagents | MCP client and REST gateway, ACP, hooks, skills, plugins, parallel `subagent_batch` | Claude Code has a mature hooks/skills/subagents/plugins ecosystem; the others cover MCP and varying subsets | **=** on feature breadth; maturity and community content are **−** |
| Permissions / sandbox | Modes `plan`/`ask`/`acceptEdits`/`yolo`, `permissions.json` rules, secret redaction; OS sandbox only if `bwrap`/`srt` is present; no sandbox on Windows/macOS | Codex CLI and Claude Code ship OS-level sandboxing; others vary | **=** on modes, **−** on sandbox |
| Sessions / memory | Session history/search/fork/export/rewind, checkpoints, local memory tools | Comparable across the CLIs; Cursor has project memory/rules | **=** |
| Enterprise | Scoped multi-token auth, OTel, single-tenant only; no SSO, no managed policy, no support contract | Vendor products offer SSO, admin policy, audit and support | **−** |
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
- The benchmark run above is one historical run of the earlier six-task suite (the suite now has nine tasks). It does not support claims of parity with other agents.
