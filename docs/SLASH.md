# Slash commands

GAMACODE supports built-in slash commands (`/help`, `/model`, `/compact`, `/clear`, `/rewind`,
`/sessions`, `/mcp`, `/permissions`, `/test`, `/memory`, `/init`, `/agents`, ...) plus
Markdown-defined **custom commands** (Claude Code / OpenCode style).

## Custom commands

Put `*.md` files in any of these locations (first match wins, project overrides user/install):

| Scope | Directories |
|---|---|
| Project | `<cwd>/.gama/commands/`, `<cwd>/.claude/commands/` |
| User | `~/.gamacode/commands/`, `~/.claude/commands/` |
| Install | `<gama-harness>/commands/` |

Subdirectories create namespaced commands with `:`: `commands/team/review.md` → `/team:review`.
Hidden files/dirs and symlinks escaping the commands directory are ignored; files are capped at 64 KB.

### File format

```md
---
description: Deploy one service to an environment
argument-hint: <service> <env>
model: deepseek-flash
allowed-tools: shell fs_read, fs_grep
---
Deploy $1 to $2. Full arguments: $ARGUMENTS
Use {{args}} as an alias for $ARGUMENTS.
```

Supported frontmatter keys: `description`, `argument-hint` (alias `args`/`hint`), `model`,
`allowed-tools` (alias `tools`, comma/space list). Placeholders: `$1`..`$9`, `$ARGUMENTS`,
`{{args}}`.

`model` in frontmatter switches the session model for that command when the request did not
explicitly specify another model. `allowed-tools` is reported in `/slash/list` and tool results.

### API

- `GET /slash/list` (X-Token auth) returns `{ok, count, commands:[{name, description, example,
  min_args, source, argument_hint?, model?, allowed_tools?}]}`; the web UI uses it for `/`
  autocomplete in the composer and command palette.
- The `slash` tool supports `action=list` and `action=run` (`name`, `args`) for custom commands.
- Custom commands run in `/chat` by expanding to their prompt with arguments substituted.
