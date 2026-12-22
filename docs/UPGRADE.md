# Upgrade and rollback

1. Back up your environment file, `providers.json`, `.env`, and runtime data/state directories.
2. Pull the new release or image.
3. Run the installer/upgrade or restart the service/container.
4. Verify with `curl http://127.0.0.1:7125/health` and a test `/ui` session.
5. If needed, restore the previous image/code and backup, then restart and verify `/health`.
