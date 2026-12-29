# Docker

## Build

```bash
docker build -f packaging/Dockerfile -t gama-harness:latest .
```

The build uses `python:3.12-slim` and requires network access for optional Python packages (`requests`, `pymssql`). Secrets are excluded by `.dockerignore` and the build fails if secret files are detected.

## Run

```bash
docker run -d --rm -p 7198:7125 --env-file .env gama-harness:latest
```

Runtime environment variables are documented in `.env.example` and `packaging/gama-harness.env.example`. Never bake API keys or tokens into the image. Put the container behind a TLS reverse proxy or private-net Serve for remote access.

## Persistence (Docker Compose)

Both compose files mount a named volume at `/data` and set `GAMA_DATA_DIR=/data` (plus `GAMA_STATE_DIR=/data/state` for UI tabs/queues/push state). In the container, `WORKDIR` is `/opt/gama-harness`; with `GAMA_DATA_DIR` set, persistent runtime state lives under `/data` instead of the container layer:

- sessions/history: `_sessions.json`, `_sessions_meta.json`, `_session_owners.json`, `_conversation_archive.jsonl`
- plans/approvals/schedules: `plans/`, `_plan_modes.json`, `_approvals.json`, `_schedule.json`, `_todos.json`, `_asks.json`, `_board.json`, `_vault.json`
- artifacts/uploads: `out/`, `uploads/`, `_changes/`, `_journal/`, `checkpoints/`, `_checkpoints/`, `_rewind/`, `_compact_archive/`, `_context/`, `_events/`
- usage/cost ledger: `_token_ledger.db`, `out/usage.jsonl`, `out/audit.jsonl`, `out/cost.jsonl`

`GAMA_DATA_DIR` is unset by default, so local desktop/Solo installs keep using the install directory exactly as before; permission defaults are unchanged. Code (`VERSION`, `gama_*.py`), `providers.json` and `harness.json` stay in `/opt/gama-harness` (`/src`) and are not stored in the data volume.

### Backup and restore

```bash
# backup the data volume (including sessions/uploads/out)
docker run --rm -v gamacode-data:/data -v "$PWD":/backup python:3.12-slim \
  tar czf /backup/gamacode-data-$(date +%F).tgz -C /data .

# restore into a fresh volume
docker run --rm -v gamacode-data:/data -v "$PWD":/backup python:3.12-slim \
  tar xzf /backup/gamacode-data-YYYY-MM-DD.tgz -C /data
```

- `docker compose restart` keeps state; `docker compose down` keeps named volumes; **`docker compose down -v` deletes state** (`gamacode-data` / `gamacode-bridge-data`).
- If you use a host bind mount instead of the named volume (e.g. `./state:/data`), make it writable by uid `10001` (`sudo chown -R 10001:0 ./state`); the entrypoint warns if `GAMA_DATA_DIR` is not writable.
- **Old compose volume migration:** older compose files mounted the volume at `/opt/gama-harness/.gamacode/out`, so any files from that volume sit at its root (e.g. `usage.jsonl`, `audit.jsonl`, `trace.jsonl`). Move them into `/data/out/` (`docker run --rm -v gamacode-data:/data ... sh -c 'mkdir -p /data/out; mv /data/usage.jsonl /data/audit.jsonl /data/trace.jsonl /data/out/ 2>/dev/null || true'`).
- The old bridge bind mount `../out:/opt/gama-harness/.gamacode/out` was also wrong; use the named volume above, or bind a host directory to `/data/out` (with uid `10001`) if you want host-side access to generated artifacts.
- Upgrade migration for old containers that stored sessions in the container layer: `docker cp gamacode-harness:/opt/gama-harness/_sessions.json ./state/` (and `_sessions_meta.json`, `_session_owners.json`, `_conversation_archive.jsonl`, `plans/`, `uploads/`) before recreating the container with the `/data` volume, or use `docker cp` from the old container directly into the volume.
