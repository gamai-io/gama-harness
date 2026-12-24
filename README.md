# GAMACODE — GAMA Harness

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25565078.svg)](https://doi.org/10.5281/zenodo.25565078) [![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE) [![PyPI](https://img.shields.io/pypi/v/gama-harness.svg)](https://pypi.org/project/gama-harness/)

**GAMACODE** is a free, self-hosted, single-user AI agent for coding and general work. One local Python process gives you a web UI/PWA, streaming chat, **61 tools**, bring-your-own-key model providers, sessions, approvals, an MCP gateway and an ACP stdio bridge. No account, no bundled keys, no telemetry by default. Apache-2.0.

- Website: https://gamai.io/gamacode-en.html
- PyPI: https://pypi.org/project/gama-harness/ (`pip install gama-harness`)
- Releases: https://github.com/gamai-io/gama-harness/releases
- Hugging Face Space (static showcase): https://huggingface.co/spaces/BH-Language-AI/gamacode
- Zenodo DOI: https://doi.org/10.5281/zenodo.25565078
- Launch post: https://dev.to/renatoschustdot/gamacode-16286-is-out-a-free-self-hosted-ai-coding-agent-with-51-tools-and-your-own-api-key-1399

## Project status

**Active development (beta).** GAMACODE is under continuous development: bugs are fixed, tools and packaging improve, and benchmarks are re-run and published as the harness evolves. The public desktop build (`v1.63.9`) ships **61 tools**; the full development/operator harness has a larger internal tool catalog and is where the benchmark history below was measured. APIs and behavior may change — see [CHANGELOG.md](CHANGELOG.md) and [docs/BENCHMARKS.md](docs/BENCHMARKS.md).

## What GAMACODE can do

- **Local agent workbench:** one stdlib-only Python process on `:7125`, local web UI/PWA, HTTP API, SSE streaming, workspace tools, session history/search/pin/fork/export/rewind and resume checkpoint, plan/todo and context panel.
- **61 tools included:** files, shell/run, git, tests, CI, debug, LSP, web, documents, OCR/vision, audio transcription, charts, MCP and more — [all 61 names below](#all-61-tools).
- **Subagents & extensibility:** `subagent`, `subagent_batch` (4 parallel) and `subagent_bg` use the same configured provider/API key (for example one DeepSeek key) and can nest up to depth 3; add MCP servers, import skills and manage plugins from the same build or edit the harness itself (Apache-2.0).
- **In-app Update & self-update:** sidebar **Update** button checks `https://gamai.io/update.json` (GitHub fallback), highlights when a new version exists, and shows the latest version + notes. On Windows and Linux, **Install update & restart** downloads the new build, verifies its SHA256 against `SHA256SUMS`, replaces the app files and restarts automatically — preserving `config.env`, `providers.json`, API keys and sessions (manual download links remain as fallback). Auto-check runs quietly once per 6h.
- **Desktop behavior:** parallel sessions (each tab has its own run/queue state), a real new message via Send (explicit Queue button with Resume), collapsed tool steps and reasoning (click to expand), automatic scroll-to-bottom, Bosnian/English UI, a proper Permissions dropdown (yolo / acceptEdits / ask / plan / rules), full local filesystem access by default (secrets stay protected), a workspace Files browser with in-app viewer/editor, and per-turn provider/tool error details.
- **BYOK with many providers:** OpenAI, OpenRouter, DeepSeek, Google Gemini (OpenAI-compatible), Groq, Mistral, Together, xAI Grok, Cerebras, DeepInfra, Fireworks, Perplexity, Moonshot, Qwen, Z.AI, OpenCode Zen, Ollama, llama.cpp or any custom OpenAI-compatible endpoint. Local models with strict Jinja chat templates work: the provider layer merges system instructions into one system message at index 0, sends a compact core toolset with trimmed local context, and retries without tools/compact context if a local server rejects the request. Click **Detect local models** in the provider settings to auto-fill installed Ollama/LM Studio/llama.cpp models (prefers `agentmujo` if present). Save multiple providers (each with its own key and model), switch with Use, and type any model version. Keys stay in local `providers.json` (mode `600`) and are never returned to the UI.
- **Streaming & sessions:** streaming replies, tool cards, diff view, sessions, plan/todo, context panel, checkpoints, rewind/fork/export.
- **MCP:** consumes your own stdio MCP servers via `GAMA_EXTRA_MCP`; exposes REST endpoints `/mcp`, `/mcp/tools`, `/mcp/servers`, `/mcp/stats`, `/mcp/call`, `/mcp/batch`; ships a separate standard stdio MCP server, `gama-dsc-mcp`.
- **ACP:** `gama-acp` — JSON-RPC 2.0 over stdio (protocolVersion 1) with `initialize`, `session/new`, `session/list`, `session/load`, `session/prompt`, `session/cancel`, streaming updates and permission requests.
- **Safety controls:** token auth, loopback binding in the external profile, optional scoped multi-token auth, permission modes (`plan`/`ask`/`acceptEdits`/`yolo`, default `yolo` for the local desktop build) and your own `permissions.json` rules, approvals, secret redaction, CSP and X-Frame-Options. Single-tenant by design; OS sandboxing is used only when `bwrap`/`srt` is available. Filesystem access is not restricted to the install directory in the local desktop build (secret config/session files remain protected).
- **Desktop + Python + Docker:** Windows x64 Setup/portable, Linux x86_64 `.deb`/`.tar.gz`, macOS x64 `.dmg`/`.pkg` (Apple Silicon runs x64 via Rosetta 2), PyPI package, Dockerfile/compose and source install.
- **Optional integrations:** local CLI wrappers for Claude Code / Codex / Antigravity if already installed; no subscription credentials are bundled or proxied.

## All 61 tools

The public desktop build exposes exactly these 61 tools (verified from the public tool catalog; schemas at `GET /mcp/tools`):

| Group | Tools | What they do |
|---|---|---|
| Files & workspace (13) | `fs_read`, `fs_write`, `fs_edit`, `multi_file_edit`, `fs_move`, `fs_copy`, `fs_delete`, `fs_grep`, `fs_glob`, `find`, `file_copy`, `apply_patch`, `worktree` | Read/write/edit files, atomic multi-file edits, move/copy/delete, grep/glob, local file search, cross-machine file copy, unified patches, git worktrees |
| Code, git, tests, LSP & search (21) | `shell`, `git`, `git_push`, `git_pr`, `test_run`, `dev_run`, `diagnostics_run`, `debug_run`, `ci_status`, `ci_run`, `repomap`, `code_index`, `code_search_hybrid`, `lsp_symbols`, `lsp_definition`, `lsp_references`, `lsp_overview`, `lsp_rename`, `lsp_hover`, `lsp_servers`, `lsp_diagnostics` | Safe shell, git status/diff/log/add/commit/branch, dry-run-by-default push/PR, auto test/lint/format/build/typecheck, diagnostics, Python debugger, GitHub Actions status/run, repo map, offline code index, hybrid BM25+embedding search, full LSP symbol/reference/rename/hover/diagnostics suite |
| Web, vision, docs & media (11) | `web_search`, `web_fetch`, `vision`, `ocr_text`, `image`, `transcribe`, `make_doc`, `make_pdf`, `office_edit`, `docx_template`, `chart` | Web search/fetch, image analysis/vision model, OCR, image generation, speech-to-text, Word/Excel/PDF creation, Office editing with backup, `.docx` templates, PNG charts |
| Planning, skills & context (6) | `plan`, `todo_write`, `checkpoint`, `context_compact`, `skill`, `skill_load` | Plan mode and persistent todos, snapshots before risky changes, LLM-free deterministic session compaction, ready-made skill lookup/load |
| Subagents & extensions (10) | `agent_types`, `subagent`, `subagent_batch`, `subagent_bg`, `subagent_status`, `mcp_add`, `mcp_remove`, `mcp_admin`, `skills_import`, `plugin_admin` | Subagents on the same BYOK provider (up to 4 parallel in a batch, nested depth 3), background subagents, add/remove MCP servers, import skills, manage plugins |
| **Total** | **61 tools** | All 61 are included in the **Free** edition; there is no locked tool count |

## The trust layer — a harness that does not lie

GAMACODE executes; GAMA's trust layer checks the work instead of trusting the model's `ok:true`.

- **Decision OS — decide before the tool:** deterministic precheck + calibrated classifier map an action to READ / DRAFT / SEND / IRREVERSIBLE and attach an `expected_evidence_spec`. L0 decision p50 **2.31 ms**; deterministic core **0.30 ms**; no extra LLM call (n=500 / n=2000).
- **Mandate — one approval, one effect:** a signed, one-shot grant bound to the exact effect, agent and session; the broker holds the provider credential; destructive commands are blocked; optional post-quantum **Ed25519 + ML-DSA-65**. Offline stdlib verifier; mandatory signed receipts are MIT.
- **SIGIL — evidence, not claims:** receipt carries `sha256(args)`, `sha256(result)`, `decision_hash`, previous hash and a hash chain; Ed25519 signature when a key is configured; verify offline. **1,000 receipts · chain valid · 0 errors.**

**Scope & limits:** a signed grant proves that a key listed in `allowed_signers` approved exactly this effect and that it was spent once; the receipt verifies offline. It is **not a bank's confirmation, not proof of a person's identity and not independently audited** — both verifiers are written by the same author. Core **Apache-2.0**, `gama-mandate` **MIT**. It does not replace legal advice or guarantee business correctness.

Links: [Decision OS](https://gamai.io/decision-os-en.html) · [Mandate](https://gamai.io/mandate-en.html) · [SIGIL](https://gamai.io/sigil-en.html) · [Verify a receipt](https://gamai.io/verify.html) · [Evidence stack](https://gamai.io/evidence-stack-en.html)

## CUA / CUA+ — computer use that can show its work

- **CUA (measured):** **GAMA-Cascade — 1,355/1,581 = 85.71%** on ScreenSpot-Pro (text 92.94%, icon 74.01%), listed as **GAMA-Cascade** on the [official leaderboard](https://gui-agent.github.io/grounding-leaderboard) (avg 0.85705). Raw predictions + 108-line scorer: https://github.com/gamai-io/gama-cua (evidence origin: https://github.com/gamai-io/cua) · report: https://huggingface.co/BH-Language-AI/gama-cascade-sspro
- **Best single model:** `lumi-vl-27b-cua-v2` — **78.30%** with 50% zoom / **72.49%** without (full 1,581, per-item predictions published; gain over v1 +0.44 pp is not statistically significant). Compact model: `lumi-vl-8b-cua-hard-v1` — 71.16% with zoom.
- **Caveats:** thresholds tuned on ScreenSpot-Pro (split-half minimum 84.83%, not held-out); cascade includes a CC-BY-NC-SA component; 85.71% is a grounding hit, not an autonomous agent. Real desktop sanity run: 36/40 (n=40, pseudo-ground-truth).
- **CUA+ (in development):** CUA inside Human Compute, Decision OS and SIGIL — every desktop action gated and receipted via the `gama-cua` MCP server (formerly `gamacua`; 12 tools, hash-chained receipt per action, offline verify; v1.0.0; NOCA-inspired controls: observation-bound actions, reconciliation instead of replay, exact-call approvals, evidence-gated completion; actions opt-in, read-only by default): https://github.com/gamai-io/gama-cua. **No CUA+ benchmark is claimed yet.**

## BH Language models — from scratch and fine-tuned

**67 model repositories and 75 datasets** on [Hugging Face](https://huggingface.co/BH-Language-AI) (23 Dec 2026) — Bosnian models, datasets, tokenizers and evaluations. Full cards and caveats: [models page](https://gamai.io/models-en.html).

| Model / result | Type | Headline metric | Link |
|---|---|---:|---|
| `bs-sft-1.2b-v5` | from scratch (1.2B; base trained on 20B tokens) | **62.06** overall, BosnianBench v3.0 (2,704 items) | [HF](https://huggingface.co/BH-Language-AI/bs-sft-1.2b-v5) |
| `bs-sft-375m-v4` | from scratch (375M) | **47.18** overall, BosnianBench v3.0 | [HF](https://huggingface.co/BH-Language-AI/bs-sft-375m-v4) |
| `bs-sft-1.2b-v8` | from scratch reading specialist | **85.64%** MC, BosnianBench v3.1 | [HF](https://huggingface.co/BH-Language-AI/bs-sft-1.2b-v8) |
| `bs-chat-2.4b-rag-v3` | from scratch RAG reader | **81.6%** joint answer + citation, sealed250 (internal, n=250) | [HF](https://huggingface.co/BH-Language-AI/bs-chat-2.4b-rag-v3) |
| `bs-qwen35-9b-agent-nonthink-v08` | fine-tuned (Qwen3.5-9B LoRA) | **98.6%** tool bench (71/72, internal) | [HF](https://huggingface.co/BH-Language-AI/bs-qwen35-9b-agent-nonthink-v08) |
| `bh-agentmujo-2-9b-lora` | fine-tuned agent | tool **0.900** / args **0.923** / safety 1.000 / JSON 1.000 (48-case bench) | [HF](https://huggingface.co/BH-Language-AI/bh-agentmujo-2-9b-lora) |
| `bh-speech-1-2b` | fine-tuned ASR | WER **14.83** / CER **5.31** (FLEURS bs, 925 clips; as-recorded, per-clip hypotheses not published) | [HF](https://huggingface.co/BH-Language-AI/bh-speech-1-2b) |
| `bh-embed-118m-bs` | fine-tuned embedding | R@10 **93.43** (tied with base e5-small, not better) | [HF](https://huggingface.co/BH-Language-AI/bh-embed-118m-bs) |

These are measured internal/development results with per-model caveats and licences — not a “state of the art” claim. Dataset: https://huggingface.co/datasets/BH-Language-AI/bosnianbench

## Editions and pricing

The **Free** edition is the full public desktop build — all 61 tools, BYOK, local UI/PWA, sessions, MCP and Apache-2.0 source. **Pro** and **Enterprise** add support, workflow packs and deployment options; they are arranged by contact/early access (no instant checkout). Prices are indicative, excluding VAT.

| | **Free** | **Pro** | **Enterprise** |
|---|---|---|---|
| Price | **€0** forever · self-install | **€19 / user / month** (annual) · early access | **from €990 / month** (annual or custom) |
| All 61 tools + BYOK (8 providers) | ✅ | ✅ | ✅ |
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

## Benchmarks and measured history

GAMACODE's harness has been measured since **October 2026** across coding, tool-use and agent-reliability tasks. These are the best measured results on the development harness; they are historical development results, not a claim that the 61-tool public desktop build tops any leaderboard. Full dates, protocols, artifacts and caveats are in [docs/BENCHMARKS.md](docs/BENCHMARKS.md).

| Benchmark (development harness) | Best measured result | Date | Protocol / caveat |
|---|---:|---|---|
| SWE-bench Verified mini20 | **12/16 = 75.0%** | 2026-12-17 | internal pinned-env runner; 16-instance sample; official Docker run was 6/16 = 37.5% (2026-11-13) |
| SWE-bench-Lite sample (pytest dev subset) | **8/17 = 47%** | 2026-12-02 | 17-task sample; broader 29-task sample ≈ 41% (7/17 dev, 5/12 test); not full SWE-bench |
| SWE-lite internal benchmark (10 tasks) | **10/10 fixed** | 2026-11-13 | hidden tests 10/10, 0 tamper; internal mini suite |
| Aider polyglot (Python) | **32/34** | 2026-11-29 | Python subset; $0.42 |
| BFCL V4 | **95.0% simple · 94.0% multiple · 91.5% parallel · 76.67% irrelevance** | 2026-11-29 | external tool-calling benchmark |
| Internal eval pass@k | **60/60** (20 tasks ×3) | 2026-10-22 | pass@1=pass@3=1.000; internal code/sql/fact/format set |
| Internal eval hard / regression suites | **30/30** hard (10 ×3); code10 33/33; code_hard 23/23; code_ext 17/17; code_session 9/9; human_hard 10/10; robust 16/16; general20 20/20; deep5 5/5; canary 10/10 (0 FP) | Oct–Nov 2026 | internal regression suites on the full development harness |
| Head-to-head vs opencode | **18/18 vs 18/18** (6 Exercism tasks ×2) | 2026-12-02 | same model `deepseek-flash`; harness 288.2 s |

**History, not just highlights:** the first Oct 2026 coding scoreboard was 6/6 (mostly a speed test); SWE-lite grew to 10/10 with hidden tests; the official SWE-bench Verified Docker mini20 scored **6/16 = 37.5%** on 2026-11-13; honest SWE-bench-Lite samples were **36–47%**; and the 2026-12-17 pinned-env mini20 rerun reached **12/16 = 75%**. We publish both the wins and the weaker numbers. Older summaries listed “swe_lite 23/23, eval 41/41, live 10/10” — those were **pytest test counts and tool probes**, not 23 solved SWE tasks; [docs/BENCHMARKS.md](docs/BENCHMARKS.md) documents the corrections, withdrawn figures and protocols. The development tree is actively tested (413 test files); benchmark runs will be updated as the harness is fixed and improved.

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

The core is designed for **single-tenant** self-hosting by a trusted owner. The `external` profile binds to `127.0.0.1`, requires a token, and defaults to tenant filesystem roots; see [SECURITY.md](SECURITY.md) before exposing the service. For public or multi-user hosting, place it behind TLS (reverse proxy or Tailscale Serve) and do not treat the core approval layer as hostile multi-tenant isolation. Approvals and OS sandboxing (`bwrap`/`srt`) are opt-in/available where installed; on Windows/macOS shell commands run as the user unless you add your own isolation.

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

> Šuster, Renato. (2026). *GAMACODE 1.62.88 — free, self-hosted AI coding agent (51 tools, BYOK, local UI/PWA)* [Software]. Zenodo. https://doi.org/10.5281/zenodo.25565078

```bibtex
@software{suster_gamacode_1_62_88_2026,
  author    = {Šuster, Renato},
  title     = {GAMACODE 1.62.88 — free, self-hosted AI coding agent (51 tools, BYOK, local UI/PWA)},
  year      = {2026},
  publisher = {Zenodo},
  version   = {1.62.88},
  doi       = {10.5281/zenodo.25565078},
  url       = {https://doi.org/10.5281/zenodo.25565078}
}
```
