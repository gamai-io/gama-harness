# Ecosystem starter guide

GAMACODE is extensible without patching the core: skills, custom agents, Markdown slash
commands, plugins (tools + hooks), and MCP servers all load from documented directories.
This guide is the practical cookbook; every example is shipped in the repository and is
validated by the test-suite using the same parsers the runtime uses.

All starter material lives outside the repository runtime state and never requires network
access, secrets, or user-directory mutations to try.

## Discovery roots

| Extension | Roots (highest precedence first) | Loader |
|---|---|---|
| Skills | `<cwd>/.gama/skills/`, `<cwd>/.claude/skills/`, `~/.gamacode/skills/`, `~/.claude/skills/`, `GAMA_SKILLS_DIRS` (path-separated) | `gama_skills_admin` (`skill_dirs`, `list_skills`) |
| Custom agents | `<cwd>/.gama/agents/`, `<cwd>/.claude/agents/`, `~/.gamacode/agents/`, `GAMA_AGENTS_DIRS` | `gama_agent_defs` (`parse_agent_md`, `as_agent_types`) |
| Slash commands | `<cwd>/.gama/commands/`, `<cwd>/.claude/commands/`, `~/.gamacode/commands/`, `~/.claude/commands/`, install `commands/` | `gama_core.text.slash_files` (`_slash_files`, `_slash_parse_md`) |
| Plugins | `~/.gamacode/plugins/<name>/plugin.json` (override `GAMA_PLUGINS_ROOT` / `--root`) | `gama_plugin_sdk.check_plugin`, `gama-hooks` via `gama_hooks.load_hooks` |
| Project hooks | `<cwd>/.gama/hooks.json`, `<cwd>/.claude/hooks.json`, user `~/.gamacode/hooks.json` | `gama_hooks.load_hooks` (`GAMA_HOOKS_FILES` adds extra files) |
| MCP registry | `~/.gamacode/mcp_servers.json` (override `GAMA_MCP_SERVERS_PATH`) | `gama_mcp_native` |
| MCP scopes | project `.mcp.json` (pending approval), user `~/.config/gama/mcp.user.json`, local scope | `gama_mcp_scopes` |

In this table "precedence" means the first directory that defines a name wins for commands;
skills and agents are merged by name with earlier roots shadowing later ones.

## Skills

A skill is a folder containing `SKILL.md` with simple YAML frontmatter:

```markdown
---
name: repo-orient
description: Orient quickly in an unfamiliar repository before making changes.
allowed-tools: fs_read, fs_grep, fs_glob
---

# Repo orient
1. Read README and CONTRIBUTING.
2. Find build and test commands in the project manifest.
```

- `name` must match `^[A-Za-z0-9_][A-Za-z0-9_.:-]{0,63}$` and should match the folder name.
- `description` is required and shown in skill lists.
- `allowed-tools` / `tools` is optional; never use `*` in shared examples.
- Body is the instruction prompt, at least a few lines of actionable steps.

Copy-paste starter: [examples/skills/repo-orient/SKILL.md](../examples/skills/repo-orient/SKILL.md).

Try it without touching your home directory:

```bash
GAMA_SKILLS_DIRS="$PWD/examples/skills" python3 -c \
  "import gama_skills_admin as s; print([x['name'] for x in s.list_skills(cwd='.')])"
```

Or copy the folder to `.gama/skills/repo-orient/` inside your project.

## Custom agents

Agent definitions are Markdown files with frontmatter and a prompt body:

```markdown
---
name: small-diff-reviewer
description: Reviews a small diff read-only for correctness and regressions.
tools: fs_read, fs_grep, fs_glob
---

You are a careful, read-only code reviewer for small diffs.
```

- `name` must be unique and must not collide with built-ins (`explore`, `plan`, `general`, `verify`).
- Keep `tools` explicit and read-only for review agents (no `*`, no write/edit/shell tools).
- The body becomes the agent prompt; the description is shown in `/agents`.

Copy-paste starter: [examples/agents/small-diff-reviewer.md](../examples/agents/small-diff-reviewer.md).

```bash
GAMA_AGENTS_DIRS="$PWD/examples/agents" python3 -c \
  "import gama_agent_defs as a; print([t['type'] for t in a.as_agent_types(cwd='.')])"
```

Or copy it to `.gama/agents/small-diff-reviewer.md`.

## Slash commands

Custom Markdown commands live in the `commands/` roots above (project directories take
precedence over the install directory):

