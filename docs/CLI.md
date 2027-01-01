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

- `--json-schema PATH` validates the answer JSON against a fail-closed schema subset (unsupported keywords are rejected), retries up to `--json-schema-retries` (default 2, max 5), and shares `--max-budget-usd` cumulatively across retries.
- `--permission-mode` fails closed if the server rejects the mode change.
- `--max-budget-usd`, `--fallback-model`, `--disabled-tools` are applied server-side for the request.

## gama-tui

Standalone curses terminal UI (stdlib only) for a running harness (`--base`/`GAMA_HARNESS_URL`, `--token`, `--model`):

```bash
gama-tui                      # interactive TUI
gama-tui --prompt "..."       # one-shot
gama-tui --health | --list-models | --list-approvals
```

Ctrl+P opens the command palette; themes are selectable. `/permissions [mode]` (alias `/perm`) shows or sets the session permission mode (`default|plan|ask|acceptEdits|yolo`) through `POST /permissions/mode`, and the header/statusline displays the current mode.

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
