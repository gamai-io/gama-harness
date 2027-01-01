# Permission profiles enforced everywhere (2.8.0)

`gama_permission_profiles` now applies to every tool execution path, not only to the solo/main loop:

- **Tool gate:** `gama_harness.exec_tool_hooks` combines the declarative profile (`apply_profile_gate`)
  with rule-based permissions and permission modes using strictest-wins (`deny > ask > allow`).
  Denied calls include `profile: {effect, reason}` and an explanatory `PERMISSION_PROFILE (...)` error.
- **Active profile context:** `gama_permission_profiles.set_active_profile()/reset_active_profile()/get_active_profile()/profile_context()`
  bind the effective profile (ContextVar); `gama_permission_modes.current_profile(sid)` uses the active
  profile first, then the profile of the current mode.
- **Subagents:** each child gets `child_profile(parent, kind="subagent")` (no network/write/shell/send/roots
  escalation); the active profile is propagated into the subagent worker thread, batch worker threads and
  background subagent threads, and restored on exit.
- **Plugins:** `_plugin_call` derives a non-escalating `child_profile(parent, kind="plugin")`; plugin network
  is only enabled when both the parent profile allows network and the plugin manifest/env permits it; when
  the parent has explicit `fs_roots`, plugin fs roots are intersected with the parent's roots.
- **FS roots safety:** default `fs_roots` (cwd) are only enforced as a profile path restriction when the
  profile was created with an explicit `fs_roots` override (`fs_roots_enforced`) or
  `GAMA_PROFILE_ENFORCE_FS_ROOTS=1`; the harness filesystem allowlist always applies separately.
- **Mode profiles:** `plan` denies write/shell/send/network, `ask` asks for write/shell/send and denies
  network, `acceptEdits` allows edits and asks for shell/send, `yolo` allows all except explicit deny.
- **Safe default (2026-12-30):** public desktop/external builds default to `acceptEdits`: file
  edits are allowed, while shell, send and network/MCP tools ask for approval. `yolo` is explicit
  opt-in via the Permissions dropdown or `GAMA_PERMISSION_MODE=yolo`. `GAMA_DEFAULT_PERMISSION_MODE`
  overrides only the default (never an explicit `GAMA_PERMISSION_MODE`, per-session mode or deny
  rule). Private owner deployments with `GAMA_PERMISSION_MODE=yolo` in env are unchanged.
- **Workspace-scoped edits (2027-01-01):** `acceptEdits`/`default` edits are scoped to the workspace
  by default (`GAMA_WORKSPACE_SCOPE=edits`): writes inside the process cwd, `GAMA_WORKDIR`,
  `GAMA_PROJECT_DIR`, `GAMA_FS_EXTRA_ROOTS` and explicitly enforced profile `fs_roots` are allowed;
  writes outside those roots become `ask` (`reason: path_outside_workspace`) and fail closed in
  headless/unattended runs without an approver. Symlinks/`..` are resolved with `realpath`;
  `apply_patch`/`multi_file_edit` edit and diff paths are checked (file-write tools; shell
  commands remain governed by permission modes, approvals and OS sandbox controls). Explicit deny rules and
  `fs_roots_enforced` denies still win; `yolo` mode is not scoped (owner deployments can opt into `yolo`). Set
  `GAMA_WORKSPACE_SCOPE=off` (or `0`/`false`/`no`/`legacy`) to restore the legacy 2.18.5 open-FS
  behavior; `GAMA_FS_EXTRA_ROOTS` deliberately widens allowed roots.
- **Unattended runs:** schedules, background subagents/jobs and API/headless calls inherit the same
  mode/profile and cannot answer an approval prompt. Configure explicit allow rules,
  `GAMA_WORKDIR`/`GAMA_PROJECT_DIR`/`GAMA_FS_EXTRA_ROOTS` or `GAMA_WORKSPACE_SCOPE=off` only where
  intended, or opt into `yolo` for an explicitly trusted owner workflow.

### Mode resolution flow (2.18.1+)

`gama_permission_modes.current_mode(sid)` resolves the mode in this order; the first match wins:

1. per-session mode (Permissions dropdown, `POST /permissions/mode`, TUI `/permissions`);
2. `GAMA_PERMISSION_MODE` (explicit; the way to opt into `yolo`);
3. if the build is public/desktop/external (frozen app, `GAMA_PROFILE` empty or `external`, or `GAMA_PUBLIC=1`; not when `GAMA_PRODUCT_STRICT=1`): `GAMA_DEFAULT_PERMISSION_MODE` if set, otherwise `acceptEdits`;
4. otherwise `default`.

`gama_config.Settings.from_env` follows the same order (external default `acceptEdits`). Explicit deny rules in `permissions.json`/`policy.json` are never loosened by any mode, and the profile gate still applies on top (strictest wins).

### Device auth and sandbox requirement (summary)

