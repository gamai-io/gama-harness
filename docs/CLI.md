# GAMACODE CLI tools

All commands are stdlib-only and talk to the local harness HTTP API (default `http://127.0.0.1:7125`; override with `--url` / `GAMA_HARNESS_URL`, auth with `--token` / `GAMA_HARNESS_TOKEN`). Tokens are only sent over HTTPS or loopback HTTP; cross-host redirects are blocked.

## gama-harness run

```bash
gama-harness run "objasni ovaj repo" --no-stream
gama-harness run "vrati JSON" --json-schema schema.json --json-schema-retries 2
gama-harness run "zadatak" --max-budget-usd 0.25 --fallback-model deepseek/deepseek-pro
gama-harness run "zadatak" --disabled-tools fs_write,web_search
gama-harness run --list-tools --json
gama-harness run "zadatak" --permission-mode plan
```

Arguments: positional `text` (`-` reads the prompt from stdin), `--json` (always blocking `/chat` JSON), `--stream` / `--no-stream` (force SSE `/chat_stream` or blocking `/chat`; streaming is the default on a TTY), `--verbose` / `-v` (minimal SSE progress on stderr), `--url` (default `GAMA_HARNESS_URL`, `http://127.0.0.1:7125`), `--token` (`GAMA_TOKEN` wins over `GAMA_HARNESS_TOKEN`), `--sid`, `--continue` / `-c` (resume the last CLI session for this URL), `--permission-mode default|plan|ask|acceptEdits|yolo`, `--model`, `--max-steps` (default 30), `--timeout` (default 300), `--max-budget-usd`, `--fallback-model`, `--disabled-tools` (name or comma list; repeatable), `--list-tools`, `--json-schema`, `--json-schema-retries` (default 2, max 5).

- `--json-schema PATH` validates the answer JSON against a fail-closed schema subset (unsupported keywords are rejected), retries up to `--json-schema-retries` (default 2, max 5), and shares `--max-budget-usd` cumulatively across retries.
- `--permission-mode` fails closed if the server rejects the mode change.
- `--max-budget-usd`, `--fallback-model`, `--disabled-tools` are applied server-side for the request.
- Token safety: the token is sent only over HTTPS or plain HTTP to loopback (`127.0.0.1`/`localhost`/`::1`), and cross-origin redirects are blocked.

## Onboarding / config / doctor

```bash
gama-harness version            # also --version / -V
gama-harness serve              # or start; no flags (extra args are discarded)
gama-harness onboard --yes --env-file /tmp/gama.env --profile external --port 7125
gama-harness init --env /tmp/gama.env --profile owner
gama-harness show --env /tmp/gama.env
gama-harness doctor --json      # or: gama-doctor --json
```

- `version`, `--version`, `-V` print `gama-harness <VERSION>`.
- `serve` / `start` start the HTTP server without flags; the port comes from `HARNESS_PORT` (or `harness.json`, default 7125) and the host from `GAMA_HOST`/`HARNESS_HOST` (default `127.0.0.1`). Extra arguments after `serve`/`start` are discarded.
- `onboard` flags: `--env-file`, `--profile` (`external|owner|general|code|business`), `--port`, `--model`, `--llm-base`, `--api-key`, `--provider` (`auto|deepseek|deepinfra`), `--validate`, `--force`, `--yes`/`-y`, `--json`. It writes the env file (token generated externally when needed); an existing env file without `--force` exits 1 without changes.
- `init` / `show` route to `gama-config init` / `gama-config show` (`--env`, `--profile`, `--port`, `--model`, `--llm-base`, `--host`, `--permission-mode`, `--deferred-tools`, `--deferred-full`, `--turn-log`, `--token`, `--force`, `--json` for `init`; `--env` for `show`). `show` prints safe Settings without secrets.
- `gama-harness doctor` and `gama-doctor` accept `--env`, `--json` and `--config-only`; exits 1 on any FAIL.
- Packaging difference: the bash wrapper `packaging/gama-harness` exposes `start|stop|restart|status|logs|init|doctor|version|eval|tui|acp|run|onboard|plugin` (no `serve`; its `doctor` takes no flags and also checks systemd/port/env/health/disk). The pip console script (`gama-harness`) exposes the full CLI including `serve`/`start`, `show`, and the flag sets above.

## gama-tui

Standalone curses terminal UI (stdlib only) for a running harness (`--base`/`GAMA_HARNESS_URL`, `--token`, `--model`):

```bash
gama-tui                      # interactive TUI
gama-tui -c                   # continue latest session (interactive)
gama-tui -s <sid>             # resume a specific session (explicit wins over -c)
gama-tui --prompt "..."       # one-shot (combine with -c/-s to continue)
gama-tui --health | --list-models | --list-approvals
```

Ctrl+P opens the command palette; themes are selectable. `/permissions [mode]` (alias `/perm`) shows or sets the session permission mode (`default|plan|ask|acceptEdits|yolo`) through `POST /permissions/mode`, and the header/statusline displays the current mode. `/attach <file>` (alias `/prilog`) uploads a local file to the current session, `/attachments` lists them, `/detach` removes, and `/lang bs|en` switches UI language. `/worktree [status|diff|test [cmd]|merge [cleanup]|reject]` (alias `/wt`) drives the session git worktree: status summary, diff overlay, bounded test run, merge into repo (refuses dirty repo/conflicts abort cleanly), or reject/remove.

