# Security Policy

Last reviewed: 2026-12-27.

## Reporting a vulnerability

Please report security issues privately to **info@gamai.io** instead of opening a public issue. Include reproduction steps, affected version, and impact. We aim to acknowledge reports within 3 business days.

## Supported versions

Security fixes target the latest published release (`1.95.x`).

## Security model

GAMA Harness is a **single-tenant** self-hosted service intended for a trusted owner/operator. It is not a hardened multi-tenant sandbox by default.

- Keep `GAMA_PROFILE=external` for exposed deployments: loopback binding, mandatory token, tenant filesystem roots, default-deny tool/egress behavior.
- Always set a strong `GAMA_HARNESS_TOKEN`; enable `GAMA_REQUIRE_TOKEN_LOOPBACK=1`.
- Keep secrets in environment variables or a mode-600 `providers.json`; never commit them. Do not paste keys into prompts/logs.
- Use HTTPS when exposing the service (reverse proxy or private-net Serve) and restrict network access.
- Review approvals/policy and MCP server permissions before enabling untrusted tools.
- Run the service as a dedicated non-root user where possible.

## Known limitations

- Core multi-user isolation is best-effort; do not use a shared instance for mutually untrusted users.
- Third-party CLIs/MCP servers and model providers are external dependencies with their own security and terms.
- See `SECURITY` checks in your deployment and keep dependencies updated.
