# GAMACODE local coding benchmark

`gamacode_bench.py` is a small, transparent, reproducible benchmark for testing an
agent's ability to fix real files and verify them with tests. It is intentionally
**not** a leaderboard or a substitute for SWE-bench / Terminal-Bench.

**Safety warning:** the default benchmark run sets the session permission mode to
`yolo`, so the agent may run shell commands on the harness host. Run the harness in
an isolated container/VM, or pass `--permission-mode acceptEdits`/`''` with your own
rules, if you do not want unattended full access.

## Run

Start a harness (or use a running local one) and run:

```bash
python3 benchmarks/gamacode_bench.py --url http://127.0.0.1:7125 --token "$GAMA_HARNESS_TOKEN" \
  --model deepseek-flash --out benchmarks/results/latest.json
```

Each task:

1. is copied into a fresh temp directory;
2. has its baseline tests run (must fail with rc=1, otherwise marked `invalid_baseline`);
3. is sent to `/chat` with `tool_mode=code`; the prompt names the temp directory;
4. is scored in a fresh copy: original test files are restored, symlinks and
   shadow/blocklist files are skipped, and Python tests run with `-E -s -B` and a
   scrubbed environment; then tests are rerun.

The runner sets the per-session permission mode through `/permissions/mode`
(default `yolo`, because unattended benchmark runs have no approver; pass
`--permission-mode acceptEdits` or `''` if your server is configured another way).
`--shared-dir` opts into 0777 task dirs when the harness runs as another OS user;
the default 0700 dir is private.

Options: `--list`, `--only id1,id2`, `--timeout`, `--test-timeout`, `--out report.json`,
`--sanitize-out` (remove server URL/health and raw reply/failure prose for publishable reports),
`--keep`, `--shared-dir`, `--json`, `--require-health/--no-require-health`. Reports include
provenance (runner/tasks SHA-256, Python, best-effort git commit, token-redacted command) and
`summary.usage_totals`; tokens are never written. For the SWE-bench Verified mini20 offline
manifest validation/dry-run adapter, see `benchmarks/swebench_adapter.py` (`--list` /
`--dry-run`); it does not run models or claim live SWE-bench results.
Token is sent only over HTTPS or loopback HTTP; cross-origin redirects are blocked.
Exit code is 0 only when the run completes with no failed/error/invalid tasks.
Tasks JSON documents may have an optional top-level `"suite"` string; the report and
startup banner use it, defaulting to `local-coding-v1` when absent.

## SWE-bench Verified mini20 env specs

`benchmarks/swebench_env_specs.json` configures all **20/20** mini20 instances.
Live validation status (2027-01-02, local host-venv prepare/live): **19/20 validated**
(17 via `--live --prepare-only`: `mwaskom__seaborn-3069/3187`,
`psf__requests-1142/1766/1921/2317/2931/5414/6028`,
`pytest-dev__pytest-10051/10081/5262/5631/5787/5809`,
`pylint-dev__pylint-4551/4604`; plus 2 previously live-verified:
`pallets__flask-5014` resolved and `pytest-dev__pytest-10356` unresolved).
The 3 remaining mini20 quirks are now handled/annotated (20/20 specs configured):
- `psf__requests-1724` is quarantined via `quarantine_reason` in the env specs
  (live runs report it as `env_unavailable` / `quarantined` without cloning,
  installing, preparing or emitting a prediction): py2-only unicode-method bug;
  py3.9 F2P are network httpbin tests that pass at baseline; the added
  `test_unicode_method_name` is in P2P (correcting the earlier imprecise note that
  it was missing from the manifest F2P list).
- `pylint-dev__pylint-4551` uses `f2p_mode: "files"` (F2P pytest targets are the
  test-patch file paths instead of truncated parametrized nodeids). This grades
  whole test-patch files and is therefore looser than manifest nodeid-level F2P:
  results expose `f2p_mode` to flag the mode. It also sets
  `baseline_allow_errors: true` to accept a baseline collection error
  (`rc != 0`, `passed == 0`, `failed == 0`, `errors >= 1`).
- `pylint-dev__pylint-4604` keeps nodeid F2P and adds
  `baseline_allow_errors: true` for its baseline collection error.
- Both pylint specs set specific `baseline_error_markers`
  (`cannot import name 'get_annotation'/'infer_node' from 'pylint.pyreverse.utils'`
  for 4551; `cannot import name 'IS_PYPY' from 'pylint.constants'` for 4604), so
  the collection-error allowance only accepts those expected missing-symbol
  errors (a broken install/missing dependency is still `invalid_baseline`). The
  spec loader rejects `baseline_allow_errors: true` without non-empty markers.

Live `--live --prepare-only` validation on 2027-01-02 prepared both pylint specs
(2/2: `pylint-dev__pylint-4551` baseline rc=2, `pylint-dev__pylint-4604` baseline
rc=4; report `benchmarks/results/2027-01-02-swebench-pylint4551-4604-prepare.json`),
raising mini20 live validation to 19/20; only `psf__requests-1724` remains
quarantined rather than live-validated. No full live model/grading run is claimed
for the pylint specs, and the local grader is not official/leaderboard. Older specs were pinned to Python 3.9 and `setuptools<70` where
needed; `_parse_pytest_output` now parses the outer final pytest summary line
(handles "seconds" wording and ignores nested captured pytest output). Validate
offline with:

