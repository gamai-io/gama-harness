# Quickstart

1. Install Python 3.10+ and create a directory for runtime data.
2. Install from source: `pip install -e .` (or use Docker).
3. Copy `.env.example` to `.env`, set `GAMA_HARNESS_TOKEN` to a long random value, and set:
   - `HARNESS_LLM_BASE` — OpenAI-compatible base URL (for example `https://api.openai.com/v1`)
   - `HARNESS_LLM_KEY` — your API key
   - `HARNESS_MODEL` — a model available on that endpoint
4. Start: `python3 gama_harness.py` (or `gama-harness serve` after installation).
5. Check: `curl http://127.0.0.1:7125/health`.
6. Open `http://127.0.0.1:7125/ui`. On localhost the UI obtains its token automatically.
7. Open **Settings (gear) → AI provider & API key**, choose a provider preset (or Custom OpenAI-compatible), pick the **API format** (OpenAI-compatible, Anthropic Messages API, or Google Gemini API), paste your API key, test the connection, and click **Save & use**. This writes `providers.json` (mode `600`).
8. Optional: configure providers via environment variables/`providers.json` (copy `config/providers.example.json`) or add MCP servers with `GAMA_EXTRA_MCP`.

On Windows, run `powershell -ExecutionPolicy Bypass -File packaging\windows\install_windows.ps1` for a per-user install and Desktop shortcut.

For production: set `GAMA_PROFILE=external`, keep the service behind a TLS reverse proxy, and review `SECURITY.md`.
