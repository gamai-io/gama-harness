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

## Committed results

`benchmarks/results/2027-01-01-deepseek-flash-2.18.5.json`: **12/12 passed** (0 failed, 0 errors, 0 invalid), 396.9 s total, model `deepseek-flash`, server 2.18.5 build `bc9473163652809e`, public 7125 instance, full 12-task suite; sanitized report with provenance (runner/tasks SHA-256, git commit `1d4b1eb`, token-redacted command) and usage totals. This was a fresh rerun on 2027-01-01 after the Claude/Codex hook schema compatibility fix (previous runs could be blocked by third-party user hooks).

`benchmarks/results/2027-01-01-nemotron-ultra-2.18.5.json`: **12/12 passed** (0 failed, 0 errors, 0 invalid), 411.3 s total, model `nvidia/nvidia/nemotron-3-ultra-550b-a55b` (NVIDIA NIM free-credit tier; `cost_usd` in report is a harness estimate using default pricing because the model is absent from `prices.json`, actual NIM tier is $0), server 2.18.5 build `bc9473163652809e`, public 7125 instance, full 12-task suite; sanitized provenance report. Two-model smoke evidence (different providers), still a 12-task smoke and not a SWE-bench/Terminal-Bench leaderboard claim.

`benchmarks/results/2026-12-30-deepseek-flash-2.18.5.json`: **12/12 passed** (0 failed, 0 errors, 0 invalid), 255.8 s total, model `deepseek-flash`, server 2.18.5 build `2023392925a6827e`, public 7125 instance, full 12-task suite (including 3 multi-file tasks).

`benchmarks/results/2026-12-30-deepseek-flash-2.18.3.json`: earlier **9/9 passed** (192.5 s) on the nine-task suite before the 3 multi-file tasks were added. Both are single smoke runs, not a leaderboard.

Each task runs in a fresh temp directory, must fail its tests before the agent runs, is sent to `/chat`
with `tool_mode=code`, and is scored by rerunning the tests. The JSON report (`schema_version: 1`) records pass/fail/error/invalid counts,
agent latency, restored-test metadata, server version/build and available token usage. It also
includes a `provenance` block (runner/tasks SHA-256, Python version, best-effort git commit, and
token-redacted command), aggregate `summary.usage_totals`, and optional `--sanitize-out` writing
that removes server URL/health and raw reply/failure prose for safe public artifacts. A token is
never written to the report. This is a transparent smoke benchmark for
edits + test verification, not a leaderboard; see `benchmarks/README.md` for methodology and limits.

The tasks are order-preserving dedupe, slugify, duration parsing, interval merging, list chunking, RFC 4180 CSV escaping, recursive dict merge without input mutation, run-length encoding, strict IPv4 validation, and three multi-file tasks: byte-size formatting in `helpers.py` + `app.py`, dataclass/JSON conversion in `models.py` + `app.py`, and calculator library + CLI parsing in `calc.py` + `cli.py`. Failures are classified (`error_kind` / `error_stage`, e.g. `chat_timeout`, `http_error`, `test_failure`, `test_tampered`, `chat_ok_false`) so harness problems are not mixed up with wrong code; the harness `test_failed` gate maps to `test_failed`.

### Historical live run (2.18.1)

A single live run of the earlier nine-task suite against a 2.18.1 server finished with **8 passed and 1 task stopped by the harness `test_failed` gate** (the suite now has twelve tasks). Afterwards the benchmark's classification/test handling was fixed (pytest-discoverable task tests, structured gate classification) and the canonical reference solutions were verified against the task tests. This is one run on one configuration, kept as a historical note: it is **not a leaderboard result**, not a model comparison, and no public SWE-bench/Terminal-Bench numbers exist. Sanitized reports are committed under `benchmarks/results/` (e.g. the 2.18.5 12/12 smoke run); if you publish your own, include the exact command, server version/build, model and date.

## SWE-bench Verified mini20 adapter (offline dry-run increment)

