# GAMACODE — GAMA Harness

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](https://github.com/gamai-io/gama-harness/blob/main/LICENSE) [![PyPI](https://img.shields.io/pypi/v/gama-harness.svg)](https://pypi.org/project/gama-harness/)

**GAMACODE** is a free, self-hosted, single-user AI agent for coding and general work. One local Python process gives you a web UI/PWA, streaming chat, a **66-tool catalog**, selectable **tool modes** (`lean` default, `general`, `code`), bring-your-own-key model providers, sessions, approvals, an MCP gateway and an ACP stdio bridge. No account, no bundled keys, no telemetry by default. Apache-2.0.

- Website: https://gamai.io/gamacode-en.html
- PyPI: https://pypi.org/project/gama-harness/ (`pip install gama-harness`)
- Releases: https://github.com/gamai-io/gama-harness/releases
- Hugging Face Space (static showcase): https://huggingface.co/spaces/BH-Language-AI/gamacode
- Zenodo archive (concept DOI; latest archived release is currently **1.62.86**, 2.18.5 is not yet archived): https://doi.org/10.5281/zenodo.25565077

## Project status

**Active development (beta).** GAMACODE follows a consolidated public release cadence: releases are batched (planned versions plus security hotfixes), not published on every commit. The current public desktop build (`v2.18.5`) ships a **66-tool catalog** and is a local, self-hosted single-user agent. APIs and behavior may change — see [CHANGELOG.md](https://github.com/gamai-io/gama-harness/blob/main/CHANGELOG.md).

**Honest positioning:** default permission mode is the safe `acceptEdits` (workspace-scoped file edits; outside workspace and shell/send/network ask). A reproducible local coding benchmark (12 tasks, `benchmarks/gamacode_bench.py`) is included; it is a smoke test, and there are **no public SWE-bench/Terminal-Bench results**. A read-only VS Code extension (v0.3 feature set) exists in `packaging/vscode-extension/` but is unpublished. GAMACODE is single-tenant and its core `gama_harness.py` is a ~5.1k-line monolith with ~686 extracted internal `gama_*.py` helper modules (plus `gama_harness.py` itself). See the [comparison with other coding agents](docs/COMPARISON.md), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/ROADMAP_OPENCODE_PARITY.md](docs/ROADMAP_OPENCODE_PARITY.md), and canonical counts/plan in [docs/STATUS.md](docs/STATUS.md).

## What GAMACODE can do

- **Local agent workbench:** one stdlib-only Python process on `:7125`, local web UI/PWA, HTTP API, SSE streaming, workspace tools, session history/search/pin/fork/export/rewind and resume checkpoint, plan/todo and context panel.
- **Prompt-cache control + model-aware compaction policy:** request bodies now get a stable `prompt_cache_key` on allowlisted OpenAI-compatible hosts (`GAMA_PROMPT_CACHE=1` default, `GAMA_ANTHROPIC_CACHE_CONTROL=1` opt-in for Anthropic content-block cache_control); `gama_compaction.py` provides per-model context windows, token estimates and `should_compact()` buffer/keep policy; P2 char budget and compaction threshold now use the model window (env overrides still win).
- **Durable background subagents:** background subagent state is persisted to `_bg_subs.json` (0600, atomic write with save lock), running jobs are marked `interrupted` with a recovery error after restart, and completion/restart enqueues a `steer` notification to the parent session; `subagent_status`/`cancel` load persisted state.
- **Parallel by default:** independent read-only tool calls in one model step run concurrently in both the P2 agent loop and the monolithic loop (copied contextvars, stable result order; `GAMA_PARALLEL_READONLY_WORKERS` up to 8); `subagent_batch` runs up to 8 subagents concurrently (configurable up to 16) with ordered results, per-task model/tools/worktree options and automatic role-based team delegation for explicit 2–8 subagent requests (also in the public profile when the tool is allowed); the system prompt and P2 hint proactively fan out 2+ independent parts; P2 streams model output (`GAMA_P2_STREAM=1` by default); `/mcp/batch` supports opt-in parallel execution (`parallel:true` or `GAMA_MCP_BATCH_PARALLEL=1`). OpenCode CLI integration also supports parallel `run_batch`, JSON event parsing and isolated worktree/archived/session runs.
- **66-tool catalog included:** files, shell/run, git, tests, CI, debug, LSP, web, documents, OCR/vision, audio transcription, charts, local memory, subagents and more — [all 66 names below](#all-66-tools). The public catalog is exposed per turn through three public tool modes; the remaining specialized tools stay callable directly through `/mcp/call`/API.
- **Tool modes (`tool_mode` / `X-Gama-Tool-Mode`, `GET /tool-modes`):** **public (Free):** `lean` (default; 10 core tools `fs_read/fs_write/fs_edit/fs_glob/fs_grep/shell/test_run/todo_write/plan/memory_search` + keyword extras up to 14; anti-spam prompt and direct QA without tools; best for small/local models and lowest cost), `general` (30 general-purpose tools), `code` (30 coding tools: fs/shell/tests/git/LSP/remap/subagents). **Owner/operator-only hidden modes** (non-external private installation with owner/admin token; never unlocked in the public external build): `max`/`full` (all available tools — 263 built-in base tools in the full profile, 363 names including aliases in our owner environment, varies with MCP/plugins), `business` (SQL schema/write, mail, `ponuda`, documents — with your credentials/setup), `cua` (HC/screenshot/click/OCR computer-use — requires HC/CUA service and machines). Topbar **Tools** selector or request parameter selects the mode. The 66 tool names are the catalog; public Lean+General+Code expose a union of ~39 schemas, the rest are directly callable via API/MCP or via a private/personalized setup. Owner/private (non-external) installations default to `code` (30 focused tools) and the OpenCode-style tool-first prompt; public external builds keep `lean` as default while the tool-first prompt applies to every mode.
- **Cross-session local memory:** `memory_search`, `memory_write`, `memory_read` and `memory_forget` keep user facts/preferences, task state, tool error→fix lessons and subagent learnings in a local JSON store (`~/.gamacode/memory.json`, no network, secret redaction, dedupe/TTL, prompt-injection cap). Explicit "remember"/"forget" requests work across sessions and subagents, and repeated failing tool calls are intercepted with hints from remembered fixes.
- **Cross-session conversation memory (harness):** every completed turn is archived in `_conversation_archive.jsonl` (0600, secret-scrubbed); every new session/agent automatically receives a compact scope-filtered `CROSS-SESSION CONVERSATION MEMORY` block with recent conversations and query-relevant hits from other sessions, so agents working anywhere through the harness remember prior conversations without being asked. `session_recall` searches the durable archive too, and `/clear` forgets that session (`GAMA_CONV_MEMORY=0` disables).
- **Reasoning & thinking UX:** while working, the assistant streams its reasoning in an open panel with an animated three-dot thinking indicator; after the answer it collapses, and reopening an old session restores the saved reasoning and collapsible tool-call flow.
- **Subagents & extensibility:** `subagent`, `subagent_batch` (default up to 8 parallel; `GAMA_SUBAGENT_BATCH_MAX` up to 16) and `subagent_bg` use the same configured provider/API key (for example one DeepSeek key; on POSIX subagents run in a killable process-group worker by default for `yolo`/`plan` permission modes, while interactive approval modes, Windows/frozen/harbor, or `GAMA_SUBAGENT_ISOLATION=thread` fall back to in-process threads) and can nest up to depth 2 by default (a subagent may spawn one level of child subagents; `GAMA_SUBAGENT_MAX_DEPTH`); add MCP servers, import skills and manage plugins from the same build or edit the harness itself (Apache-2.0).
- **In-app Update & self-update:** sidebar **Update** button checks `https://gamai.io/update.json` (GitHub fallback), highlights when a new version exists, and shows the latest version + notes. On Windows and Linux, **Install update & restart** downloads the new build, verifies its SHA256 against `SHA256SUMS`, replaces the app files and restarts automatically — preserving `config.env`, `providers.json`, API keys and sessions (manual download links remain as fallback). Auto-check runs quietly once per 6h.
- **Desktop behavior:** parallel sessions (each tab has its own run/queue state), a real new message via Send (explicit Queue button with Resume), streamed reasoning with animated thinking dots while working, collapsed reasoning and tool steps after the answer (click to expand), restored when reopening old sessions, automatic scroll-to-bottom, Bosnian/English UI, a proper Permissions dropdown (acceptEdits default / yolo / ask / plan / rules), workspace-scoped edits by default (outside-workspace writes ask; `yolo`/`GAMA_WORKSPACE_SCOPE=off` opt out; secrets stay protected), a workspace Files browser with in-app viewer/editor, and per-turn provider/tool error details.
- **BYOK with many providers (18 presets):** OpenAI, OpenRouter, DeepSeek, Google Gemini (OpenAI-compatible), Groq, Mistral, Together, xAI Grok, Cerebras, DeepInfra, Fireworks, Perplexity, Moonshot, Qwen, Z.AI, OpenCode Zen, Ollama, llama.cpp or any custom OpenAI-compatible endpoint. Local models with strict Jinja chat templates work: the provider layer merges system instructions into one system message at index 0, sends a compact core toolset with trimmed local context, and retries without tools/compact context if a local server rejects the request. Click **Detect local models** in the provider settings to auto-fill installed Ollama/LM Studio/llama.cpp models (prefers installed local models). Save multiple providers (each with its own key and model), switch with Use, and type any model version. Keys stay in local `providers.json` (mode `600`) and are never returned to the UI.
- **Streaming & sessions:** streaming replies, tool cards, diff view, sessions, plan/todo, context panel, checkpoints, rewind/fork/export.
- **MCP:** consumes your own MCP servers from a registry (`~/.gamacode/mcp_servers.json`, override `GAMA_MCP_SERVERS_PATH`; also `GAMA_EXTRA_MCP`): local stdio servers (executable allowlist, no shell operators or inline eval) and, opt-in, **remote Streamable HTTP** servers (`GAMA_MCP_REMOTE=1`; SSRF-checked with DNS pinning, no redirects, headers stored as `env:`/`vault:` references, plain `http` only for loopback with `GAMA_MCP_ALLOW_LOOPBACK=1`; refused in the public external profile unless `GAMA_ALLOW_OPERATOR=1`). **OAuth 2.1 (Authorization Code + PKCE)** for remote servers via `gama_mcp_oauth.py` / the `mcp_oauth` tool (`status|start|complete|refresh|invalidate`; tokens live in a separate 0600 store and are never returned). **Scopes** (`gama_mcp_scopes.py`, `mcp_scope` tool): `project` `.mcp.json` (pending until approved; back to pending if the entry changes), `user` and `local`; precedence local > user > project. **Registry add/remove** (`POST /mcp/add`, `/mcp/remove`, both need `confirm:true`) and **per-server toggles** (`POST /mcp/servers/enable|disable|restart`, persistent) are available in Settings → MCP; the UI also has a **resources / prompts / skills browser** (`GET /mcp/resources`, `/mcp/resource`, `/mcp/prompts`, `/mcp/prompt`, `/mcp/skills`, `/mcp/skill`). Registry mutation, toggles and the browser are admin/owner-gated (the public external profile returns empty resources/prompts/skills lists). Other REST endpoints: `/mcp`, `/mcp/tools`, `/mcp/servers`, `/mcp/stats`, `/mcp/call`, `/mcp/batch`. Ships a separate standard stdio MCP server, `gama-dsc-mcp`.
- **ACP:** `gama-acp` — JSON-RPC 2.0 over stdio (protocolVersion 1) with `initialize`, `session/new`, `session/list`, `session/load`, `session/prompt`, `session/cancel`, streaming updates and permission requests.
- **Safety controls:** token auth, loopback binding in the external profile, optional scoped multi-token auth with RBAC roles (`viewer`/`developer`/`approver`/`admin`), optional offline OIDC/JWT bearer verification (`gama_rbac.py`: HS256 or RS256 against a configured secret/local JWKS file, with role/group claim mapping; no interactive SSO login or IdP discovery), permission modes (`plan`/`ask`/`acceptEdits`/`yolo`, default `acceptEdits` for the public/desktop build — workspace-scoped file edits allowed (outside workspace ask), shell/send/network ask; `yolo` is explicit opt-in, and `GAMA_DEFAULT_PERMISSION_MODE` overrides only the default) and your own `permissions.json` rules, approvals, secret redaction, CSP and X-Frame-Options. Single-tenant by design; OS sandboxing is used only when `bwrap`/`srt` is available; set `GAMA_REQUIRE_SANDBOX=1` for fail-closed shell execution in environments where sandboxing is required. Public default edits are workspace-scoped (`GAMA_WORKSPACE_SCOPE=edits`; outside-workspace writes ask/fail closed unattended); explicit `yolo` or `GAMA_WORKSPACE_SCOPE=off` restores unrestricted local FS behavior, while secret config/session files remain protected.
- **Desktop + Python + Docker:** Windows x64 Setup/portable, Linux x86_64 `.deb`/`.tar.gz`, macOS x64 `.dmg`/`.pkg` (Apple Silicon runs x64 via Rosetta 2), PyPI package, Dockerfile/compose and source install.
- **CLI tools and hardening:** `gama-agents`, `gama-goal`, `gama-oracle`, `gama-checks`, `gama-missions`, `gama-artifacts`, `gama-features`, `gama-plugin validate --strict`, `gama-harness run --json-schema/--max-budget-usd/--fallback-model/--disabled-tools/--list-tools`, `gama-harness --safe-mode`, and `gama-harness doctor` — see [docs/CLI.md](docs/CLI.md). Guardian preflight is opt-in (`GAMA_GUARDIAN=1`).
- **Optional integrations:** local CLI wrappers for Claude Code / Codex / Antigravity if already installed; no subscription credentials are bundled or proxied.

## All 66 tools

The public desktop build contains these 66 tools in its catalog (verified from the public tool catalog; schemas at `GET /mcp/tools`; the per-turn toolbox is chosen by the public `lean`/`general`/`code` mode):

| Group | Tools | What they do |
|---|---|---|
| Files & workspace (13) | `fs_read`, `fs_write`, `fs_edit`, `multi_file_edit`, `fs_move`, `fs_copy`, `fs_delete`, `fs_grep`, `fs_glob`, `find`, `file_copy`, `apply_patch`, `worktree` | Read/write/edit files, atomic multi-file edits, move/copy/delete, grep/glob, local file search, cross-machine file copy, unified patches, git worktrees |
| Code, git, tests, LSP & search (21) | `shell`, `git`, `git_push`, `git_pr`, `test_run`, `dev_run`, `diagnostics_run`, `debug_run`, `ci_status`, `ci_run`, `repomap`, `code_index`, `code_search_hybrid`, `lsp_symbols`, `lsp_definition`, `lsp_references`, `lsp_overview`, `lsp_rename`, `lsp_hover`, `lsp_servers`, `lsp_diagnostics` | Safe shell, git status/diff/log/add/commit/branch, dry-run-by-default push/PR, auto test/lint/format/build/typecheck, diagnostics, Python debugger, GitHub Actions status/run, repo map, offline code index, hybrid BM25+embedding search, full LSP symbol/reference/rename/hover/diagnostics suite |
| Web, vision, docs & media (11) | `web_search`, `web_fetch`, `vision`, `ocr_text`, `image`, `transcribe`, `make_doc`, `make_pdf`, `office_edit`, `docx_template`, `chart` | Web search/fetch, image analysis/vision model, OCR, image generation, speech-to-text, Word/Excel/PDF creation, Office editing with backup, `.docx` templates, PNG charts |
| Planning, skills & context (6) | `plan`, `todo_write`, `checkpoint`, `context_compact`, `skill`, `skill_load` | Plan mode and persistent todos, snapshots before risky changes, LLM-free deterministic session compaction, ready-made skill lookup/load |
| Local memory (4) | `memory_search`, `memory_write`, `memory_read`, `memory_forget` | Local cross-session memory with redaction, dedupe/TTL, task state, tool error→fix lessons and subagent learnings |
| Subagents & extensions (11) | `agent_types`, `subagent`, `subagent_batch`, `subagent_bg`, `subagent_status`, `subagent_cancel`, `mcp_add`, `mcp_remove`, `mcp_admin`, `skills_import`, `plugin_admin` | Subagents on the same BYOK provider (up to 8 parallel in a batch (configurable), depth 2 by default), background subagents, cancel, add/remove MCP servers, import skills, manage plugins |
| **Total** | **66 tools** | All 66 are included in the **Free** edition; there is no locked tool count |

## Editions and pricing

The **Free / Basic** edition is the full public desktop build: 66-tool catalog, three public tool modes (`lean` = 10 core + keyword extras up to 14, `general` = 30, `code` = 30), BYOK, local UI/PWA, sessions, MCP/ACP and Apache-2.0 source. **Pro / Full private installation** and **Enterprise / Personalized** are paid services/installation packages arranged by contact (no instant checkout; indicative prices exclude VAT). They deliver a private/operator installation with the hidden tool modes and hands-on setup; the Apache-2.0 license for the public Free code is not restricted by paid service plans.

| | **Free / Basic** | **Pro / Full private** | **Enterprise / Personalized** |
|---|---|---|---|
| Price | **€0** forever · self-install | **€19 / user / month** (annual, early-access indicative) or by agreement | **from €990 / month** (annual/custom) or by agreement |
| Public 66-tool catalog + BYOK | ✅ | ✅ | ✅ |
| Public tool modes `lean` (10+extras), `general` (30), `code` (30) | ✅ | ✅ | ✅ |
| Local UI/PWA, streaming, sessions, plan/todo, MCP/ACP | ✅ | ✅ | ✅ |
| Windows, Linux, macOS desktop builds | ✅ | ✅ priority builds / early access | ✅ priority builds / early access |
| Hidden modes: `max/full` (all available tools in private full profile: 263 base / 363 names with aliases in our owner setup), `business` (SQL/mail/ponuda/docs with your credentials), `cua` (HC desktop automation with HC/CUA service & machines) | — (locked in public build) | ✅ in private/operator installation with owner/admin token | ✅ |
| Personalized tool mode / custom tool subset & installation | — | ✅ | ✅ custom development |
| SQL / mail / CRM / `ponuda` integration and setup | — | ✅ with your credentials and configuration | ✅ |
| CUA / HC desktop and fleet automation setup | — | ✅ with HC/CUA service and machines | ✅ |
| Support | Community (GitHub issues) | Priority support, 1 business-day response | Dedicated support, SLA and team onboarding/training by contract |
| Onboarding | — | 30-minute onboarding call | Team onboarding and training |
| Private / air-gapped deployment | — | — | ✅ (configured; disable update check) |
| Custom tools, MCP integrations and model routing | your own MCP/plugins | ✅ | ✅ |
| Audit/evidence configuration and access policies | — | optional | ✅ by engagement |
| Commercial use | Apache-2.0 (permitted) | Apache-2.0 (permitted; support agreement optional) | Apache-2.0 (permitted; custom agreement optional) |

Notes:
- **Owner/admin token is not a license key** and does not unlock hidden modes in the public external build. Hidden modes (`max/full`, `business`, `cua`) work only in a private/operator installation (`GAMA_PROFILE=full`, non-external) with an owner/admin token.
- The 66 tools are included in the Free catalog/API; no tool is paywalled in the public build. Some tools require your own API key, optional Python packages or external services (SQL Server, mail, HC/CUA, image/vision/STT). Tool count varies with installed MCP servers/plugins.
- Paid plans cover **installation, configuration/integrations, personalized modes, desktop automation setup, support, training and maintenance** — not DRM unlocking of Apache-2.0 code. Prices are indicative and arranged by contact.

Contact for Pro/Enterprise and personalized installation: https://gamai.io/contact-en.html#demo · info@gamai.io.

## Demo and screenshots

[![GAMACODE chat in Code mode with step receipt](https://raw.githubusercontent.com/gamai-io/gama-harness/main/docs/media/gamacode-shot-chat.png)](https://raw.githubusercontent.com/gamai-io/gama-harness/main/docs/media/gamacode-demo-en.mp4)

**Watch the tool-modes demo (v2.18.5, silent):** [MP4](https://raw.githubusercontent.com/gamai-io/gama-harness/main/docs/media/gamacode-demo-en.mp4) · [WebM](https://raw.githubusercontent.com/gamai-io/gama-harness/main/docs/media/gamacode-demo-en.webm)

The new 14.8-second silent demo shows the topbar **Tools** selector switching between the public modes Lean (10+extras), General (30) and Code (30), plus a chat turn. It was recorded on a clean isolated demo instance in the public profile using a local OpenAI-compatible mock, so no real provider key or operator-only option appears; hidden Max/Full, Business and CUA modes require a private/operator installation. The previous 11-second provider-setup clip is superseded by this modes walkthrough; screenshots below show the 2.18.5 UI.

| Settings — API key | Mobile layout | Context panel |
|---|---|---|
| ![Settings](https://raw.githubusercontent.com/gamai-io/gama-harness/main/docs/media/gamacode-shot-settings.png) | ![Mobile](https://raw.githubusercontent.com/gamai-io/gama-harness/main/docs/media/gamacode-shot-mobile.png) | ![Context panel](https://raw.githubusercontent.com/gamai-io/gama-harness/main/docs/media/gamacode-shot-panel.png) |

## Install from PyPI

```bash
pip install gama-harness
# configure HARNESS_LLM_BASE / HARNESS_LLM_KEY / HARNESS_MODEL and GAMA_HARNESS_TOKEN
gama-harness serve
# UI: http://127.0.0.1:7125/ui
```

Maintainers: see [docs/RELEASING.md](docs/RELEASING.md) for the release checklist and PyPI trusted-publishing setup (no PyPI tokens are stored in the repo).

Console commands installed with the package: `gama-harness`, `gama-acp`, `gama-tui`, `gama-config`, `gama-plugin`, `gama-eval`, `gama-dsc-mcp` (`gama-dsc-mcp --help`), `gama-agents`, `gama-artifacts`, `gama-missions`, `gama-checks`, `gama-doctor`, `gama-features`, `gama-goal`, `gama-oracle`, `gama-safemode`, `gama-import`, `gama-codex-exec`, `gama-notebook`, `gama-memory-bank`, `gama-headless-events`.

## Desktop installers (no Python required)

Download the installer for your platform from [GitHub Releases](https://github.com/gamai-io/gama-harness/releases) (built by the `Desktop Installers` workflow):

- **Windows x64:** `GAMACODE-Setup-<version>-windows-x64.exe` — per-user install to `%LOCALAPPDATA%\GAMACODE`, Start Menu + Desktop shortcut, uninstaller. Portable zip also available (`GAMACODE-<version>-windows-x64-portable.zip`).
- **Linux x86_64:** `GAMACODE-<version>-linux-amd64.deb` (`sudo apt install ./GAMACODE-*.deb` or `sudo dpkg -i ...`) or `GAMACODE-<version>-linux-amd64.tar.gz` (`./install.sh` for a per-user install to `~/.local/share/GAMACODE`).
- **macOS x64:** `GAMACODE-<version>-macOS-x64.pkg` / `GAMACODE-<version>-macOS-x64.dmg` (Apple Silicon runs the x64 app via Rosetta 2). Unsigned builds: right-click → Open, or run `xattr -dr com.apple.quarantine /Applications/GAMACODE.app`.

Each desktop bundle includes its own Python runtime and the web UI. On first launch it creates `config.env` with a random local token and opens `http://127.0.0.1:7125/ui`. Add your API key in **Settings (gear) → AI provider & API key**, or point it to a local OpenAI-compatible endpoint. No account is required; keys and sessions stay on your machine.

**Direct downloads:** [latest release](https://github.com/gamai-io/gama-harness/releases/latest) — Windows Setup `.exe` / portable `.zip`, Linux `.deb` / `.tar.gz`, macOS `.pkg` / `.dmg`, plus checksums (`SHA256SUMS`).

Build installers locally:

```bash
pip install pyinstaller requests
python packaging/build_desktop.py --outdir dist --name GAMACODE   # creates dist/GAMACODE + portable zip
# Linux:
GAMA_ARCH=amd64 bash packaging/linux/build_linux.sh              # .tar.gz + .deb
# macOS:
GAMA_ARCH=$(uname -m) bash packaging/macos/build_macos.sh        # .dmg + .pkg
# Windows (after build_desktop.py, with Inno Setup 6 installed):
ISCC.exe /DMyAppVersion=1.0.0 /DBundleDir=dist\GAMACODE packaging\windows\gamacode.iss
```

## Quick start (from source)

Requirements: Python **3.10+**, one free TCP port (default `7125`), and an API key or local OpenAI-compatible endpoint for real model answers.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e .
cp .env.example .env
# edit .env: set GAMA_HARNESS_TOKEN, HARNESS_LLM_BASE, HARNESS_LLM_KEY, HARNESS_MODEL
python3 gama_harness.py
```

Open `http://127.0.0.1:7125/ui` and use the token from `.env` (or configure `GAMA_REQUIRE_TOKEN_LOOPBACK=1` as shown in `.env.example`).

Docker:

```bash
docker compose -f packaging/docker-compose.yml up -d
```

Linux service (systemd):

```bash
sudo bash packaging/install.sh --rootless --port 7125
```

Windows (PowerShell, per-user, no Administrator required):

```powershell
powershell -ExecutionPolicy Bypass -File packaging\windows\install_windows.ps1
```

New here? Start with [docs/FIRST_10_MINUTES.md](docs/FIRST_10_MINUTES.md) (guided install, verify with `doctor`, connect a model, first UI/CLI/TUI turn). If something fails, check [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

See [docs/FIRST_10_MINUTES.md](docs/FIRST_10_MINUTES.md), [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md), [docs/QUICKSTART.md](docs/QUICKSTART.md), [docs/INSTALL.md](docs/INSTALL.md), [docs/CLI.md](docs/CLI.md), [docs/TOOLS.md](docs/TOOLS.md), [docs/API.md](docs/API.md), [docs/UPGRADE.md](docs/UPGRADE.md), [docs/ECOSYSTEM.md](docs/ECOSYSTEM.md) and [docs/SUPPORT.md](docs/SUPPORT.md).

## BYOK provider setup

### From the web UI (recommended)

1. Open `http://127.0.0.1:7125/ui` and click the **Settings** (gear) button.
2. Open the **AI provider & API key** tab.
3. Pick a preset (OpenAI, OpenRouter, DeepSeek, Google Gemini, Groq, Mistral, Together, local Ollama, or Custom OpenAI-compatible), paste your API key, and edit the model if needed. For local AI choose **Ollama (local)**, leave the API key blank, click **Detect local models**, pick the installed model and **Save & use**.
4. Click **Test connection**, then **Save & use**.

The key is stored only on your machine in `providers.json` next to the server (mode `600` on Unix). The UI never displays the stored key again.

### From environment variables

Set an OpenAI-compatible endpoint and key in `.env` or `config.env`:

```bash
HARNESS_LLM_BASE=https://api.openai.com/v1
HARNESS_LLM_KEY=your-key
HARNESS_MODEL=gpt-4o-mini
```

Or copy `config/providers.example.json` to `providers.json` and fill in your providers/models. Keys are read from environment variables or `providers.json`; keep the file `chmod 600` and never commit it.

Native provider adapters are opt-in per provider with `"api": "anthropic"` (Anthropic Messages API) or `"api": "gemini"` (Gemini generateContent). Without `api`, providers keep using the OpenAI-compatible `/chat/completions` endpoint. In **Settings → AI provider & API key**, use the **API format** selector or the native Anthropic / Google Gemini presets; **Test connection** uses the selected native endpoint.

## Security and deployment model

The core is designed for **single-tenant** self-hosting by a trusted owner. The `external` profile binds to `127.0.0.1`, requires a token, and (with `GAMA_FS_TENANT_ONLY=1`, set by `gama init`) narrows filesystem roots; see [SECURITY.md](https://github.com/gamai-io/gama-harness/blob/main/SECURITY.md) before exposing the service. Optional RBAC tokens (`gama_auth.py`: `viewer`/`developer`/`approver`/`admin` roles → `read`/`chat`/`write`/`approvals`/`admin` scopes) and offline OIDC/JWT bearer verification (`gama_rbac.py`, HS256/RS256 with a local secret or JWKS/PEM file, `exp`/`nbf`/issuer/audience checks, role/group mapping) gate HTTP routes by scope, but they do **not** make the core a multi-tenant sandbox or provide interactive SSO login/IdP discovery. For public or multi-user hosting, place it behind TLS (reverse proxy or private-net Serve) and do not treat the core approval layer as hostile multi-tenant isolation. Approvals and OS sandboxing (`bwrap`/`srt`) are opt-in/available where installed; on Windows/macOS shell commands run as the user unless you add your own isolation. Unattended runs (schedules, background jobs/subagents, API/headless) inherit the default `acceptEdits` and therefore need explicit allow rules or `GAMA_PERMISSION_MODE=yolo` when no approver is present.

### Security-related environment variables

| Variable | Effect |
|---|---|
| `GAMA_PERMISSION_MODE` | Explicit permission mode (`default`/`plan`/`ask`/`acceptEdits`/`yolo`). Wins over the default and is the explicit way to opt into `yolo`; a per-session mode (UI or `POST /permissions/mode`) overrides it. |
| `GAMA_DEFAULT_PERMISSION_MODE` | Changes only the default used when no explicit mode is set. Without it, public/desktop/external builds default to `acceptEdits` (workspace-scoped file edits allowed, outside workspace ask; shell/send/network ask); other private installs default to `default`. |
| `GAMA_WORKSPACE_SCOPE` | `edits` (default) scopes `acceptEdits`/`default` write paths to workspace roots; `off`/`0`/`false`/`no`/`legacy` restores legacy wide-FS behavior. Add roots with `GAMA_WORKDIR`/`GAMA_PROJECT_DIR`/`GAMA_FS_EXTRA_ROOTS` (extra roots widen access). |
| `GAMA_REQUIRE_SANDBOX=1` | Fail-closed shell: `shell`/`run` return `blocked: sandbox_required` when no `bwrap`/`srt` sandbox is available or sandboxing is bypassed/disabled. Unset by default. |
| `GAMA_DEVICE_AUTH_ALLOW_PRIVATE=1` | Lets a non-external (owner) deployment auto-auth devices from private LAN/tailnet addresses. Default: `/device/auth` is loopback-only; external builds never allow it. |
| `GAMA_DEVICE_AUTH_TRUSTED_PROXIES` | Comma-separated proxy socket IPs whose `X-Forwarded-*` headers are honored for device auth (only relevant with `GAMA_DEVICE_AUTH_ALLOW_PRIVATE=1`; default `127.0.0.1,::1`). |
| `GAMA_DEVICE_TOKEN_TTL_S` | Device token lifetime in seconds (default `43200` = 12 h; clamped to 300–86400). |
| `GAMA_AUTH_TOKENS=1` | Enables scoped multi-token auth from the tokens file (`gama_auth.py`, hashes only; roles `viewer`/`developer`/`approver`/`admin`). |
| `GAMA_OIDC_ISSUER`, `GAMA_OIDC_AUDIENCE` | Required to enable offline OIDC/JWT bearer verification; tokens must match the exact issuer and audience. |
| `GAMA_OIDC_SECRET` / `GAMA_OIDC_HMAC_SECRET` | HS256 signing secret (HMAC_SECRET takes precedence). `alg=none` and unsupported algorithms are always rejected. |
| `GAMA_OIDC_JWKS_FILE` | Local JWKS JSON or PEM public-key file for RS256 verification (no network fetch). |
| `GAMA_OIDC_ROLE_CLAIM`, `GAMA_OIDC_ROLE_MAP`, `GAMA_OIDC_DEFAULT_ROLE` | Role/group claim selection (default: `roles`/`groups`/`role`), optional group→role map (`group:role,...` or JSON), and fallback role (default `viewer`; empty rejects unmapped tokens). |
| `GAMA_OIDC_LEEWAY` | Clock-skew leeway in seconds for `exp`/`nbf` (clamped to 0–300; default `0`). |

## Optional integrations

- **Claude Code / Codex / Antigravity CLI** — optional local CLI wrappers if installed and configured on the same host; no subscription credentials are included or proxied.
- **MCP servers** — supply your own servers via the MCP registry or `GAMA_EXTRA_MCP`; remote Streamable HTTP is opt-in (`GAMA_MCP_REMOTE=1`); no third-party secrets are bundled. Starter skills, custom agents, commands, plugins and MCP configs are documented in [docs/ECOSYSTEM.md](docs/ECOSYSTEM.md).
- **Database/big-compute tools** — disabled or unconfigured until you supply credentials/endpoints.

## Development and tests

```bash
python3 -m py_compile gama_harness.py
bash scripts/clean_install_smoke.sh
bash packaging/test_packaging.sh
```

See [CONTRIBUTING.md](https://github.com/gamai-io/gama-harness/blob/main/CONTRIBUTING.md). Report security issues privately as described in [SECURITY.md](https://github.com/gamai-io/gama-harness/blob/main/SECURITY.md).

## Project

Website: https://gamai.io · Hugging Face Space (static showcase): https://huggingface.co/spaces/BH-Language-AI/gamacode (org) · https://huggingface.co/spaces/renatoschust/gamacode (personal) · Contact: info@gamai.io

## Citation

For the current software release, cite the GitHub release or PyPI package:

> Schust, Renato. (2026). *GAMACODE 2.18.5 — free, self-hosted AI coding agent (66-tool catalog, Lean/General/Code modes, BYOK, local UI/PWA)* [Software]. GitHub. https://github.com/gamai-io/gama-harness/releases/tag/v2.18.5

The Zenodo concept DOI https://doi.org/10.5281/zenodo.25565077 currently resolves to the latest archived record (**1.62.86**, 51 tools); **2.18.5 is not yet archived on Zenodo**. When a new version is deposited, cite its version DOI.

```bibtex
@software{schust_gamacode_1_95_1_2026,
  author    = {Schust, Renato},
  title     = {GAMACODE 2.18.5 — free, self-hosted AI coding agent (66-tool catalog, Lean/General/Code modes, BYOK, local UI/PWA)},
  year      = {2026},
  publisher = {GitHub},
  version   = {2.18.5},
  url       = {https://github.com/gamai-io/gama-harness/releases/tag/v2.18.5}
}
```
