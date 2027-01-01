# Support

Community support is best-effort via GitHub Issues/Discussions. No SLA is included with the open-source distribution. For commercial support, contact info@gamai.io.

## Before opening an issue

1. Read [TROUBLESHOOTING.md](TROUBLESHOOTING.md) — it covers 401 auth, port
   binding, `LLM provider is not configured`, doctor `FAIL`/`WARN` rows,
   rootless permissions, wrapper vs pip CLI, sandbox and OS quirks, plus
   backup/rollback and migration notes.
2. Run diagnostics and attach the output with secrets removed:
   - `gama-harness version`
   - `gama-harness doctor --env <env file> --json` (never prints secret values)
   - `gama-harness show --env <env file>` (safe Settings JSON)
   - relevant log lines (`journalctl -u gama-harness` or `docker logs gamacode-harness`)
3. Include your install method (desktop / PyPI / source / systemd / Docker),
   OS/version, the exact error text and steps to reproduce.
4. Security issues: report privately as described in
   [SECURITY.md](https://github.com/gamai-io/gama-harness/blob/main/SECURITY.md)
   instead of a public issue.

Useful docs: [FIRST_10_MINUTES.md](FIRST_10_MINUTES.md),
[QUICKSTART.md](QUICKSTART.md), [UPGRADE.md](UPGRADE.md), [CLI.md](CLI.md),
[ECOSYSTEM.md](ECOSYSTEM.md).