```markdown
---
description: Explain a file, symbol or error in plain language
argument-hint: <file, symbol or question>
allowed-tools: fs_read, fs_grep, fs_glob
---
Explain the following target in plain language: {{args}}
```

- Supported frontmatter keys: `description`, `argument-hint`, `model`, `allowed-tools`.
- Placeholders: `$1`..`$9`, `$ARGUMENTS`, and `{{args}}`.
- Never use `*` in `allowed-tools` for shared examples; list concrete tools.
- Names are derived from the path: `commands/team/review.md` becomes `/team:review`.

Starters in this repository:
- [commands/explain.md](../commands/explain.md) -> `/explain`
- [commands/write-tests.md](../commands/write-tests.md) -> `/write-tests`

```bash
python3 -c "import gama_harness as H; print(sorted(H._slash_files()))"
```

## Plugins

A plugin is a folder named after the plugin id containing `plugin.json`:

```json
{
  "name": "hello-plugin",
  "version": "0.1.0",
  "apiVersion": "1",
  "description": "Minimal example plugin with an echo tool and a hook.",
  "tools": [
    {
      "name": "echo",
      "description": "Return the provided message together with a greeting.",
      "parameters": {
        "type": "object",
        "properties": {"message": {"type": "string"}},
        "required": ["message"]
      },
      "command": ["python3", "run.py"],
      "side_effect": "none",
      "timeout_s": 10
    }
  ],
  "hooks": [
    {
      "event": "session_start",
      "cmd": "python3 hooks/log_event.py",
      "on_failure": "ignore",
      "timeout_s": 5
    }
  ],
  "permissions": {"net": false, "fs_roots": []}
}
```

Manifest field reference:

| Field | Required | Notes |
|---|---|---|
| `name` | yes | Must match the folder name; `^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$` |
| `version` | yes | Semantic-like string, e.g. `0.1.0` |
| `apiVersion` | yes | String `"1"` |
| `description` | yes | Non-empty, shown in plugin lists |
| `tools[]` | yes (canonical) | Each has `name`, `description`, `parameters` (JSON Schema `type: object`), `command` (argv list with relative paths resolved inside the plugin folder), `side_effect` (`none`, `read`, `write`, `send`, `destructive`), `timeout_s` in `(0, 3600]` |
| `hooks[]` | optional | `event` from `gama_hooks.EVENTS`, relative `cmd` or argv list, optional `matcher`, `timeout_s`, `on_failure` (`block`, `warn`, `ignore`) |
| `permissions` | optional | `net` boolean, `fs_roots` list of absolute paths |
| `hotReload` | optional | Boolean |

Workflow:

```bash
gama-plugin scaffold my-plugin --root /tmp/gama-plugins
gama-plugin validate --strict --root /tmp/gama-plugins --json
gama-plugin check --strict examples/plugins/hello-plugin
gama-plugin install examples/plugins/hello-plugin --root ~/.gamacode/plugins
```

The starter plugin is [examples/plugins/hello-plugin/plugin.json](../examples/plugins/hello-plugin/plugin.json)
with [run.py](../examples/plugins/hello-plugin/run.py) and
[hooks/log_event.py](../examples/plugins/hello-plugin/hooks/log_event.py). The tool reads
JSON arguments from stdin and prints a JSON result; the session_start hook only appends a
local log line and always exits 0.

`gama-plugin` never executes plugin code. `validate --strict` treats warnings (for example a
legacy hook-only manifest without `tools`) as errors.

## Project hooks (`hooks.json`)

Besides plugin manifests, you can declare hooks in JSON files:

```json
{
  "hooks": {
    "session_start": [
      {"cmd": "python3 scripts/log_session.py", "timeout_s": 5, "on_failure": "ignore"}
    ],
    "before_tool": [
      {"matcher": "shell|fs_edit", "cmd": "python3 scripts/pre_tool.py", "on_failure": "block"}
    ]
  }
}
```

Locations: project `.gama/hooks.json` and `.claude/hooks.json`, user `~/.gamacode/hooks.json`
and `~/.claude/hooks.json`, plus any file listed in `GAMA_HOOKS_FILES`
(`os.pathsep`-separated). Claude-style event aliases (`PreToolUse`, `PostToolUse`, `Stop`,
`SessionStart`, ...) are mapped to GAMA events automatically.

Project opt-in: Claude/Codex config files (`.claude/settings.json`,
`.claude/settings.local.json`, `.codex/hooks.json`) are only read when
`GAMA_HOOKS_PROJECT_CONFIGS=1` is set; review them before enabling. `before_tool` and
`PermissionRequest` hooks are fail-closed by default.

