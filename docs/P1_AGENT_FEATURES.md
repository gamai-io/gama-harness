# GAMACODE P1 agent features (2.6.0)

## Hash-anchored edit guard (`gama_edit_anchor.py`)

- `hash_line(line)` → 16-hex sha256 (strips only CR/LF; leading whitespace significant).
- `line_anchors(text)` → `[{line, hash}]`; `verify_anchor(text, line, hash)`; `resolve_lines(text, anchors, context=0)` (fail-closed on ambiguous duplicate hashes unless `context` narrows to one).
- `apply_anchored_patch(text, ops, dry_run=False)` where `ops` = `{line, hash, replace_with}` or `{start, end, start_hash, end_hash, replacement}`; returns `{ok, text, applied, removed, err, code}` (`hash_mismatch` / `ambiguous` / `invalid` / `ok`).
- `write_anchored(path, ops, dry_run=False)` atomic temp+replace, preserves file mode.
- Harness `fs_edit` accepts `line` + `line_hash`/`old_hash` + `new` (or `anchors` list) and returns `gate: EDIT_ANCHOR` on mismatch; normal `old`/`new` editing is unchanged.

## Multi-strategy condenser (opt-in, `gama_condenser.py`)

- Default loop compaction remains deterministic (`gama_agent.context.compact_messages`).
- Enable via `GAMA_CONDENSER=1`, choose `GAMA_CONDENSER_STRATEGY=observation_masking|recent_n|llm_summary`.
- Protects all system messages, first user message and last `keep_recent` messages verbatim; keeps tool_call/tool_result pairs together; `llm_summary` uses an injected callable only (no network) and falls back to `observation_masking` if unavailable.

## Exact-prefix cache discipline (`gama_prompt_prefix.py`)

- `PrefixGuard.observe(messages, tools)` fingerprints the leading contiguous system prefix + tool names.
- Agent loop emits `cache_prefix_changed` and resets `CacheHealthTracker` if a mid-session mutation changes that prefix; appending user/assistant/tool messages does not change it.

## Session tree + transcript import (`gama_session_tree.py`)

- `parse_transcript(raw, fmt="auto", filename="")` auto-detects Codex session JSONL, Claude Code JSONL and generic `{role, content}` JSON/JSONL; secrets redacted (`sk-`, `ghp_`, `github_pat_`, `AKIA`, `xoxb-`, token/password/api_key assignments).
- `build_tree(records)` builds cycle-safe session branch/fork tree (`{ok, count, roots, nodes, edges}`).
- Harness `POST /session/import` accepts `transcript`/`source_text` + `format`/`filename` in place of `messages`; `GET /session/tree` returns the fork tree (fork metadata `parent_sid`/`fork_at` stored on `/session/fork`; export includes parent metadata).

## Declarative permission/sandbox profiles (`gama_permission_profiles.py`)

- Profiles: `plan` (read-only), `ask`, `acceptEdits`, `yolo`, `default` with `fs_roots`, `network`, `write`/`shell`/`send` (`bool|"ask"`), `timeout_s`, `tool_allow`/`tool_deny`, `sandbox_level`.
- `check_tool(profile, tool, args)` enforces network/shell/write/send and fs path roots; `child_profile(parent, kind="subagent"|"plugin", overrides)` cannot escalate parent permissions; `to_env(profile)` exports mode/sandbox env vars.
- `gama_permission_modes.resolve_profile()` / `resolve_child_profile()` expose the profiles on top of live permission modes.

## Custom subagent definitions (`agents/*.md`, 2026-12-30)

- Claude Code / OpenCode style custom agents are loaded from project `<cwd>/.gama/agents/`,
  `<cwd>/.claude/agents/`, user `~/.gamacode/agents/`, `~/.claude/agents/`, and optional
  `GAMA_AGENTS_DIRS` (`:`-separated dirs); subdirectories namespace names with `:`.
- Markdown frontmatter: `name`, `description` (aliases `use`, `when-to-use`), `tools` /
  `allowed-tools` (comma/space list or JSON list; default `*`), `model` (optional), body is the
  agent profile prompt (max 8 KB). Files capped at 64 KB / 100 agents; symlink escapes and invalid
  names are skipped; project overrides user/env by name.
- `agent_types` returns built-ins plus custom agents (`custom: true`, `use`, `tools`, `model`,
  `prompt`, `source`); `subagent`/`subagent_batch`/`subagent_bg` accept the custom `agent`/`kind`
  name and apply its tools restriction, model default and profile prompt. Module:
  `gama_agent_defs.py` (`agent_dirs`, `parse_agent_md`, `load_agents`, `lookup`, `as_agent_types`).
