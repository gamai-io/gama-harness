# Benchmarks

This public repository ships the GAMACODE desktop agent. Internal development/operator benchmark suites, private datasets and infrastructure-specific benchmark artifacts are not part of this repository or desktop bundle.

For public product information and any published benchmark summaries, see https://gamai.io/gamacode-en.html and https://gamai.io/benchmarks-en.html.

You can evaluate GAMACODE on your own tasks and models locally; results depend on the configured provider, model, tools and task set.


## Reproducible local coding benchmark

The public repository includes a self-contained runner and twelve small Python repair tasks (`tasks.json`, suite `local-coding-v1`, including three multi-file tasks that require editing two or more files):

```bash
python3 benchmarks/gamacode_bench.py --url http://127.0.0.1:7125 --token "$GAMA_HARNESS_TOKEN" \
  --model deepseek-flash --out benchmarks/results/latest.json
```

## Committed results (2026-12-30)

`benchmarks/results/2026-12-30-deepseek-flash-2.18.5.json`: **12/12 passed** (0 failed, 0 errors, 0 invalid), 255.8 s total, model `deepseek-flash`, server 2.18.5 build `2023392925a6827e`, public 7125 instance, full 12-task suite (including 3 multi-file tasks).

`benchmarks/results/2026-12-30-deepseek-flash-2.18.3.json`: earlier **9/9 passed** (192.5 s) on the nine-task suite before the 3 multi-file tasks were added. Both are single smoke runs, not a leaderboard.

Each task runs in a fresh temp directory, must fail its tests before the agent runs, is sent to `/chat`
with `tool_mode=code`, and is scored by rerunning the tests. The JSON report (`schema_version: 1`) records pass/fail/error/invalid counts,
agent latency, restored-test metadata, server version/build and available token usage. This is a transparent smoke benchmark for
edits + test verification, not a leaderboard; see `benchmarks/README.md` for methodology and limits.

The tasks are order-preserving dedupe, slugify, duration parsing, interval merging, list chunking, RFC 4180 CSV escaping, recursive dict merge without input mutation, run-length encoding, strict IPv4 validation, and three multi-file tasks: byte-size formatting in `helpers.py` + `app.py`, dataclass/JSON conversion in `models.py` + `app.py`, and calculator library + CLI parsing in `calc.py` + `cli.py`. Failures are classified (`error_kind` / `error_stage`, e.g. `chat_timeout`, `http_error`, `test_failure`, `test_tampered`, `chat_ok_false`) so harness problems are not mixed up with wrong code; the harness `test_failed` gate maps to `test_failed`.

### Historical live run (2.18.1)

A single live run of the earlier nine-task suite against a 2.18.1 server finished with **8 passed and 1 task stopped by the harness `test_failed` gate** (the suite now has twelve tasks). Afterwards the benchmark's classification/test handling was fixed (pytest-discoverable task tests, structured gate classification) and the canonical reference solutions were verified against the task tests. This is one run on one configuration, kept as a historical note: it is **not a leaderboard result**, not a model comparison, and no public SWE-bench/Terminal-Bench numbers exist. Results are not committed to the repository (`benchmarks/results/` is empty); if you publish your own, include the exact command, server version/build, model and date.

## Historical internal benchmark context (older versions — not current proof)

Internal development history includes older SWE-bench/Terminal-Bench experiments and a separate `harnessbench` repository, predating the public 2.18.5 tree and using earlier harness versions (e.g. 1.62.x, December 2026). An internal report from 2026-12-18 (v1.62.39) recorded, among other runs: SWE-bench valid16 no-net **12/16**, Aider polyglot baseline **30/34**, and Terminal-Bench 2.0 pinned-20 GAMA Pro runs **13/20, 14/20, 13/20**. Those artifacts are operator/internal history: they are **not** committed to this repository, **not** independent public leaderboard results, and **not** evidence for the current 2.18.5 build. They are listed here for context so the project's history is not misrepresented; current 2.18.5 evidence remains the reproducible 12-task local smoke benchmark above until a fresh multi-model public SWE-bench/Terminal-Bench run is published.
