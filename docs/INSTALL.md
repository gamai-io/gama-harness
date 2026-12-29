# Installation

## Linux (systemd)

```bash
sudo bash packaging/install.sh --rootless --port 7125
sudo systemctl status gama-harness
```

The installer copies the release tree to `~/.gamacode`, creates `/etc/gama-harness.env` (mode 600) with a generated token, installs the CLI, and registers the service. Inspect `packaging/install.sh --dry-run` first.

## Docker

```bash
docker compose -f packaging/docker-compose.yml up -d --build
```

Provide secrets at runtime via `--env-file` or compose environment; do not bake keys into the image. The container listens on `7125`; expose it only behind a reverse proxy with TLS.

The compose files persist state in a named volume mounted at `/data` (`GAMA_DATA_DIR=/data`, `GAMA_STATE_DIR=/data/state`): sessions, uploads, plans, checkpoints/rewind, `out/` artifacts and usage ledger survive `docker compose down && up` (but **`down -v` deletes the volume**). Back up with a `tar` of the volume; see `packaging/README_DOCKER.md` for backup/restore and migration commands. `GAMA_DATA_DIR` is unset by default outside Docker, so desktop/Solo installs keep their existing layout and permissions.

## Desktop installers (Windows / Linux / macOS, no Python required)

GitHub Releases from the `Desktop Installers` workflow contain native installers built with PyInstaller + native packaging:

- Windows: `GAMACODE-Setup-<version>-windows-x64.exe` (Inno Setup, per-user, Desktop/Start Menu shortcuts, uninstaller) and portable zip.
- Linux: `.deb` package and `.tar.gz` with `install.sh` (per-user install to `~/.local/share/GAMACODE`).
- macOS: `.pkg` and `.dmg` (currently `x64`; unsigned: right-click Open or remove quarantine).

No system Python is required for these bundles. On first run `config.env` is created next to the executable (or in the user data directory when installed read-only), and the UI opens at `http://127.0.0.1:7125/ui`.

## Windows (per-user, no Administrator required)

1. Install Python 3.10+ from https://www.python.org/downloads/ and enable **Add Python to PATH**.
2. Open PowerShell in the repository root and run:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\windows\install_windows.ps1
```

The installer copies GAMACODE to `%LOCALAPPDATA%\GAMACODE`, creates `config.env` with a random token, optionally asks for your OpenAI-compatible API key (or accepts `-ApiKey`, `-ApiBase`, `-Model`), creates `GAMACODE.cmd` and a Desktop shortcut, starts the server, and opens `http://127.0.0.1:7125/ui`. You can also leave the key blank and add it later in **Settings (gear) → AI provider & API key** in the web UI (presets for OpenAI, OpenRouter, DeepSeek, Groq, Mistral, Together, local Ollama, or Custom).

Useful options: `-Port 7125`, `-Prefix C:\GAMACODE`, `-NoShortcut`, `-NoStart`, `-NoPrompt`, `-InstallTask` (logon Scheduled Task, may require Administrator). Uninstall with `packaging\windows\uninstall_windows.ps1 -Prefix "$env:LOCALAPPDATA\GAMACODE"` (add `-Purge` to remove data).

## macOS

Use `packaging/macos/install_macos.sh`, or run `python3 gama_harness.py` after setting environment variables.

## Reverse proxy / TLS

Put the service behind Caddy, Nginx, or private-net Serve. Keep the app bound to loopback unless a container/reverse proxy requires otherwise, and always require a token (`GAMA_REQUIRE_TOKEN_LOOPBACK=1`).

## Configuration

Environment variables are documented in `.env.example` and `packaging/gama-harness.env.example`. Provider keys are BYOK: configured from the web UI (**Settings → AI provider & API key**) or via environment variables / a mode-600 `providers.json`.
