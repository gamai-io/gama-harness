# Contributing

Thanks for helping improve GAMA Harness (GAMACODE).

## Before you start

1. Open an issue or discussion for significant changes before starting work.
2. Fork the repository and create a topic branch.
3. Keep changes focused; do not include secrets, local paths, personal data, or generated
   runtime state.
4. By contributing, you agree your contributions are licensed under the Apache License 2.0.
5. Sign off commits (`git commit -s`) to indicate agreement with the Developer Certificate
   of Origin (DCO). Every commit in a pull request must carry a `Signed-off-by:` line.
6. Follow the security reporting process in `SECURITY.md` for vulnerabilities — do not open
   a public issue for a suspected vulnerability.

## Development setup

Python 3.10+ is required. A local virtual environment keeps checks isolated:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
```

If the `dev` extra is not available in your environment, install the check tools directly:

```bash
pip install -e .
pip install pytest requests cryptography ruff mypy
```

## Fast checks (run these while iterating)

```bash
python3 -m py_compile gama_harness.py
ruff check .
mypy
python3 -m pytest -q gama_dsc/tests/test_slash_commands.py
```

Targeted pytest runs are the fastest feedback loop. Pick the test modules that cover the
files you touched; the batch tests under `gama_dsc/tests/test_batch*` follow the same
offline, deterministic style.

## Full validation before a pull request

```bash
python3 -m py_compile gama_harness.py
python3 -m pytest -q
python3 scripts/check_status_counts.py
bash scripts/security_scan.sh
bash packaging/test_packaging.sh
```

Notes:

- `scripts/check_status_counts.py` verifies that documentation counts stay consistent with
  the code. Do not hand-edit counts in `CHANGELOG.md` or status docs in feature PRs; the
  maintainer updates them at release time.
- `scripts/security_scan.sh` scans for secret-like literals and unsafe patterns. Never use
  real tokens, private keys, or production hostnames in tests, docs, or examples — use
  `example.invalid` hosts and `env:` references.
- `packaging/test_packaging.sh` checks the sdist/wheel contents via `MANIFEST.in`. New
  top-level directories that ship with the package (such as `examples/` or `commands/`)
  must be included there.
- Keep Python changes standard-library-first and ruff-clean. Avoid adding new runtime
  dependencies unless discussed in an issue first.
- Do not modify existing tests to make a new feature pass; add or update tests for the
  behavior you change and keep them deterministic and offline.

## Style and scope

- Match surrounding naming, structure, and error-handling patterns.
- Prefer small extracted modules or helpers to growing `gama_harness.py`.
- Keep new files ASCII/UTF-8 clean and avoid generated runtime artifacts in commits.
- Do not commit `_sessions.json`, logs, databases, `.venv`, or personal plugin/skill
  directories (`.gama/`, `.claude/`, `.gamacode/`).
- Documentation links should be relative within `docs/` and resolve to real files.

## Extension starters (ecosystem)

If you are contributing an example skill, custom agent, command, plugin, or MCP config,
start from the shipped templates and read [docs/ECOSYSTEM.md](docs/ECOSYSTEM.md):

- Skill: `examples/skills/repo-orient/SKILL.md`
- Agent: `examples/agents/small-diff-reviewer.md`
- Commands: `commands/explain.md`, `commands/write-tests.md`
- Plugin: `examples/plugins/hello-plugin/plugin.json` (+ `run.py`, `hooks/log_event.py`)
- MCP: `examples/mcp/mcp_servers.local.json`, `mcp_servers.remote.json`,
  `project.mcp.json`

Validate plugins with `gama-plugin validate --strict` and run
`python3 -m pytest -q gama_dsc/tests/test_batch165_ecosystem_starter.py` when you touch
ecosystem examples or their documentation. Examples must not contain secrets,
shell-injection patterns, or `*` tool grants in agent/skill definitions.

## Good first issues

New contributors can look for the `good first issue` and `help wanted` labels on the
GitHub issue tracker: https://github.com/gamai-io/gama-harness/issues

Concrete candidate tasks derived from the product assessment (P1/P2) and status notes:

- **Docs: extension contract and lifecycle** — add a request lifecycle diagram and
  extension boundary notes to `docs/ARCHITECTURE.md` (P1, assessment item 9).
- **Docs: troubleshooting recipes** — expand `docs/SUPPORT.md` / `TROUBLESHOOTING.md`
  with reproducible examples for common doctor `WARN` rows and MCP scope approvals (P2).
- **Tests: ecosystem examples** — add offline parser tests for new skills, agents,
  commands, plugins, or MCP configs following the batch-165 test style (P1).
- **Packaging: sdist contents** — verify new examples/docs ship via `MANIFEST.in` in
  `packaging/test_packaging.sh` (P2 release hygiene).
- **IDE: read-only extension polish** — documentation or small fixes in
  `packaging/vscode-extension/` without publishing (P1, assessment item 5).
- **CI: script hardening** — improve deterministic, offline checks in `scripts/` (for
  example `security_scan.sh` or `check_status_counts.py`) with tests (P1, item 8).

These are starting points, not a commitment to a specific design — discuss the approach in
an issue first, and keep pull requests small and reviewable.

## Roadmap and process

- See [docs/STATUS.md](docs/STATUS.md) for current counts and the active plan.
- See [docs/PRODUCT_ASSESSMENT_2027-01-01.md](docs/PRODUCT_ASSESSMENT_2027-01-01.md) for
  the product gap assessment (P0–P2) that these issues are drawn from.
- See [docs/ECOSYSTEM.md](docs/ECOSYSTEM.md) for the extension cookbook and
  [docs/CLI.md](docs/CLI.md) for helper CLIs.
- Maintainers review pull requests for correctness, tests, security, and documentation
  impact. Keep the DCO sign-off and a clear description of the problem and fix.

Please follow the security reporting process in `SECURITY.md` for vulnerabilities.
