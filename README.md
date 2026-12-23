# GAMACODE — GAMA Harness

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25565078.svg)](https://doi.org/10.5281/zenodo.25565078) [![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

**GAMA Harness** is a self-hosted, single-tenant AI agent workbench: one Python process with a web UI/PWA, HTTP API, agent tool loop, MCP gateway, memory, sessions, approvals, sandboxing, optional subagents, and optional local CLI integrations.

Bring your own model API key (BYOK). No built-in credentials, no telemetry by default.

**License:** Apache-2.0. See [LICENSE](LICENSE).

**Launch post:** [GAMACODE 1.62.86 is out — free, self-hosted, 51 tools, your own API key](https://dev.to/renatoschustdot/gamacode-16286-is-out-a-free-self-hosted-ai-coding-agent-with-51-tools-and-your-own-api-key-1399) (dev.to).

## Demo and screenshots

[![GAMACODE chat with tool card](docs/media/gamacode-shot-chat.png)](docs/media/gamacode-demo-en.mp4)

**Watch the 11-second English demo:** [MP4](docs/media/gamacode-demo-en.mp4) · [WebM](docs/media/gamacode-demo-en.webm)

The demo shows: Settings → AI provider & API key → connection test → save → chat streaming → a real `fs_glob` tool call.

| Settings — API key | Mobile layout | Context panel |
|---|---|---|
| ![Settings](docs/media/gamacode-shot-settings.png) | ![Mobile](docs/media/gamacode-shot-mobile.png) | ![Context panel](docs/media/gamacode-shot-panel.png) |

## Features

- Web UI/PWA at `/ui` with mobile layout, tool cards, diffs, plans, sessions, and an Agent View.
- OpenAI-compatible model providers, configurable per deployment (see `.env.example` and `config/providers.example.json`).
- Native tools for files, code, shell, web, documents, SQL (optional), and verification.
- MCP gateway (`/mcp/call`, `/mcp/tools`) with optional user-supplied MCP servers via `GAMA_EXTRA_MCP`.
- Hooks (`hooks.json`), rules, session resume/rewind/fork, checkpoints, worktrees, LSP helpers, ACP stdio server, scheduled jobs.
- Security controls for self-hosting: token auth, scoped multi-token mode, `external` profile, loopback binding, approvals, secret redaction, CSP/XSS guards.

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

## Install from PyPI

```bash
pip install gama-harness
# configure HARNESS_LLM_BASE / HARNESS_LLM_KEY / HARNESS_MODEL and GAMA_HARNESS_TOKEN
gama-harness serve
# UI: http://127.0.0.1:7125/ui
```

Optional console commands installed with the package: `gama-harness`, `gama-acp`, `gama-tui`, `gama-config`, `gama-plugin`, `gama-eval`, `gama-dsc-mcp` (stdio MCP server: `gama-dsc-mcp --help`).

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

See [docs/QUICKSTART.md](docs/QUICKSTART.md), [docs/INSTALL.md](docs/INSTALL.md), and [docs/API.md](docs/API.md).

## BYOK provider setup

### From the web UI (recommended)

1. Open `http://127.0.0.1:7125/ui` and click the **Settings** (gear) button.
2. Open the **AI provider & API key** tab.
3. Pick a preset (OpenAI, OpenRouter, DeepSeek, Groq, Mistral, Together AI, local Ollama, or Custom OpenAI-compatible), paste your API key, and edit the model if needed.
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

The core is designed for **single-tenant** self-hosting by a trusted owner. The `external` profile binds to `127.0.0.1`, requires a token, and defaults to tenant filesystem roots; see [SECURITY.md](SECURITY.md) before exposing the service. For public or multi-user hosting, place it behind TLS (reverse proxy or Tailscale Serve) and do not treat the core approval layer as hostile multi-tenant isolation.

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

> Šuster, Renato. (2026). *GAMACODE 1.62.86 — free, self-hosted AI coding agent (51 tools, BYOK, local UI/PWA)* [Software]. Zenodo. https://doi.org/10.5281/zenodo.25565078

```bibtex
@software{suster_gamacode_1_62_86_2026,
  author    = {Šuster, Renato},
  title     = {GAMACODE 1.62.86 — free, self-hosted AI coding agent (51 tools, BYOK, local UI/PWA)},
  year      = {2026},
  publisher = {Zenodo},
  version   = {1.62.86},
  doi       = {10.5281/zenodo.25565078},
  url       = {https://doi.org/10.5281/zenodo.25565078}
}
```