## VS Code extension (unpublished, v0.3)

`packaging/vscode-extension/` is a local, plain-JS, unpublished client — not part of the CLI and not on the Marketplace. Commands: Chat, Stop, Status, Set Token, New Session, Set Permission Mode, Open Web UI, Test Connection, and read-only selection commands (Ask About / Explain / Find Bugs in Selection; selection context is bounded to 20k characters). It does not apply edits itself; the chat stream shows bounded read-only summaries for `diff`, `edit_pending`, `tool_use` and `tool_result` SSE events. Note that setting `gamacode.permissionMode` to `acceptEdits`/`yolo` can let the server edit workspace files during a turn; the extension has no approval UI, so `/approve` prompts must be handled in the web UI. See `packaging/vscode-extension/README.md`.

## gama-agents

Thin HTTP client for background subagents and session roster:

```bash
gama-agents list --json
gama-agents sessions --limit 50
gama-agents logs bg_... --follow
gama-agents wait sub-... --max-wait 60
gama-agents stop bg_...          # or: gama-agents stop --all
```

## gama-goal

Budgeted goal loop with an independent verifier that calls `/chat` with `tools: []` and `max_steps: 1`:

```bash
gama-goal run "ispravi failing test" --max-turns 6 --token-budget 20000 --repeat-limit 2
gama-goal list --json
gama-goal show goal-20261228-...
```

State is stored as 0600 JSON under `~/.gamacode/goals` (`GAMA_GOALS_DIR`). Verifier output must be strict JSON `{"ok": bool, "reason": "..."}`.

## gama-oracle

Read-only second opinion (`tools: []`, `max_steps: 1`) with redaction before the prompt, token/USD caps and a 0600 JSONL usage ledger (no prompt text stored):

```bash
gama-oracle "provjeri ovaj pristup" --primary "predlog" --model deepseek/deepseek-pro \
  --max-tokens 1200 --max-cost-usd 0.05
```

Ledger path: `~/.gamacode/oracle_ledger.jsonl` (`GAMA_ORACLE_LEDGER`).

## gama-checks

Markdown CI checks from `.gama/checks/*.md` (frontmatter `name`, `severity: P0|P1|P2`) over a git diff:

```bash
gama-checks --repo . --base main --json
gama-checks --repo . --patch change.diff --require-checks
```

Missing checks directory is a no-op unless `--require-checks` is set; symlinked check dirs/files are ignored; reviewer JSON must contain a `findings` list; truncated diffs and malformed reviewer responses fail closed; each check runs with its own session id and `tools: []`.

## gama-plugin

```bash
gama-plugin check --strict --root ~/.gamacode/plugins
gama-plugin validate --strict --root ~/.gamacode/plugins --json
gama-plugin details ~/.gamacode/plugins/myplugin --json
gama-plugin scaffold my-plugin --root /tmp/gama-plugins
gama-plugin scaffold --root ~/.gamacode/plugins my-plugin
gama-plugin validate --strict /tmp/gama-plugins/my-plugin --json
gama-plugin install examples/plugins/hello-plugin --root ~/.gamacode/plugins
```

`--strict` treats warnings (e.g. legacy hook-only manifests) as errors. `details` prints a static inventory and heuristic token estimate without executing plugin code. `scaffold` creates a starter plugin under an explicit `--root`; `install` copies a local plugin directory into `<root>/<name>/` (also requires explicit `--root`). Hooks support `on_failure: block`; `before_tool`/`PermissionRequest` hooks are fail-closed by default. See [ECOSYSTEM.md](ECOSYSTEM.md) for the manifest field reference, hooks.json format, MCP cookbook and the shipped examples.

## gama-doctor / gama-features / gama-safemode

```bash
gama-harness doctor --json      # or: gama-doctor --json
gama-features --json
gama-safemode --exec -- gama-harness run "hello"
gama-harness --safe-mode run "hello"
```

`--safe-mode` disables plugins, hooks, extra MCP, auto-skills, conversation memory injection, hot reload and project/interop rules; if safe mode cannot be applied the process exits with an error instead of continuing unconfined. `--exec` runs a child command with the safe-mode environment.

## gama-missions / gama-artifacts

```bash
gama-missions list --json
gama-missions show mission-...
gama-artifacts store ./report.txt --type report --producer ci --json
gama-artifacts list --json
gama-artifacts verify art_...
gama-artifacts show art_... > out.bin
```

Missions: validation loop with fix items, max rounds, 0600 state (`GAMA_MISSIONS_DIR`). Artifacts: content-addressed `artifact-v1` envelopes (sha256 verify, 0600 storage, no execution, symlink/FIFO rejection).

## Guardian preflight (opt-in)

Set `GAMA_GUARDIAN=1` to enable deterministic preflight in permission profile checks. It can only tighten decisions (allow → ask → deny), never loosen; errors fail closed to deny. Optional audit: `GAMA_GUARDIAN_AUDIT=/path/guardian.jsonl` (0600, no raw args, hash only).

## Recipes

Recipe steps support `tool: "recipe"` for sub-recipes with parameter substitution, max depth (`GAMA_RECIPE_MAX_DEPTH`, default 3), cycle detection, inherited timeout and dry-run validation. `gama_recipes.schedule_spec(...)` / `tool_recipe({"action":"schedule",...})` returns a harness-compatible schedule job (`action: add`, `tool: recipe_run`) and validates cron (5 fields) and recipe parameters.
