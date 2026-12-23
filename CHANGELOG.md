# Changelog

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
