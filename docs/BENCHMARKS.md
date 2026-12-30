# Benchmarks

This public repository ships the GAMACODE desktop agent. Internal development/operator benchmark suites, private datasets and infrastructure-specific benchmark artifacts are not part of this repository or desktop bundle.

For public product information and any published benchmark summaries, see https://gamai.io/gamacode-en.html and https://gamai.io/benchmarks-en.html.

You can evaluate GAMACODE on your own tasks and models locally; results depend on the configured provider, model, tools and task set.


## Reproducible local coding benchmark

The public repository includes a self-contained runner and nine small Python repair tasks (`tasks.json`, suite `local-coding-v1`):

```bash
python3 benchmarks/gamacode_bench.py --url http://127.0.0.1:7125 --token "$GAMA_HARNESS_TOKEN" \
  --model deepseek-flash --out benchmarks/results/latest.json
```

## Committed result (2026-12-30)

`benchmarks/results/2026-12-30-deepseek-flash-2.18.3.json`: **9/9 passed** (0 failed, 0 errors, 0 invalid), 192.5 s total, model `deepseek-flash`, server 2.18.3 build `aac2fb23bf565c4c`, public 7125 instance. This is one smoke run, not a leaderboard.

Each task runs in a fresh temp directory, must fail its tests before the agent runs, is sent to `/chat`
with `tool_mode=code`, and is scored by rerunning the tests. The JSON report (`schema_version: 1`) records pass/fail/error/invalid counts,
agent latency, restored-test metadata, server version/build and available token usage. This is a transparent smoke benchmark for
edits + test verification, not a leaderboard; see `benchmarks/README.md` for methodology and limits.

The tasks are order-preserving dedupe, slugify, duration parsing, interval merging, list chunking, RFC 4180 CSV escaping, recursive dict merge without input mutation, run-length encoding, and strict IPv4 validation. Failures are classified (`error_kind` / `error_stage`, e.g. `chat_timeout`, `http_error`, `test_failure`, `test_tampered`, `chat_ok_false`) so harness problems are not mixed up with wrong code; the harness `test_failed` gate maps to `test_failed`.

### Historical live run (2.18.1)

A single live run of the nine-task suite against a 2.18.1 server finished with **8 passed and 1 task stopped by the harness `test_failed` gate**. Afterwards the benchmark's classification/test handling was fixed (pytest-discoverable task tests, structured gate classification) and the canonical reference solutions were verified against the task tests. This is one run on one configuration, kept as a historical note: it is **not a leaderboard result**, not a model comparison, and no public SWE-bench/Terminal-Bench numbers exist. Results are not committed to the repository (`benchmarks/results/` is empty); if you publish your own, include the exact command, server version/build, model and date.
