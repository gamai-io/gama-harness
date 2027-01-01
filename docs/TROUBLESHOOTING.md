# Troubleshooting

## 60-second triage

1. **Is it up?** `curl -s http://127.0.0.1:7125/health` — `/health` needs no
   token. If it fails, check the port and the process/service/container.
2. **What does the doctor say?**
   `gama-harness doctor --env /etc/gama-harness.env --json`
   (or `gama-doctor --env .env --json`). Exit code `1` means at least one
   `FAIL`. `WARN` rows do not stop startup.
3. **Wrong port or host?** The server reads `HARNESS_PORT` (and
   `GAMA_HOST`/`HARNESS_HOST`, default `127.0.0.1`) from env or
   `harness.json`. `gama-harness serve`/`start` discards extra flags.
4. **Auth failing?** Confirm the token in the env file matches what the client
   sends (`X-Token` or `Authorization: Bearer`).
5. **Model failing?** Look for `LLM provider is not configured`; check
   `HARNESS_LLM_BASE`, `HARNESS_LLM_KEY`, `HARNESS_MODEL` or `providers.json`.
6. **Customizations suspect?** Retry with safe mode:
   `gama-harness --safe-mode run "hello"` (disables plugins, hooks, extra MCP,
   auto-skills, conversation memory injection and hot reload).

## Common errors

| Symptom / message | Likely cause | Fix |
|---|---|---|
| `401 {"ok":false,"err":"bad token"}` | Missing/wrong token; `/device/auth` not loopback | Send `X-Token`/`Authorization: Bearer`, pass `--token`/`GAMA_TOKEN`, or paste token into UI from a real loopback browser |
| `403` on `/device/auth` | Request not from real loopback (or proxied) in external profile | Open UI on `127.0.0.1`/`localhost`, or paste the env token manually |
| `connection refused` / connection failed | Server not running, wrong port/host, or bound to another interface | Start service, confirm `HARNESS_PORT`, test `curl /health` |
| `Ne mogu bindati port 7125` / port bind error | Port already in use or address unavailable | Stop the other process or set `HARNESS_PORT` in env/`harness.json` |
| `LLM provider is not configured` | No key/endpoint/model configured | Add provider in **Settings → AI provider & API key** or set `HARNESS_LLM_BASE`/`HARNESS_LLM_KEY`/`HARNESS_MODEL` and restart |
| `gama-harness serve` ignores a port flag | `serve`/`start` discard all extra arguments | Set `HARNESS_PORT` (and `GAMA_HOST`) in env/`harness.json`; restart |
| `env fajl vec postoji ... nista nije promijenjeno` | `onboard` refuses to overwrite existing env | Add `--force` (keeps existing token/keys) or use a new `--env-file` |
| Token is `replace-with-a-long-random-token` | Copied `.env.example` and never generated one | `python3 -c "import secrets; print(secrets.token_urlsafe(32))"` and set `GAMA_HARNESS_TOKEN` |
| `[FAIL] env perms: ocekivano 600, dobijeno 640` | Rootless systemd installer sets `0640 root:gama` while typed doctor expects `600` | For root installs `chmod 600`; rootless keeps `0640` so user `gama` can read — see below |
| `[FAIL] external profil mora bindati localhost (ili GAMA_ALLOW_PUBLIC_BIND=1)` | `GAMA_HOST` is not loopback | Set `GAMA_HOST=127.0.0.1` or explicitly set `GAMA_ALLOW_PUBLIC_BIND=1` |
| `[FAIL] external bind: host=...` | Bind host not allowed for external profile | Use loopback or allowed public-bind opt-in |
| `[FAIL] loopback token: mora biti 1 za external` | `GAMA_REQUIRE_TOKEN_LOOPBACK` unset/0 | Set `GAMA_REQUIRE_TOKEN_LOOPBACK=1` |
| `[FAIL] token: external zahtijeva GAMA_HARNESS_TOKEN` | Empty token in external profile | Generate token and set `GAMA_HARNESS_TOKEN` |
| `[FAIL] providers config: invalid JSON` | Corrupt `providers.json` | Fix/remove the file; re-add provider via UI |
| `[FAIL] mcp config: ...` | Invalid `mcp_servers.json` | Fix JSON (must be object/list) or remove the file |
| `[WARN] llm key: nema kljuca u env fajlu...` | Key only in `providers.json`/systemd drop-in | OK if provider works; else add key |
| `[WARN] sandbox: bwrap/srt not found on PATH (optional)` | No OS sandbox installed | Optional; install `bwrap`/`srt` or ignore |
| `blocked: sandbox_required` | `GAMA_REQUIRE_SANDBOX=1` without `bwrap`/`srt` | Install sandbox helper or unset `GAMA_REQUIRE_SANDBOX` |
| Shell/edit action asks or fails closed | Default `acceptEdits` workspace scope, unattended run needs approval | Approve interactively, add `permissions.json` allow rule, or set mode explicitly |
| PowerShell blocks installer script | Execution policy | `powershell -ExecutionPolicy Bypass -File packaging\windows\install_windows.ps1` |
| macOS refuses app ("unidentified developer") | Unsigned build/quarantine | Right-click → Open, or `xattr -dr com.apple.quarantine /Applications/GAMACODE.app` |
| TUI refuses URL | Plain HTTP to non-loopback host | Use `https://` or a loopback address/tunnel |
| `unknown command 'doctor'` / missing `run`/`onboard` | You are running the bash wrapper `packaging/gama-harness` | Use pip console script or `python3 gama_harness.py run`; wrapper has no `serve` |

