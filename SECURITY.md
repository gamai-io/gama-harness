# Security Policy

Last reviewed: 2026-12-30.

## Reporting a vulnerability

Please report security issues privately to **info@gamai.io** instead of opening a public issue. Include reproduction steps, affected version, and impact. We aim to acknowledge reports within 3 business days.

## Supported versions

Security fixes target the latest published release (`2.18.x`).

## Security model

GAMA Harness is a **single-tenant** self-hosted service intended for a trusted owner/operator. It is not a hardened multi-tenant sandbox by default.

- Keep `GAMA_PROFILE=external` for exposed deployments: loopback binding, mandatory token, tenant filesystem roots, default-deny tool/egress behavior.
- Always set a strong `GAMA_HARNESS_TOKEN`; enable `GAMA_REQUIRE_TOKEN_LOOPBACK=1`.
- Keep secrets in environment variables or a mode-600 `providers.json`; never commit them. Do not paste keys into prompts/logs.
- Use HTTPS when exposing the service (reverse proxy or private-net Serve) and restrict network access.
- Public/desktop default permission mode is `acceptEdits`: file edits inside the workspace are
  allowed, edits outside workspace roots require approval (`ask`, fail-closed unattended), and
  shell/send/network ask. Set `GAMA_WORKSPACE_SCOPE=off` only for legacy wide-FS behavior.
  `yolo` is explicit opt-in via the Permissions dropdown or `GAMA_PERMISSION_MODE=yolo`. To change
  only the default, set `GAMA_DEFAULT_PERMISSION_MODE` (explicit `GAMA_PERMISSION_MODE` and
  per-session modes still take precedence). Headless/scheduled/background runs inherit the same
  default, so unattended jobs need an explicit mode or allow rules.
- Review approvals/policy and MCP server permissions before enabling untrusted tools. Use the
  `sandbox_shell` tool or Docker `sandbox` for OS/container isolation where available; plain
  `shell` on Windows/macOS still runs as the local user unless you add your own isolation.
- Run the service as a dedicated non-root user where possible.
- Device auto-auth (`/device/auth`) is loopback-only by default and issues short-lived (12 h) tokens
  (`GAMA_DEVICE_TOKEN_TTL_S`, clamped 300–86400 s). Private LAN/tailnet auto-auth is disabled unless
  an owner explicitly sets `GAMA_DEVICE_AUTH_ALLOW_PRIVATE=1` on a non-external deployment; external
  builds never allow it. Forwarded headers are honored only from trusted proxy sockets
  (`GAMA_DEVICE_AUTH_TRUSTED_PROXIES`, default `127.0.0.1,::1`), never from an arbitrary remote client.
- Pass UI tokens via URL fragment (`/ui#token=...`), never query strings; responses send
  `Referrer-Policy: no-referrer`.
- For fail-closed shell isolation set `GAMA_REQUIRE_SANDBOX=1` (requires `bwrap`/`srt` support);
  plain shell then refuses to run unsandboxed instead of falling back silently.

## Known limitations

- Core multi-user isolation is best-effort; do not use a shared instance for mutually untrusted users.
- Third-party CLIs/MCP servers and model providers are external dependencies with their own security and terms.
- See `SECURITY` checks in your deployment and keep dependencies updated.
