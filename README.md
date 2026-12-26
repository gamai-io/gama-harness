# GAMACODE — GAMA Harness

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25565078.svg)](https://doi.org/10.5281/zenodo.25565078) [![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE) [![PyPI](https://img.shields.io/pypi/v/gama-harness.svg)](https://pypi.org/project/gama-harness/)

**GAMACODE** is a free, self-hosted, single-user AI agent for coding and general work. One local Python process gives you a web UI/PWA, streaming chat, **66 tools**, bring-your-own-key model providers, sessions, approvals, an MCP gateway and an ACP stdio bridge. No account, no bundled keys, no telemetry by default. Apache-2.0.

- Website: https://gamai.io/gamacode-en.html
- PyPI: https://pypi.org/project/gama-harness/ (`pip install gama-harness`)
- Releases: https://github.com/gamai-io/gama-harness/releases
- Hugging Face Space (static showcase): https://huggingface.co/spaces/BH-Language-AI/gamacode
- Zenodo DOI: https://doi.org/10.5281/zenodo.25565078
- Launch post: https://dev.to/renatoschustdot/gamacode-16286-is-out-a-free-self-hosted-ai-coding-agent-with-61-tools-and-your-own-api-key-1399

## Project status

**Active development (beta).** GAMACODE follows a consolidated public release cadence: releases are batched (planned versions plus security hotfixes), not published on every commit. The current public desktop build (`v1.87.0`) ships **66 tools** and is a local, self-hosted single-user agent. APIs and behavior may change — see [CHANGELOG.md](CHANGELOG.md).

## What GAMACODE can do

- **Local agent workbench:** one stdlib-only Python process on `:7125`, local web UI/PWA, HTTP API, SSE streaming, workspace tools, session history/search/pin/fork/export/rewind and resume checkpoint, plan/todo and context panel.
- **66 tools included:** files, shell/run, git, tests, CI, debug, LSP, web, documents, OCR/vision, audio transcription, charts, local memory, subagents and more — [all 66 names below](#all-66-tools).
- **Cross-session local memory:** `memory_search`, `memory_write`, `memory_read` and `memory_forget` keep user facts/preferences, task state, tool error→fix lessons and subagent learnings in a local JSON store (`~/.gamacode/memory.json`, no network, secret redaction, dedupe/TTL, prompt-injection cap). Explicit "remember"/"forget" requests work across sessions and subagents, and repeated failing tool calls are intercepted with hints from remembered fixes.
- **Cross-session conversation memory (harness):** every completed turn is archived in `_conversation_archive.jsonl` (0600, secret-scrubbed); every new session/agent automatically receives a compact scope-filtered `CROSS-SESSION CONVERSATION MEMORY` block with recent conversations and query-relevant hits from other sessions, so agents working anywhere through the harness remember prior conversations without being asked. `session_recall` searches the durable archive too, and `/clear` forgets that session (`GAMA_CONV_MEMORY=0` disables).
- **Reasoning & thinking UX:** while working, the assistant streams its reasoning in an open panel with an animated three-dot thinking indicator; after the answer it collapses, and reopening an old session restores the saved reasoning and collapsible tool-call flow.
- **Subagents & extensibility:** `subagent`, `subagent_batch` (4 parallel) and `subagent_bg` use the same configured provider/API key (for example one DeepSeek key) and run at depth 1 (a subagent cannot spawn further subagents); add MCP servers, import skills and manage plugins from the same build or edit the harness itself (Apache-2.0).
- **In-app Update & self-update:** sidebar **Update** button checks `https://gamai.io/update.json` (GitHub fallback), highlights when a new version exists, and shows the latest version + notes. On Windows and Linux, **Install update & restart** downloads the new build, verifies its SHA256 against `SHA256SUMS`, replaces the app files and restarts automatically — preserving `config.env`, `providers.json`, API keys and sessions (manual download links remain as fallback). Auto-check runs quietly once per 6h.
- **Desktop behavior:** parallel sessions (each tab has its own run/queue state), a real new message via Send (explicit Queue button with Resume), streamed reasoning with animated thinking dots while working, collapsed reasoning and tool steps after the answer (click to expand), restored when reopening old sessions, automatic scroll-to-bottom, Bosnian/English UI, a proper Permissions dropdown (yolo / acceptEdits / ask / plan / rules), full local filesystem access by default (secrets stay protected), a workspace Files browser with in-app viewer/editor, and per-turn provider/tool error details.
- **BYOK with many providers:** OpenAI, OpenRouter, DeepSeek, Google Gemini (OpenAI-compatible), Groq, Mistral, Together, xAI Grok, Cerebras, DeepInfra, Fireworks, Perplexity, Moonshot, Qwen, Z.AI, OpenCode Zen, Ollama, llama.cpp or any custom OpenAI-compatible endpoint. Local models with strict Jinja chat templates work: the provider layer merges system instructions into one system message at index 0, sends a compact core toolset with trimmed local context, and retries without tools/compact context if a local server rejects the request. Click **Detect local models** in the provider settings to auto-fill installed Ollama/LM Studio/llama.cpp models (prefers installed local models). Save multiple providers (each with its own key and model), switch with Use, and type any model version. Keys stay in local `providers.json` (mode `600`) and are never returned to the UI.
- **Streaming & sessions:** streaming replies, tool cards, diff view, sessions, plan/todo, context panel, checkpoints, rewind/fork/export.
- **MCP:** consumes your own stdio MCP servers via `GAMA_EXTRA_MCP`; exposes REST endpoints `/mcp`, `/mcp/tools`, `/mcp/servers`, `/mcp/stats`, `/mcp/call`, `/mcp/batch`; ships a separate standard stdio MCP server, `gama-dsc-mcp`.
- **ACP:** `gama-acp` — JSON-RPC 2.0 over stdio (protocolVersion 1) with `initialize`, `session/new`, `session/list`, `session/load`, `session/prompt`, `session/cancel`, streaming updates and permission requests.
- **Safety controls:** token auth, loopback binding in the external profile, optional scoped multi-token auth, permission modes (`plan`/`ask`/`acceptEdits`/`yolo`, default `yolo` for the local desktop build) and your own `permissions.json` rules, approvals, secret redaction, CSP and X-Frame-Options. Single-tenant by design; OS sandboxing is used only when `bwrap`/`srt` is available. Filesystem access is not restricted to the install directory in the local desktop build (secret config/session files remain protected).
- **Desktop + Python + Docker:** Windows x64 Setup/portable, Linux x86_64 `.deb`/`.tar.gz`, macOS x64 `.dmg`/`.pkg` (Apple Silicon runs x64 via Rosetta 2), PyPI package, Dockerfile/compose and source install.
- **Optional integrations:** local CLI wrappers for Claude Code / Codex / Antigravity if already installed; no subscription credentials are bundled or proxied.

## All 66 tools

The public desktop build exposes exactly these 66 tools (verified from the public tool catalog; schemas at `GET /mcp/tools`):

| Group | Tools | What they do |
|---|---|---|
| Files & workspace (13) | `fs_read`, `fs_write`, `fs_edit`, `multi_file_edit`, `fs_move`, `fs_copy`, `fs_delete`, `fs_grep`, `fs_glob`, `find`, `file_copy`, `apply_patch`, `worktree` | Read/write/edit files, atomic multi-file edits, move/copy/delete, grep/glob, local file search, cross-machine file copy, unified patches, git worktrees |
| Code, git, tests, LSP & search (21) | `shell`, `git`, `git_push`, `git_pr`, `test_run`, `dev_run`, `diagnostics_run`, `debug_run`, `ci_status`, `ci_run`, `repomap`, `code_index`, `code_search_hybrid`, `lsp_symbols`, `lsp_definition`, `lsp_references`, `lsp_overview`, `lsp_rename`, `lsp_hover`, `lsp_servers`, `lsp_diagnostics` | Safe shell, git status/diff/log/add/commit/branch, dry-run-by-default push/PR, auto test/lint/format/build/typecheck, diagnostics, Python debugger, GitHub Actions status/run, repo map, offline code index, hybrid BM25+embedding search, full LSP symbol/reference/rename/hover/diagnostics suite |
| Web, vision, docs & media (11) | `web_search`, `web_fetch`, `vision`, `ocr_text`, `image`, `transcribe`, `make_doc`, `make_pdf`, `office_edit`, `docx_template`, `chart` | Web search/fetch, image analysis/vision model, OCR, image generation, speech-to-text, Word/Excel/PDF creation, Office editing with backup, `.docx` templates, PNG charts |
| Planning, skills & context (6) | `plan`, `todo_write`, `checkpoint`, `context_compact`, `skill`, `skill_load` | Plan mode and persistent todos, snapshots before risky changes, LLM-free deterministic session compaction, ready-made skill lookup/load |
| Local memory (4) | `memory_search`, `memory_write`, `memory_read`, `memory_forget` | Local cross-session memory with redaction, dedupe/TTL, task state, tool error→fix lessons and subagent learnings |
| Subagents & extensions (11) | `agent_types`, `subagent`, `subagent_batch`, `subagent_bg`, `subagent_status`, `subagent_cancel`, `mcp_add`, `mcp_remove`, `mcp_admin`, `skills_import`, `plugin_admin` | Subagents on the same BYOK provider (up to 4 parallel in a batch, depth 1), background subagents, cancel, add/remove MCP servers, import skills, manage plugins |
| **Total** | **66 tools** | All 66 are included in the **Free** edition; there is no locked tool count |

## Editions and pricing

The **Free** edition is the full public desktop build — all 66 tools, BYOK, local UI/PWA, sessions, MCP and Apache-2.0 source. **Pro** and **Enterprise** add support, workflow packs and deployment options; they are arranged by contact/early access (no instant checkout). Prices are indicative, excluding VAT.

| | **Free** | **Pro** | **Enterprise** |
|---|---|---|---|
| Price | **€0** forever · self-install | **€19 / user / month** (annual) · early access | **from €990 / month** (annual or custom) |
| All 66 tools + BYOK (8 providers) | ✅ | ✅ | ✅ |
| Local UI/PWA, streaming, sessions, plan/todo, checkpoints | ✅ | ✅ | ✅ |
| MCP gateway + ACP stdio + `gama-dsc-mcp` | ✅ | ✅ | ✅ |
| Windows, Linux, macOS desktop builds | ✅ | ✅ | ✅ |
| Updates from GitHub Releases | ✅ | ✅ + priority builds / early access | ✅ + priority builds / early access |
| Apache-2.0 license and source code | ✅ | ✅ | ✅ |
| Community support (GitHub issues) | ✅ | ✅ | ✅ |
| Pro workflow packs (MCP recipes, skill templates, agent prompts) | — | ✅ | ✅ |
| Support | Community (GitHub issues) | Priority support, 1 business-day response | Dedicated support, SLA and team onboarding/training |
| Commercial license | Apache-2.0 | Commercial license for teams up to 5 users | Custom/enterprise terms; invoice, contract and annual license |
| Onboarding | — | 30-minute onboarding call | Team onboarding and training |
| Private / air-gapped deployment | — | — | ✅ |
| SSO/OIDC + SCIM integration | — | — | Planned |
| Audit/evidence pack and access policies | — | — | ✅ |
| Custom tools, MCP integrations and model routing | — | — | ✅ |

Contact for Pro/Enterprise: https://gamai.io/contact-en.html#demo · info@gamai.io. The Apache-2.0 license for the Free code is not restricted by the paid support/deployment plans.

## Demo and screenshots

[![GAMACODE chat with tool card](docs/media/gamacode-shot-chat.png)](docs/media/gamacode-demo-en.mp4)

**Watch the 11-second English demo:** [MP4](docs/media/gamacode-demo-en.mp4) · [WebM](docs/media/gamacode-demo-en.webm)

The demo shows: Settings → AI provider & API key → connection test → save → chat streaming → a real `fs_glob` tool call.

| Settings — API key | Mobile layout | Context panel |
|---|---|---|
| ![Settings](docs/media/gamacode-shot-settings.png) | ![Mobile](docs/media/gamacode-shot-mobile.png) | ![Context panel](docs/media/gamacode-shot-panel.png) |

## Install from PyPI

```bash
pip install gama-harness
# configure HARNESS_LLM_BASE / HARNESS_LLM_KEY / HARNESS_MODEL and GAMA_HARNESS_TOKEN
gama-harness serve
# UI: http://127.0.0.1:7125/ui
```

Console commands installed with the package: `gama-harness`, `gama-acp`, `gama-tui`, `gama-config`, `gama-plugin`, `gama-eval`, `gama-dsc-mcp` (`gama-dsc-mcp --help`).

## Desktop installers (no Python required)

Download the installer for your platform from [GitHub Releases](../../releases) (built by the `Desktop Installers` workflow):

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

See [docs/QUICKSTART.md](docs/QUICKSTART.md), [docs/INSTALL.md](docs/INSTALL.md), [docs/TOOLS.md](docs/TOOLS.md) and [docs/API.md](docs/API.md).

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

## Security and deployment model

The core is designed for **single-tenant** self-hosting by a trusted owner. The `external` profile binds to `127.0.0.1`, requires a token, and defaults to tenant filesystem roots; see [SECURITY.md](SECURITY.md) before exposing the service. For public or multi-user hosting, place it behind TLS (reverse proxy or private-net Serve) and do not treat the core approval layer as hostile multi-tenant isolation. Approvals and OS sandboxing (`bwrap`/`srt`) are opt-in/available where installed; on Windows/macOS shell commands run as the user unless you add your own isolation.

## Optional integrations

- **Claude Code / Codex / Antigravity CLI** — optional local CLI wrappers if installed and configured on the same host; no subscription credentials are included or proxied.
- **MCP servers** — supply your own servers via `GAMA_EXTRA_MCP`; no third-party secrets are bundled.
- **Database/big-compute tools** — disabled or unconfigured until you supply credentials/endpoints.

## Development and tests

```bash
python3 -m py_compile gama_harness.py
bash scripts/clean_install_smoke.sh
bash packaging/test_packaging.sh
```

See [CONTRIBUTING.md](CONTRIBUTING.md). Report security issues privately as described in [SECURITY.md](SECURITY.md).

## Project

Website: https://gamai.io · Hugging Face Space (static showcase): https://huggingface.co/spaces/BH-Language-AI/gamacode (org) · https://huggingface.co/spaces/renatoschust/gamacode (personal) · Contact: info@gamai.io

## Citation

If you use GAMACODE in research or a product, cite the archived release:

> Šuster, Renato. (2026). *GAMACODE 1.87.0 — free, self-hosted AI coding agent (66 tools, BYOK, local UI/PWA)* [Software]. Zenodo. https://doi.org/10.5281/zenodo.25565078

```bibtex
@software{suster_gamacode_1_62_88_2026,
  author    = {Šuster, Renato},
  title     = {GAMACODE 1.87.0 — free, self-hosted AI coding agent (66 tools, BYOK, local UI/PWA)},
  year      = {2026},
  publisher = {Zenodo},
  version   = {1.87.0},
  doi       = {10.5281/zenodo.25565078},
  url       = {https://doi.org/10.5281/zenodo.25565078}
}
```
