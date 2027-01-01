# Threat model and trust boundaries

_Last reviewed: 2027-01-01 (GAMACODE 2.18.5, public build). This document describes the intended
security model; it is not a certification or a guarantee for hostile multi-tenant hosting._

## Scope and single-tenant assumption

GAMACODE is a **single-tenant**, self-hosted local agent. The operator trusts the local OS account
and the model provider they configure; untrusted input is mainly repository content, web pages,
emails, tool results, plugin/agent/skill files, and model-generated tool arguments. The server is
not designed as hostile multi-tenant isolation: one harness process serves one owner/operator.

## Assets and trust boundaries

- **Owner/API tokens and provider keys:** secrets stay on the local machine; `GAMA_OWNER_TOKEN`,
  `HARNESS_LLM_KEY`, provider keys and session tokens must never be logged or shipped. Secret and
  credential directories/files are denied in filesystem and shell paths (`fs_ok`/secret deny lists)
  and responses are redacted.
- **Filesystem:** local shell and file tools are a trust boundary. Public defaults use permission
  mode `acceptEdits` (workspace-scoped edits allowed, outside-workspace writes ask, shell/send/network
  ask); unattended runs fail closed on approval-required writes. `yolo` is an explicit opt-in for
  owner workflows and removes normal asks; `GAMA_WORKSPACE_SCOPE=off` restores legacy wide-FS
  behavior. Symlinks/`..` are resolved with `realpath`, and explicit deny rules
  (`permissions.json`/`policy.json`) are never loosened by a mode. Workspace scope covers the
  file-write/edit tool surface; shell commands (which can write via redirects) remain governed by
  shell permission/sandbox controls. Do not set
  `GAMA_FS_EXTRA_ROOTS` unless needed — it adds/widens allowed roots; use tenant FS settings
  (`GAMA_FS_TENANT_ONLY=1`) or explicit permissions to narrow access.
- **Shell/OS sandbox:** on Linux, shell execution can use a `bwrap` (bubblewrap) wrapper or `srt`
  where installed; `GAMA_REQUIRE_SANDBOX=1` makes unsandboxed shell/run fail closed. On **Windows**
  and **macOS** there is no built-in OS sandbox: local shell runs with environment scrubbing and
  permission/approval checks, and `GAMA_REQUIRE_SANDBOX=1` blocks shell entirely when no wrapper is
  available. Explicit `sandbox_shell` fails closed when neither `bwrap` nor `srt` exists.
  `GAMA_SANDBOX_EXEC=strict` (alias `all`) is the fail-closed all-caller mode: it ignores the
  owner/no-limit/superadmin unsandboxed shortcuts and `GAMA_SANDBOX_BYPASS`, and blocks shell if
  `bwrap` is unavailable. Default `auto` preserves the owner/operator unsandboxed path.
- **Sandbox visibility:** authenticated `/health` reports
  `sandbox: {engine, available, required, exec_mode, bypassed, scope, status, warning}` so operators can
  see whether `bwrap`/`srt` is active, bypassed, or unavailable; unauthenticated `/health` stays
  minimal. This is visibility/diagnostic status, not a claim that every shell path is isolated
  (owner/auto/superadmin bypasses remain documented above).
- **Approvals and headless/background runs:** when an action needs approval, interactive sessions
  can request operator approval (`POST /approve`); unattended/headless/background/scheduled runs
  without an approver must fail closed (`needs_confirm`/denied), never silently auto-approve. Owner
  credentials have elevated privileges by design; protect the owner token accordingly.
- **Plugins, hooks, MCP, skills/agents:** these are local extension surfaces loaded from operator
  paths; hooks and plugins can influence tool calls. Only install trusted extensions, keep project
  configs opt-in, and use the plugin signature/sandbox controls where available. Custom
  Claude/Codex hook JSON files receive both legacy gama keys and Claude Code schema fields
  (`hook_event_name`, mapped `tool_name`, `tool_input`, `session_id`, `cwd`) so external hooks
  validate correctly; plugin hooks keep the legacy payload. A user-level hook with
  `onFailure: block` can still deny tools by design — audit `~/.claude/settings.json` and
  `~/.codex/hooks.json` before deployment.
- **UI/HTTP:** the server binds localhost by default; external profile requires auth and blocks
  unauthenticated access. Do not expose the port to untrusted networks without a reverse proxy,
  TLS and token/RBAC controls.

## Out of scope / known limitations

- No hostile multi-tenant isolation, no interactive enterprise SSO login/IdP discovery, no managed
  endpoint policy, no signed/notarized macOS build yet (see `docs/PRODUCT_ASSESSMENT_2027-01-01.md`).
- No kernel/container-grade isolation on Windows/macOS; the OS account and explicit sandbox policy
  remain the boundary.
- Prompt injection via untrusted content is mitigated by permission/hook/evidence gates, not solved
  completely; treat tool output as untrusted data.

## Reporting and operational guidance

Report security issues privately as described in `SECURITY.md`; do not open a public issue with
secrets or exploit details. Operators should keep `GAMA_OWNER_TOKEN` private, avoid `yolo` for
untrusted repositories, prefer `GAMA_REQUIRE_SANDBOX=1` where a wrapper is available, and audit
`permissions.json`, hooks, plugins and MCP servers before enabling them.