## Port, host and binding

- Server port comes from `HARNESS_PORT` (or `harness.json`, default `7125`).
  The systemd wrapper `packaging/gama-harness` additionally falls back to
  `GAMA_HARNESS_PORT`; the Python server itself reads `HARNESS_PORT`. Host
  comes from `GAMA_HOST`/`HARNESS_HOST`, default `127.0.0.1`.
- `gama-harness serve` and `start` discard extra CLI arguments; use env or
  `harness.json` for the port and host, then restart.
- The `external` profile requires a loopback bind unless you set
  `GAMA_ALLOW_PUBLIC_BIND=1`; containers set `GAMA_HOST=0.0.0.0` behind the
  published port and still require a token.
- On systemd installs the generated unit contains `Environment=HARNESS_PORT=@PORT@`;
  changing the env file port alone is not enough — edit the unit (then
  `systemctl daemon-reload`) or re-run `install.sh --port <port>`.
- On Docker, the compose file maps `${HARNESS_PORT:-7125}:7125`; if the host
  port is changed, the container still listens on internal `7125`. Health
  checks inside the container use `127.0.0.1:7125/health`.

## Auth and tokens

- `/health`, `/ui`, PWA assets and `/device/auth` are unauthenticated; every
  other route requires a token via `X-Token` or `Authorization: Bearer`.
- `/device/auth` auto-mints only for a real loopback client (no proxy headers)
  in external profile; otherwise it returns `403` and you paste the token from
  env into the UI.
- `gama-harness show --env PATH` prints safe Settings JSON without secrets;
  use it to confirm profile/host/port/permission mode.

## Rootless permission mismatch

`packaging/install.sh --rootless` (via `packaging/gama-harness`) sets
`/etc/gama-harness.env` to `0640 root:gama` so the service user can read it.
`gama_config doctor` expects `0600` and therefore reports
`env perms: ocekivano 600, dobijeno 640` as `FAIL`; the bash wrapper doctor
only warns. Options: keep `0640` if the rootless service must read it (treat
this row as expected), or do a normal root install where the file stays `0600
root:root`. Do not make the env file world-readable.

## Placeholder tokens and onboard behavior

- Copying `.env.example` leaves `GAMA_HARNESS_TOKEN=replace-with-a-long-random-token`.
  `onboard --force` preserves an existing token, so it will **not** replace
  this placeholder. Generate a real token:

  ```bash
  python3 -c "import secrets; print(secrets.token_urlsafe(32))"
  ```

  and put it in `GAMA_HARNESS_TOKEN` (then restart).
- `onboard` writes `/etc/gama-harness.env` by default; as a non-root user use
  `--env-file ~/.gamacode/local.env` or similar writable path.
- `onboard --api-key` only writes `DEEPSEEK_API_KEY` or `DEEPINFRA_API_KEY`
  depending on model/provider; other providers are configured in the UI or by
  editing env/`providers.json`.

## CLI and service wrapper

`packaging/gama-harness` (installed by `install.sh`) is a bash service manager:
`start|stop|restart|status|logs|init|doctor|version|eval|tui|acp|run|onboard|plugin`.
It has **no** `serve`; its `doctor` takes no flags and runs shell checks
(python, port, env file, token, embedded config checks, `/health`, disk). Its
`PREFIX` defaults to `/opt/gama-harness`, while `install.sh` defaults to
`$HOME/.gamacode`; set `GAMA_PREFIX=~/.gamacode` if using the wrapper with
that layout. For flag support (`--env`, `--json`, `--config-only`) use the pip
console script `gama-harness doctor`.

## Sandbox, approvals and unsafe-looking blocks

- `blocked: sandbox_required` appears when `GAMA_REQUIRE_SANDBOX=1` is set and
  neither `bwrap` nor `srt` is on `PATH` (or sandboxing is bypassed). Install a
  helper, or unset the variable if fail-closed shell is not required.
- Default `acceptEdits` permits workspace-scoped file edits; writes outside the
  workspace and shell/send/network calls ask for approval. `yolo` and
  `GAMA_WORKSPACE_SCOPE=off` opt out of workspace scoping, but secret
  config/session files stay protected.
