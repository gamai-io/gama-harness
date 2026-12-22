# Installation

## Linux (systemd)

```bash
sudo bash packaging/install.sh --rootless --port 7125
sudo systemctl status gama-harness
```

The installer copies the release tree to `/opt/gama-harness`, creates `/etc/gama-harness.env` (mode 600) with a generated token, installs the CLI, and registers the service. Inspect `packaging/install.sh --dry-run` first.

## Docker

```bash
docker compose -f packaging/docker-compose.yml up -d --build
```

Provide secrets at runtime via `--env-file` or compose environment; do not bake keys into the image. The container listens on `7125`; expose it only behind a reverse proxy with TLS.

## Windows / macOS

Use `packaging/windows/install_windows.ps1` or `packaging/macos/install_macos.sh`, or run `python gama_harness.py` directly after setting environment variables.

## Reverse proxy / TLS

Put the service behind Caddy, Nginx, or Tailscale Serve. Keep the app bound to loopback unless a container/reverse proxy requires otherwise, and always require a token (`GAMA_REQUIRE_TOKEN_LOOPBACK=1`).

## Configuration

Environment variables are documented in `.env.example` and `packaging/gama-harness.env.example`. Provider keys are BYOK: environment variables or a mode-600 `providers.json`.
