# First 10 minutes

Get GAMACODE running locally, verified with the doctor, connected to a model, and take one turn from the web UI, CLI and TUI.

## 1. Choose an install path

| Path | Best for | Commands |
|---|---|---|
| Desktop installers | No Python needed | Download from [Releases](https://github.com/gamai-io/gama-harness/releases): Windows `GAMACODE-Setup-<version>-windows-x64.exe`, Linux `.deb`/`.tar.gz`, macOS `.pkg`/`.dmg` (Apple Silicon uses Rosetta 2) |
| PyPI | Existing Python 3.10+ | `pip install gama-harness` then `gama-harness serve` |
| Source checkout | Development, latest `main` | `python3 -m venv .venv && . .venv/bin/activate`, `pip install -e .`, `cp .env.example .env`, edit `.env`, `python3 gama_harness.py` |
| Docker Compose | Container/VM deployment | `cd packaging && cp gama-harness.env.example .env`, fill `.env`, `docker compose up -d --build` |
| Linux systemd | Long-running host service | `sudo bash packaging/install.sh --rootless --port 7125` |
| Windows script | Per-user, no Administrator | `powershell -ExecutionPolicy Bypass -File packaging\windows\install_windows.ps1` |
| macOS script | Source install helper | `bash packaging/macos/install_macos.sh` or `python3 gama_harness.py` |

Notes:

- The server port and host are configured by environment (`HARNESS_PORT`,
  `GAMA_HOST`/`HARNESS_HOST`, default `127.0.0.1`) or `harness.json` in the
  data directory. `gama-harness serve`/`start` does not take flags; any extra
  arguments are discarded.
- Docker Compose maps host port `${HARNESS_PORT:-7125}:7125`; the container
  always listens on internal port `7125` and stores state at `/data`
  (`GAMA_DATA_DIR=/data`, `GAMA_STATE_DIR=/data/state`).
- Desktop builds create `config.env` with a random local token on first launch
  and open `http://127.0.0.1:7125/ui`.
- The packaged `packaging/gama-harness` wrapper is a systemd management shell script (see [TROUBLESHOOTING.md](TROUBLESHOOTING.md)); the pip console script is the full CLI (`run`, `onboard`, `doctor`, `serve`).

## 2. Verify the installation

Check the server is alive (no token needed):

```bash
curl -s http://127.0.0.1:7125/health
gama-harness version
```

Run the diagnostics against your env file (exits non-zero on any `FAIL`):

```bash
gama-harness doctor --env /etc/gama-harness.env
gama-harness doctor --env /etc/gama-harness.env --json
gama-harness doctor --env .env --config-only   # typed Settings checks only
gama-harness show --env /etc/gama-harness.env  # safe Settings JSON, no secrets
```

`gama-doctor --env PATH --json` is the same unified doctor. A healthy public
external install reports `OK` for `settings`, `external bind`,
`loopback token`, `token`, `env perms`, `providers config`, `mcp config` and
`/health`. Optional warnings such as `llm key` or
`sandbox: bwrap/srt not found on PATH (optional)` do not block startup.

On systemd installs the wrapper also provides a quick shell check:
`gama-harness status`, `gama-harness doctor`, `gama-harness logs -f`.

## 3. Token and first login

The `external` profile always requires a token (`GAMA_HARNESS_TOKEN`). All
routes except `/health`, `/ui`, PWA assets and `/device/auth` return
`401 {"ok":false,"err":"bad token"}` without `X-Token` or
`Authorization: Bearer <token>`.

- On loopback, the UI obtains a short-lived token automatically via
  `/device/auth`. That endpoint is loopback-only for external installs and
  returns `403` otherwise; on a remote browser paste the token from your env
  file (or `config.env`) into the UI.
- `gama-harness init --env PATH --profile external` (same as
  `gama-config init`) writes the env file with mode `0600`, a random token,
  `GAMA_PROFILE=external`, `GAMA_HOST=127.0.0.1`,
  `GAMA_REQUIRE_TOKEN_LOOPBACK=1`, `GAMA_FS_TENANT_ONLY=1` and
  `GAMA_PERMISSION_MODE=acceptEdits`.

## 4. Connect a model provider

Option A — web UI (recommended): **Settings (gear) → AI provider & API key**,
pick a preset (OpenAI, OpenRouter, DeepSeek, Groq, Mistral, local Ollama or
Custom OpenAI-compatible), paste your key, choose the API format, click
**Test connection** then **Save & use**. This writes `providers.json` (mode
`600`).

Option B — env file (`/etc/gama-harness.env`, `config.env` or `.env`):

```bash
HARNESS_LLM_BASE=https://api.openai.com/v1
HARNESS_LLM_KEY=<your-api-key>
HARNESS_MODEL=<your-model-name>
```

Option C — interactive wizard:

```bash
gama-harness onboard --env-file ~/.gamacode/local.env --profile external \
  --port 7125 --model deepseek/deepseek-v4-pro --api-key <your-api-key> \
  --validate --yes --json
```

- `onboard` writes the env file and, for `external`, generates a random token.
  `--api-key` only writes `DEEPSEEK_API_KEY` or `DEEPINFRA_API_KEY` (chosen
  from the model/provider). Never commit env files.
- The default env path is `/etc/gama-harness.env`; use a writable path with
  `--env-file` when not running as root.
- If the file already exists without `--force`, `onboard` exits `1` with
  "env fajl vec postoji ... nista nije promijenjeno". `--force` updates while
  preserving existing token and keys.
- The server discovers env from `<appdir>/config.env` or `<appdir>/.env`,
  `GAMACODE_ENV=<abs path>`, or `/etc/gama-harness.env`
  (`GAMA_HARNESS_ENVFILE`). A pip-installed console script run from another
  directory does not auto-read `./.env`.

## 5. First chat, tool modes and approvals

Open `http://127.0.0.1:7125/ui` and send a message.

- **Tool modes** (topbar **Tools** selector, also `tool_mode` /
  `X-Gama-Tool-Mode`, `GET /tool-modes`): `lean` (default public mode, 10 core
  tools plus keyword extras up to 14), `general` (30 tools), `code` (30 coding
  tools). Owner/private installs default to `code`; hidden `max/full`,
  `business` and `cua` modes require a non-external owner installation.
- **Permission modes** (Permissions dropdown, or `POST /permissions/mode`):
  `plan`, `ask`, `acceptEdits` (default), `yolo`. The default `acceptEdits`
  allows workspace-scoped file edits; writes outside the workspace and
  shell/send/network actions ask first. `yolo` is explicit opt-in.
- Unattended runs (API/headless, background jobs, schedules) inherit
  `acceptEdits` and fail closed when an approval is needed — add explicit
  `permissions.json` allow rules or set the mode deliberately.
- If you install `bwrap` or `srt`, shell commands are sandboxed; setting
  `GAMA_REQUIRE_SANDBOX=1` makes shell/run fail with
  `blocked: sandbox_required` when no sandbox is available.

## 6. First CLI and TUI turn

```bash
gama-harness run "objasni ovaj repo" --no-stream
gama-harness run "vrati JSON" --json --permission-mode plan --model <model>
gama-harness run --list-tools --json

gama-tui --health
gama-tui --list-models
gama-tui --get-permission-mode
gama-tui
```

- CLI auth: `--token` or `GAMA_TOKEN` / `GAMA_HARNESS_TOKEN` (`GAMA_TOKEN`
  wins). URL: `--url` or `GAMA_HARNESS_URL` (base URL; `/chat` is appended).
- Useful `run` flags: `--stream`/`--no-stream`, `--verbose`, `--sid`, `--continue`,
  `--max-steps`, `--timeout`, `--max-budget-usd`, `--fallback-model`,
  `--disabled-tools`, `--json-schema`.
- `gama-tui` refuses to send a token over plain HTTP to a non-loopback host;
  use HTTPS or a loopback tunnel.

## 7. Where things live

| Item | Location |
|---|---|
| Server env | `/etc/gama-harness.env` (systemd) or `config.env`/`.env` in app dir; `GAMACODE_ENV` overrides |
| Provider keys | `providers.json` (mode `600`) or env; `~/.gamacode/providers.json` checked by doctor |
| Runtime data | `GAMA_DATA_DIR` if set, else the app `WORKDIR`; Docker `/data` (`GAMA_STATE_DIR=/data/state`) |
| Sessions | `_sessions.json`, `_sessions_meta.json`, `_conversation_archive.jsonl` under data dir |
| Local memory | `~/.gamacode/memory.json` |
| MCP registry | `~/.gamacode/mcp_servers.json` (`GAMA_MCP_SERVERS_PATH`) |
| Logs | `journalctl -u gama-harness` (systemd), `harness.log`, or `docker logs gamacode-harness` |
| Desktop config | `config.env` and `providers.json` next to the app/user data dir; preserved across in-app updates |

## 8. Next steps

- [QUICKSTART.md](QUICKSTART.md) — condensed setup checklist · [UPGRADE.md](UPGRADE.md) — upgrade, backup and rollback
- [TROUBLESHOOTING.md](TROUBLESHOOTING.md) — errors, doctor rows, backups, migration · [SUPPORT.md](SUPPORT.md) — where to get help
- [CLI.md](CLI.md) — `run`, TUI, `gama-agents`, `gama-goal` · [TOOLS.md](TOOLS.md) and [API.md](API.md) — tool catalog and HTTP API
- [ECOSYSTEM.md](ECOSYSTEM.md) — add your own skill, custom agent, slash command, plugin or MCP server from shipped starters