- Unattended runs (headless CLI/API, background jobs/subagents, schedules)
  inherit `acceptEdits` and fail closed when an approval cannot be collected.
  Supply explicit allow rules in `permissions.json` or set the permission mode
  deliberately for that run (`--permission-mode` on `gama-harness run`).
- Config/secret files such as `.env`, `providers.json`, `harness.json` and
  `/etc/gama-harness.env` are protected from tool writes and downloads.

## Windows and macOS notes

- Windows: if PowerShell blocks the installer, run
  `powershell -ExecutionPolicy Bypass -File packaging\windows\install_windows.ps1`.
  No Administrator is required for the per-user install; optional
  `-InstallTask` may require elevation.
- macOS: unsigned builds may be blocked by Gatekeeper/quarantine. Right-click
  the app → **Open**, or clear quarantine with
  `xattr -dr com.apple.quarantine /Applications/GAMACODE.app`. Apple Silicon
  runs the x64 build via Rosetta 2.
- On Windows/macOS shell commands run as your user unless you provide your own
  isolation; `bwrap`/`srt` OS sandboxing is Linux-oriented.

## Save changes on systemd installs

- The systemd unit templates `Environment=HARNESS_PORT=@PORT@` at install time.
  Changing only `HARNESS_PORT` in `/etc/gama-harness.env` does not override the
  unit value; re-run `sudo bash packaging/install.sh ... --port <port>` or edit
  the unit and `systemctl daemon-reload`.
- After editing env/`providers.json`, restart the service
  (`systemctl restart gama-harness` or `gama-harness restart`).
- `serve` does not accept port/host flags; use env or `harness.json`.

## Upgrade, backup and rollback

| Install | Upgrade | Rollback | Preserved |
|---|---|---|---|
| Desktop | In-app **Update**, or download installer | Reinstall previous installer | `config.env`, `providers.json`, keys, sessions |
| PyPI | `pip install -U gama-harness` | `pip install gama-harness==<old>` | Config/data dirs |
| Source | `git pull && pip install -e .` | `git checkout <old tag>` + `pip install -e .` | Config/data dirs |
| systemd | Re-run `packaging/install.sh` | Restore backup + old tree/unit | Env file and data (keep backups) |
| Docker | `docker compose up -d --build` | Re-tag/run previous image with same volume | Named volume `/data` |

Back up: env file, `providers.json`, `harness.json`, `_sessions*.json`,
`_conversation_archive.jsonl`, `plans/`, `uploads/`, `out/`, and any state
directory. Roll back by restoring the previous code/image **and** backups,
then restart and verify `/health`.

See [UPGRADE.md](UPGRADE.md) for step-by-step commands.

## Migration notes

- **Docker volume layout:** older compose mounted the volume at
  `/opt/gama-harness/.gamacode/out`; move root files into `/data/out/`
  (`usage.jsonl`, `audit.jsonl`, `trace.jsonl`). Old containers that kept
  sessions in the container layer can be migrated with
  `docker cp gamacode-harness:/opt/gama-harness/_sessions.json ./state/` (and
  `_sessions_meta.json`, `_session_owners.json`, `_conversation_archive.jsonl`,
  `plans/`, `uploads/`).
- **Bind mounts** for `/data` must be writable by uid `10001`
  (`sudo chown -R 10001:0 ./state`). `docker compose down -v` deletes state.
  See [packaging/README_DOCKER.md](../packaging/README_DOCKER.md).
- **Data directory:** outside Docker `GAMA_DATA_DIR` is unset and data lives
  beside the app (`WORKDIR`); in Docker it is `/data` with
  `GAMA_STATE_DIR=/data/state`.
- **Env discovery:** `<appdir>/config.env` or `<appdir>/.env`, `GAMACODE_ENV`
  (absolute path), or `/etc/gama-harness.env` via `GAMA_HARNESS_ENVFILE`.
  The installed console script does not read `./.env` from another directory.
- **Systemd port/env:** re-run installer with `--port`; env file path is
  `/etc/gama-harness.env` unless `GAMA_ENV_FILE` was set.
- **Importing other agent configs:** `gama-import --root . --json` prints a
  dry-run plan; add `--apply` to write only the planned files inside `--root`.
  It does not migrate GAMA env/provider settings.

## Diagnostics and support

```bash
gama-harness doctor --env /etc/gama-harness.env --json
gama-harness doctor --env /etc/gama-harness.env --config-only
gama-harness --safe-mode run "hello"
gama-safemode --json
gama-tui --health
```

Safe mode (`--safe-mode` / `gama-safemode`) disables user customizations to
isolate plugin/hook/MCP issues; if it cannot be applied the process exits with
an error instead of running unconfined.

Support channels and what to include in a report: see [SUPPORT.md](SUPPORT.md).
Setup checklist: [QUICKSTART.md](QUICKSTART.md) and
[FIRST_10_MINUTES.md](FIRST_10_MINUTES.md). Upgrade/rollback steps:
[UPGRADE.md](UPGRADE.md).