- `/device/auth` mints a short-lived device token (`GAMA_DEVICE_TOKEN_TTL_S`, default 12 h, clamped 300–86400 s) only for real loopback clients with a valid loopback Host. Private LAN/tailnet auto-auth requires `GAMA_DEVICE_AUTH_ALLOW_PRIVATE=1` on a non-external deployment and is never available in external builds; forwarded headers count only from sockets listed in `GAMA_DEVICE_AUTH_TRUSTED_PROXIES` (default `127.0.0.1,::1`).
- `GAMA_REQUIRE_SANDBOX=1` makes shell execution fail closed — see the section at the end of this document. It is independent of the permission mode: an approved `shell` call is still blocked with `sandbox_required` when no sandbox wrapper is available.

## 2.9.0 hardening

- Expanded canonical tool classification (`multi_file_edit`, `fs_append`, `fs_move`, `run_program`,
  `sandbox_shell`, `git` write actions, `sql_write`, `upload`, explicit network/send lists); path checks
  cover `path/file/target/src/dst/source/dest/repo/paths/files` and resolve symlinks with `realpath`.
- Network tools in non-plan profiles return `ask` (approvable) instead of hard `deny`; `plan` still denies.
- `child_profile` clamps `sandbox_level`/`timeout_s` to the parent and intersects `tool_allow`.
- Profile gate errors are fail-closed (`deny`), and permission-mode exceptions no longer disable the profile gate.
- `batch`/`bg` workers receive a child profile via a scoped token and reset it in `finally`; `bg` duplicate
  `except` (possible `NameError`) fixed; schedule jobs snapshot their profile and apply it in the runner;
  `/job` workers bind their permission profile; `/mcp/call`, `/mcp/batch`, `mcp_call` and `_ext_mcp_call`
  enforce the profile gate.
- Plugins: profile errors fail closed, network/fs manifest permissions are checked against the parent profile
  even without bwrap, and restricted profiles refuse unsandboxed fallback when the sandbox binary is missing.
- LLM condenser: cooldown + circuit breaker (max 2 failures), chunked map-reduce over all old messages
  (including tool_calls/name/tool_call_id), and token/cost/llm_s accounting including failed calls.

## OpenCode 2.7 parity: `gama_api` / `opencode_api` permission (2026-12-30)