```bash
python3 benchmarks/swebench_adapter.py --dry-run --out /tmp/swe_dry.json
```

This adapter is a local host-venv grader approximation, **not** the official
SWE-bench Docker harness, and **never claim official results** from it.

### Predictions JSONL output (`--predictions-out`)

Live mode can emit SWE-bench-format predictions while it grades, one JSON object
per line (UTF-8, mode `0600`, written atomically via temp file + rename):

```bash
python3 benchmarks/swebench_adapter.py --live --model deepseek-flash \
  --out /tmp/swe_live.json --predictions-out /tmp/predictions.jsonl
```

Each row is exactly `{"instance_id", "model_name_or_path", "model_patch"}`, using
`model_name_or_path = --model` (or `gamacode-unknown` when unset). Only instances
with a non-empty extracted agent patch produce rows; an empty file is written if
the live run completes with no patches and the flag is set. `--prepare-only` never
writes predictions. Report JSON stays sanitized (no `model_patch` is included);
rows carry an additive `prediction_written` boolean, and the report config records
`predictions_out` as a boolean only. Prediction paths in provenance argv are
redacted like `--out`.

### Official Docker harness cross-check (`swebench_docker_grader.py`)

`benchmarks/swebench_docker_grader.py` is a stdlib-only planner/wrapper for the
**official** SWE-bench Docker evaluation harness. It never computes its own score
and never claims leaderboard results; any official result must come from
`swebench.harness.run_evaluation`. **Limits:** the official grader requires the
`swebench` Python package (`pip install swebench`), a working Docker daemon, and
network access to pull datasets/images. On this host Docker is present but the
`swebench` package is absent, so only the dry-run plan is verified unless the
package is installed.

```bash
# Dry-run plan (default): validates manifest + optional predictions, checks docker,
# swebench importability and disk; exit 0 for a valid plan even if swebench absent,
# exit 2 for bad manifest/predictions.
python3 benchmarks/swebench_docker_grader.py --dry-run \
  --predictions /tmp/predictions.jsonl --json

# Execute the official harness (requires swebench package + Docker daemon/network).
# Refuses with an honest JSON error report and rc 1 if prerequisites are missing.
python3 benchmarks/swebench_docker_grader.py --run \
  --predictions /tmp/predictions.jsonl --run-id swe-mini20-001 \
  --max-workers 4 --report-dir /tmp/swe_docker_reports --timeout 3600 --json
```

Predictions must use safe `instance_id`s, non-empty `model_name_or_path`, and string
`model_patch`; duplicate or unknown instance ids are errors (`--allow-unknown`
opts into unknown ids, `--require-patches` rejects empty patches). The plan JSON
includes manifest info, specs count, prediction metadata (no raw patches),
Docker/swebench/disk status, official command template and the `pip install
swebench` hint. `--run` scrubs `GAMA*`/secret-like env vars, captures output to a
log and records only a sanitized 4 KiB tail (plus exit code, timeout flag,
wall_ms, run_id, prediction count, complete flag and limits) in a report JSON under
the report directory or `--out`. Subprocess calls use list argv (no shell) with a
process-group kill on timeout.

## Terminal-Bench-style local slice

`benchmarks/terminal_bench_slice.json` (`terminal-coding-slice-v1`) is a local
terminal-style coding slice with five deterministic, sleep-free, network-free tasks
(log awk/grep-like summary, POSIX shell quoting and exit codes, CSV-to-JSON quoting,
build shell script regeneration, dry-run symlink-safe cleanup). It is **NOT official
Terminal-Bench** and is not a leaderboard. Use `benchmarks/terminal_bench_adapter.py`:

```bash
python3 benchmarks/terminal_bench_adapter.py --dry-run   # offline JSON manifest summary
python3 benchmarks/terminal_bench_adapter.py --list      # same offline manifest summary
python3 benchmarks/terminal_bench_adapter.py --run --url http://127.0.0.1:7125 \
  --token "$GAMA_HARNESS_TOKEN" --model deepseek-flash --out /tmp/terminal.json --sanitize-out
```

`--run` forwards arguments (including `--only`, `--url`, `--token`, `--model`, `--out`,
`--sanitize-out`, `--keep`, `--json`, `--list`) to `gamacode_bench.main` with
`--tasks <slice>`. Dry-run is offline; it validates tasks via
`gamacode_bench._load_tasks` and prints JSON with suite, count, tasks, SHA-256 and limits.

## Same-model OpenCode comparison

`benchmarks/compare_opencode.py` compares the same tasks with the same explicitly
named model between GAMA (`gamacode_bench.py`) and standalone OpenCode (`opencode run
--standalone --auto`) on the OpenCode side. It is **not a leaderboard**; results are
local and only comparable when tasks, model and environment match. Dry-run is offline
by default (checks `opencode --version` locally; `--check-health` opts into a GAMA
`/health` request):

