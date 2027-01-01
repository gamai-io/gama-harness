# Upgrade and rollback

1. Back up your environment file (`/etc/gama-harness.env` or `config.env`),
   `providers.json`, `harness.json`, `.env`, and runtime data/state directories
   (sessions, `_conversation_archive.jsonl`, `plans/`, `uploads/`, `out/`).
   For Docker, back up the named volume (see [packaging/README_DOCKER.md](../packaging/README_DOCKER.md)).
2. Upgrade by install type:
   - Desktop: in-app **Update** (verifies SHA256 and restarts) or install the
     new build; `config.env`, `providers.json`, API keys and sessions are preserved.
   - PyPI: `pip install -U gama-harness`
   - Source: `git pull && pip install -e .`
   - systemd: re-run `sudo bash packaging/install.sh --port <port>` (preserve your
     existing install mode: add `--rootless` only if the service was installed rootless)
   - Docker: `docker compose -f packaging/docker-compose.yml up -d --build`
3. Restart the service/container if it did not restart automatically.
4. Verify with `curl http://127.0.0.1:7125/health`,
   `gama-harness doctor --env <env file>`, and a test `/ui` session.
5. Rollback: restore the previous code/image/tag and the backup from step 1,
   restart, and verify `/health` and doctor again.
6. Problems? See [TROUBLESHOOTING.md](TROUBLESHOOTING.md) for migration notes
   (Docker volume layout, systemd port/env, data directory) and diagnostics.