## MCP three-surface cookbook

GAMACODE reads MCP servers from three complementary surfaces:

### 1. Native registry (`~/.gamacode/mcp_servers.json`)

Uses a top-level `servers` object. Local entries allow only allowlisted executables
(`python3`, `node`, `npx`, `uvx`), reject shell operators and inline eval, and reject
runtime-hijack environment keys (`PATH`, `PYTHONPATH`, `LD_PRELOAD`, ...). Remote entries
require `GAMA_MCP_REMOTE=1`, a public https URL (plain http only for loopback with
`GAMA_MCP_ALLOW_LOOPBACK=1`), and header values stored as references.

```json
{
  "servers": {
    "demo-local": {
      "type": "local",
      "command": ["python3", "/absolute/path/to/server.py"],
      "environment": {"DEMO_MODE": "1"},
      "enabled": true
    },
    "demo-remote": {
      "type": "remote",
      "transport": "streamable-http",
      "url": "https://example.invalid/mcp",
      "headers": {"Authorization": "env:MCP_TOKEN"},
      "enabled": true
    }
  }
}
```

Starters: [examples/mcp/mcp_servers.local.json](../examples/mcp/mcp_servers.local.json)
and [examples/mcp/mcp_servers.remote.json](../examples/mcp/mcp_servers.remote.json).
`example.invalid` is a placeholder host; replace it with your real endpoint. Header values
must be references such as `env:MCP_TOKEN` (variables must start with `MCP_` or `GAMA_`,
or be listed in `GAMA_MCP_ENV_ALLOW`) or `vault:<secrets_dir>/<file>`. OAuth blocks may use
`token_ref: env:MCP_OAUTH_TOKEN` and `scopes` — never inline secrets.

For local development, `GAMA_EXTRA_MCP` accepts an inline JSON registry; setting it also
enables extra external MCP schemas. `GAMA_MCP_ECOSYSTEM=1` opts into ecosystem-compatible
discovery behavior.

### 2. Scopes (`.mcp.json`, user and local)

Project-scoped `.mcp.json` follows the Claude/Codex `mcpServers` shape:

```json
{
  "mcpServers": {
    "demo-local": {
      "command": "python3",
      "args": ["server.py"],
      "env": {"DEMO_MODE": "1"},
      "enabled": true
    }
  }
}
```

Starter: [examples/mcp/project.mcp.json](../examples/mcp/project.mcp.json). Project entries
stay in `pending` state until you approve them; if an approved entry changes it returns to
pending. User scope lives at `~/.config/gama/mcp.user.json` (`GAMA_MCP_USER_PATH`). Scope
precedence is local > user > project. Validator warnings (for example absolute path args or
secret-like env values) should be resolved before approving.

### 3. Environment overrides

- `GAMA_EXTRA_MCP` — inline JSON registry (wins on name conflicts).
- `GAMA_MCP_SERVERS_PATH` — alternate native registry path.
- `GAMA_MCP_REMOTE=1` — enable remote Streamable HTTP servers.
- `GAMA_MCP_ALLOW_LOOPBACK=1` — allow http loopback URLs for local development.
- `GAMA_MCP_ENV_ALLOW` — extra allowed `env:` reference variable names.
- `GAMA_MCP_ECOSYSTEM=1` — ecosystem discovery compatibility switch.
- `GAMA_MCP_NPX_ALLOW` — extra pinned npm packages allowed for `npx`.

## Verification commands

```bash
python3 -m py_compile examples/plugins/hello-plugin/run.py \
  examples/plugins/hello-plugin/hooks/log_event.py
python3 gama_plugin_cli.py validate examples/plugins/hello-plugin --strict --json
python3 -m pytest -q gama_dsc/tests/test_batch165_ecosystem_starter.py
ruff check .
```

## Security notes

- No secrets in examples or manifests: use `env:`/`vault:` references and `.invalid` hosts.
- Examples must never live in `.gama/`, `.claude/`, `.gamacode/`, or user home folders;
  copy them into place when you want to activate them.
- Plugins run as local subprocesses with the privileges of the harness user; review
  `run.py` and hook scripts before installing third-party plugins.
- Prefer `gama-plugin validate --strict` and `check` before `install`; both are static and
  never execute plugin code.
- Keep agent tool lists explicit and read-only unless write access is truly required.
- Project hooks and project MCP entries are opt-in/approval-gated by design; do not
  auto-approve unreviewed project configuration.