`code_mode` scripts get `gama_api(method, path, body=None)` and `api_fetch("opencode://jobs")`
helpers that call the harness internal API through an ephemeral code token (`/code/api`,
loopback-only, TTL 600s, scoped to the code token's session). This works even when shell access
is blocked by tool permissions/sandbox.

- Permission rules live in `policy.json` (`rules` list): `{"tool": "gama_api" | "opencode_api",
  "pattern": "GET /jobs", "decision": "allow" | "deny" | "ask"}`. Patterns match HTTP method +
  endpoint with globs (`POST /mcp/servers/*`, `* /jobs`, `/health`); precedence is deny > ask > allow.
- Default: `plan` mode denies `gama_api` by default; other permission modes allow unless a rule
  denies/asks. An explicit `allow` rule can permit a specific endpoint in plan mode; a `deny` rule
  always wins.
- Endpoints: `GET /health`, `/sessions`, `/session?sid=`, `/jobs` (`/bgjobs`), `/jobs/<id>`,
  `/mcp/servers`, `/mcp/tools`, `/mcp/resources`; `POST /jobs/cancel` (or `/jobs/<id>/cancel`),
  `/mcp/servers/restart|disconnect|enable|disable`.
- Job cancellation and session reads are scoped to the code token's `sid`. Path traversal,
  percent-encoded `..`, fragments, control characters and non-GET/POST methods are rejected.
- Subagents wait for non-persistent background processes/jobs/subagents they started before
  reporting back (`GAMA_SUBAGENT_WAIT_BG_S`, default 300s); mark long-running services with
  `persistent: true` (`test_run`/`subagent_bg`) to skip waiting.
- Compaction checkpoints record active subagents, background jobs and running processes in
  `compact_info.active` and in the summary's hard-facts section.

## Plan approval / ExitPlanMode parity (2026-12-30)

- Plan mode creates a read-only plan artifact (`PLANS_DIR/plan-*.md`) and `/chat` returns
  `plan_id` + `plan_path`; the UI renders a plan card with **Execute plan** and **Keep planning**.
- `POST /plan/<id>/build {sid}` approves the plan and switches the session to `act`; the UI then
  continues the task automatically (`Execute the approved plan now.`). `POST /plan/<id>/reject`
  (alias `/discard`) keeps the session in `plan` mode. `GET /plan/<id>` returns the markdown plan.
- `exit_plan` tool (Claude Code ExitPlanMode parity; exposed in full/API/lean tool sets) finalizes
  the current plan artifact, optionally appends model-proposed plan markdown, and returns
  `needs_approval: true` with `plan_id`/`plan_path`; write tools remain blocked until approval.

## Hook files V2 (OpenCode / Claude Code parity, 2026-12-30)

- Plugin hooks (`~/.gamacode/plugins/*/plugin.json`) remain supported; hooks are also loaded from
  project `<cwd>/.gama/hooks.json` / `<cwd>/.claude/hooks.json`, user `~/.gamacode/hooks.json` /
  `~/.claude/hooks.json`, and optional `GAMA_HOOKS_FILES` (`:`-separated paths).
- Accepted JSON shape: `{"hooks": {"before_tool": [{"matcher": "shell|fs_*", "cmd": ["python3", "hook.py"],
  "timeout_s": 5, "on_failure": "block"}]}}` (top-level event dict also accepted; Claude-style
  `PreToolUse`/`PostToolUse`/`SessionStart`/`Stop`/`AgentStop` names map to internal events;
  `cmd` and `command` are aliases).
- `matcher` is a regex (fallback glob) on the tool name for `before_tool`/`after_tool`/
  `PermissionRequest`/`PostToolUseFailure`; `timeout_s` per hook up to 60s (plugin default 2s,
  `before_tool` remains fail-closed on error/timeout unless explicit `on_failure`).
- Prompt/agent hook types are skipped for safety (command hooks only); hook env stays scrubbed of
  GAMA secrets and processes never use `shell=True`.
- **Claude/Codex hook schema compatibility (2027-01-01, batch 161):** custom hooks loaded from
  Claude/Codex JSON files receive a hybrid payload — legacy gama keys (`event`, `tool`, `args`, `sid`)
  plus Claude Code fields (`hook_event_name`, mapped `tool_name`, `tool_input` dict, `session_id`,
  `cwd`). Matchers match both gama tool names and mapped Claude names (e.g. `Bash` matches
  `shell`/`run`). `plugin.json` hooks keep the exact legacy payload. This prevents third-party
  Claude hooks (e.g. opencode-console) from failing schema validation and blocking every tool call.

## Permissions UI + always-allow (2026-12-30)

- `GET /permissions?sid=` returns current permission mode, available modes, session/project allow
  patterns, permissions file, and (for admin/loopback) policy rules.
- Settings → **Permissions** tab edits mode (`POST /permissions/mode`), adds/removes allow patterns
  (`POST /permissions/add`, `POST /permissions/remove` with `scope=session|project`), and lists
  policy rules read-only.
- Permission/hook/policy ask results include a safe `permission_pattern` (e.g. `shell:git status`,
  `fs_write:/path`; catastrophic commands are excluded); UI approval cards show **Allow for session**
  and **Always allow** buttons that persist the pattern and approve the current request.

## Fail-closed sandbox for shell (`GAMA_REQUIRE_SANDBOX`, 2026-12-30)

- Set `GAMA_REQUIRE_SANDBOX=1` (truthy: `1/true/on/yes`) to forbid unsandboxed execution on the
  plain `shell` / `run` / `local_shell` path. When no OS sandbox wrapper is available
  (`_sandbox_cmd_list` returns `None`, e.g. `bwrap` missing) or the sandbox is disabled/bypassed
  (`GAMA_SANDBOX_EXEC=0|off|false|no|never`, `GAMA_SANDBOX_BYPASS=1`, `GAMA_SANDBOX_EXEC=auto`
  owner path, or superadmin/no-limit path), the call returns a blocked error dict:
  `{"ok": false, "blocked": "sandbox_required", ...}` without spawning a process. The fast
  read-only shell cache is bypassed while the flag is set so every allowed command actually runs
  through the sandbox wrapper.
- Explicit `sandbox_shell` remains fail-closed: if neither `bwrap` nor `srt` is available it
  returns `{"ok": false, "blocked": "sandbox_required", ...}` and never runs the command
  unsandboxed.
- Default behavior is unchanged when `GAMA_REQUIRE_SANDBOX` is unset or `0`.
- **All-caller strict mode (2027-01-01, batch 161):** set `GAMA_SANDBOX_EXEC=strict` (alias `all`)
  to sandbox **every** shell/run caller, including owner, no-limit and superadmin paths; strict
  ignores `GAMA_SANDBOX_BYPASS`, still honors off modes (`0|off|false|no|never`), and fails closed
  (`blocked: sandbox_required`) if no `bwrap` wrapper is available. Default `auto` still leaves
  owner/no-limit/superadmin unsandboxed, so deployed owner/8433/8443 `yolo` behavior is unchanged;
  use `strict` or `GAMA_REQUIRE_SANDBOX=1` on exposed/shared hosts.
- **Sandbox status (2027-01-01):** authenticated `/health` (and `?full=1`) includes
  `sandbox: {engine, available, required, exec_mode, bypassed, scope, status, warning}` where
  `required` is true for `GAMA_REQUIRE_SANDBOX=1` or `exec_mode=strict|all`, and `status` is
  `active` (engine available), `bypassed` (`GAMA_SANDBOX_BYPASS=1` outside strict or
  `GAMA_SANDBOX_EXEC` off), or `unavailable` (no usable engine; strict/all requires `bwrap`).
  `warning` is populated when unavailable; `scope` is `non-owner` for default `exec_mode=auto`
  (owner/auto/superadmin/no-limit callers may still be unsandboxed) and `all` otherwise.
  Unauthenticated `/health` stays minimal. CI installs `bubblewrap` and runs the real `bwrap`
  smoke test (`test_batch160_sandbox_status.py` skips locally when bwrap is absent).
