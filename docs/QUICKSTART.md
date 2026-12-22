# Quickstart

1. Install Python 3.10+ and create a directory for runtime data.
2. Install from source: `pip install -e .` (or use Docker).
3. Copy `.env.example` to `.env`, set `GAMA_HARNESS_TOKEN` to a long random value, and set:
   - `HARNESS_LLM_BASE` — OpenAI-compatible base URL (for example `https://api.openai.com/v1`)
   - `HARNESS_LLM_KEY` — your API key
   - `HARNESS_MODEL` — a model available on that endpoint
4. Start: `python3 gama_harness.py` (or `gama-harness serve` after installation).
5. Check: `curl http://127.0.0.1:7125/health`.
6. Open `http://127.0.0.1:7125/ui` and enter the token in the UI settings/token menu.
7. Optional: configure additional providers in `providers.json` (copy `config/providers.example.json`) or add MCP servers with `GAMA_EXTRA_MCP`.

On Windows, run `powershell -ExecutionPolicy Bypass -File packaging\windows\install_windows.ps1` for a per-user install and Desktop shortcut.

For production: set `GAMA_PROFILE=external`, keep the service behind a TLS reverse proxy, and review `SECURITY.md`.