```bash
python3 benchmarks/compare_opencode.py --dry-run --json \
  --model deepseek-flash --out /tmp/compare_plan.json
python3 benchmarks/compare_opencode.py --run --model deepseek-flash \
  --url http://127.0.0.1:7125 --token "$GAMA_HARNESS_TOKEN" \
  --out /tmp/compare.json --json
```

Dry-run emits a sanitized JSON plan (suite `<tasks suite>-vs-opencode`, versions,
commands/prompt templates, tasks, provenance with SHA-256 and token-redacted argv).
`--run` requires a non-empty explicit model (`--model` or `GAMA_BENCH_MODEL`), runs the
GAMA side with `--sanitize-out`, then runs OpenCode per task with a scrubbed
environment (GAMA_*/HARNESS_* tokens removed, HOME/XDG/provider keys kept), checks the
baseline first, scores in a restored-test copy, times out hung commands safely, and
reports per-task statuses plus side-by-side pass rates/wall_ms. Auth/CLI failures are
recorded honestly as errors and exit non-zero. Raw prompts/prose and tokens are never
written to the report.

## Tasks

`tasks.json` (`local-coding-v1`) contains twelve self-contained Python tasks:
order-preserving dedupe, slugify, duration parsing, interval merging, list
chunking, RFC 4180 CSV escaping, recursive dict merging without input mutation,
run-length encoding with explicit counts, strict dotted-quad IPv4 validation, and
three multi-file repair tasks: byte-size formatting split across `helpers.py` and
`app.py`, dataclass/JSON conversion across `models.py` and `app.py`, and a
calculator library plus CLI argument parsing across `calc.py` and `cli.py`.
The last six are stronger small bug/feature tasks whose test scripts cover edge
cases beyond the prompt examples (nested containers/non-mutation, multi-digit and
non-ASCII runs, leading zeros/whitespace/signs/extra octets, invalid sizes and
duplicate sorting, missing/extra model fields and tags aliasing, negative/decimal
operands and division by zero). They exercise editing one or more files, running
tests and following an issue — not broad repository reasoning.

## Error classification

Report rows use `status` (`passed`, `failed`, `error`, `invalid_baseline`) plus
machine-readable fields so harness/infrastructure problems are not confused with
wrong code:

- `error_kind`: `chat_timeout` (the `/chat` HTTP call exceeded `--timeout`),
  `http_error` (non-2xx `/chat` or setup response, with `http_status`),
  `transport_error`, `protocol_error`, `chat_ok_false` (HTTP 200 with `ok:false`),
  `test_failure` / `test_timeout` (agent turn finished but restored tests failed),
  `invalid_baseline`, or `setup_error`;
- `error_stage`: `chat`, `test`, `baseline`, or `setup`;
- `http_status` when an HTTP error was received, `chat_timeout: true` for chat
  timeouts, and `stop_sent` when a best-effort `/stop` was posted after a failed or
  timed-out chat turn.

`summary.error_kinds` counts these classifications in the JSON report. A timed-out
or HTTP-errored chat turn is an `error`, not a test `failed`, but still makes the
run exit non-zero.

## Results

No external leaderboard claim is made. The JSON report (`schema_version: 1`) records
per-task status, error classification, latency, restored tests, server
version/build and available usage; usage may be absent if the provider does not
return it. `suite` is `local-coding-v1`. Commit results only with the exact command,
server version/build, model and date so they can be reproduced.

## Limits

- One attempt per task; a slow or hung model/tool call is charged against the
  per-task `/chat` timeout (default 180 s) and recorded as `chat_timeout`. The
  benchmark only sends `/stop` best-effort after a failed chat call; server-side
  work that does not stop immediately may still consume resources.
- Scoring checks only the restored test command, not code style, task-prompt
  compliance, or edits outside test files. The restore step prevents passing by
  modifying the bundled test script, but is not a full sandbox.
- The suite is tiny and synthetic; it is a smoke test for edit/test loops, not a
  measure of general software-engineering ability or a model leaderboard.


Official SWE-bench Docker harness probe (2027-01-02, `swebench` 5.0.2 in temporary venv): `benchmarks/swebench_docker_grader.py --run` executed the official `swebench.harness.run_evaluation` with an empty-patch prediction for `mwaskom__seaborn-3069` (harness rc=0; 1 empty patch, 0 resolved/unresolved). This is pipeline/preflight evidence only, not a score; sanitized report: `benchmarks/results/2027-01-02-swebench-official-empty-patch-probe.json`. Official images are not cached locally yet.

Terminal-Bench package probe (2027-01-02): `terminal-bench==0.2.18` installed in a temporary venv; `tb --help`, `tb tasks --help` and `tb datasets --help` work. Official Terminal-Bench dataset/task execution is not yet wired into `benchmarks/terminal_bench_adapter.py` (existing adapter remains local terminal slice only).
