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
