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
