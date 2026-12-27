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