`benchmarks/swebench_adapter.py` + `benchmarks/swebench_verified_mini20.json` (public
`princeton-nlp/SWE-bench_Verified` test subset, 20 instances, source provenance in the JSON) provide
an offline, stdlib-only validation/dry-run adapter:

```bash
python3 benchmarks/swebench_adapter.py --list
python3 benchmarks/swebench_adapter.py --dry-run --out /tmp/swebench_dry_run.json
```

The adapter validates manifest fields/duplicate or unsafe IDs, builds task prompts that exclude
hidden `test_patch`/gold `patch`/`FAIL_TO_PASS`/`PASS_TO_PASS` fields, and emits a deterministic
dry-run report (`schema_version`, suite, count, `instance_ids_sha256`, per-instance F2P/P2P counts,
and limits note). **It does not run models or claim SWE-bench results**: live /chat runs, repo
checkouts, grading, and multi-model evidence remain future work; old internal SWE-bench numbers
remain historical only and are not current 2.18.5 proof.

## SWE-bench Verified mini20 live local grader (2027-01-02 increment)

`benchmarks/swebench_adapter.py --live` now clones each selected instance at its `base_commit`, builds an isolated per-instance `uv` venv from `benchmarks/swebench_env_specs.json`, validates that hidden FAIL_TO_PASS tests fail at baseline, sends only public fields (`repo`, `base_commit`, `problem_statement`) plus the checkout path to `/chat`, extracts the model's patch, restores hidden test paths from base, applies the hidden `test_patch`, and grades FAIL_TO_PASS + PASS_TO_PASS. Reports are sanitized (no prompt/test_patch/gold patch/reply text; token redacted) and explicitly carry `limits: "local host-venv grader approximation; not official SWE-bench Docker harness; not a leaderboard"`.

Committed initial live subset (`benchmarks/results/2027-01-02-swebench-mini20-deepseek-flash-subset.json`, DeepSeek Flash, server 2.18.5 build `bc9473163652809e`): **1 resolved / 1 unresolved / 0 errors** — `pallets__flask-5014` resolved (F2P 1/1, P2P 59/59), `pytest-dev__pytest-10356` unresolved (patch produced, F2P 0/1, P2P 79/79). `benchmarks/swebench_env_specs.json` now configures all 20 instances; 17/20 are locally validated (15 prepare-only + the 2 live subset runs; see `benchmarks/README.md`), while 3 have documented manifest/baseline quirks (`psf__requests-1724`, `pylint-dev__pylint-4551/4604`). A later live local-grader run on newly prepared `psf__requests-5414` (`benchmarks/results/2027-01-02-swebench-mini20-deepseek-flash-requests5414.json`) produced a 569-byte patch and wrote official-format predictions JSONL via `--predictions-out`; F2P 1/1 passed but P2P failed (rc=4), so it is **unresolved**. Official Docker harness cross-check remains a dry-run plan (`benchmarks/swebench_docker_grader.py`; `swebench` package not installed on host). This is an intermediate local-grader increment, not an official SWE-bench score or leaderboard entry.

## Historical internal benchmark context (older versions — not current proof)

Internal development history includes older SWE-bench/Terminal-Bench experiments and a separate `harnessbench` repository, predating the public 2.18.5 tree and using earlier harness versions (e.g. 1.62.x, December 2026). An internal report from 2026-12-18 (v1.62.39) recorded, among other runs: SWE-bench valid16 no-net **12/16**, Aider polyglot baseline **30/34**, and Terminal-Bench 2.0 pinned-20 GAMA Pro runs **13/20, 14/20, 13/20**. Those artifacts are operator/internal history: they are **not** committed to this repository, **not** independent public leaderboard results, and **not** evidence for the current 2.18.5 build. They are listed here for context so the project's history is not misrepresented; current 2.18.5 evidence remains the reproducible 12-task local smoke benchmark above until a fresh multi-model public SWE-bench/Terminal-Bench run is published.
