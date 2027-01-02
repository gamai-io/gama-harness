# Benchmark results

`local-coding-v1` is a small self-contained smoke benchmark (not a leaderboard).
Reports here are sanitized summaries (no temp paths or model prose) from real runs.
Newer runs can use `--sanitize-out` to produce publishable reports deterministically; provenance
and usage totals are included in the schema.

- `2026-12-30-deepseek-flash-2.18.3.json`: 9/9 passed, 0 failed/errors/invalid, 192.5 s,
  model `deepseek-flash`, server 2.18.3 build `aac2fb23bf565c4c`, public 7125 instance,
  permission mode `yolo` (benchmark runner sets per-session mode). Reproduce with the command
  recorded in the JSON (use your own harness URL/token; temp dirs need `--shared-dir` when the
  harness runs as a different OS user).

- `2026-12-30-deepseek-flash-2.18.5.json`: 12/12 passed (0 failed/errors/invalid), 255.8 s, model `deepseek-flash`, server 2.18.5 build `2023392925a6827e`, public 7125 instance; full 12-task suite including 3 multi-file tasks.

- `2027-01-01-deepseek-flash-2.18.5.json`: 12/12 passed (0 failed/errors/invalid), 396.9 s, model `deepseek-flash`, server 2.18.5 build `bc9473163652809e`, public 7125 instance; fresh rerun after batch 161 hook schema compatibility fix; sanitized (`sanitized: true`, provenance git commit `1d4b1eb`, runner/tasks SHA-256, token-redacted command, usage totals). Smoke test only, not a leaderboard.

- `2027-01-01-nemotron-ultra-2.18.5.json`: 12/12 passed (0 failed/errors/invalid), 411.3 s, model `nvidia/nvidia/nemotron-3-ultra-550b-a55b` (NVIDIA NIM free-credit tier; report `cost_usd` is a default-price estimate, not NIM billing), server 2.18.5 build `bc9473163652809e`, public 7125 instance; sanitized provenance report. Two-model local smoke evidence, not a leaderboard.

- `2027-01-02-swebench-mini20-deepseek-flash-subset.json`: SWE-bench Verified mini20 live local-grader subset (2/20 configured instances), DeepSeek Flash, server 2.18.5 build `bc9473163652809e`: 1 resolved / 1 unresolved / 0 errors — `pallets__flask-5014` resolved (F2P 1/1, P2P 59/59), `pytest-dev__pytest-10356` unresolved (F2P 0/1, P2P 79/79). Local host-venv grader approximation, **not official SWE-bench Docker harness and not a leaderboard**. Env-spec follow-up (2027-01-02): 13 additional mini20 instances now prepare-validated via `--live --prepare-only` after Python 3.9/setuptools pins (see `benchmarks/README.md` for the current 19/20 validation status: pylint-4551/4604 live prepare-validated on 2027-01-02, `psf__requests-1724` quarantined).

- `2027-01-02-swebench-mini20-deepseek-flash-requests5414.json`: live local-grader single-instance validation for newly prepared `psf__requests-5414` (DeepSeek Flash, server 2.18.5 build `269f8d9ab24239c3`): prepared baseline failed F2P as expected, agent patch 569 bytes, F2P 1/1 passed, P2P failed (`p2p_rc=4`), status **unresolved**; `--predictions-out` wrote one 0600 JSONL prediction row (patch omitted from committed report). Local host-venv approximation, not official/leaderboard.

- `2027-01-02-opencode-compare-deepseek-flash-subset.json`: same-model local-coding-v1 subset smoke comparison (2 tasks: `dedupe_order`, `parse_duration`) with `deepseek/deepseek-flash` on GAMA 2.18.5 (harness `/chat`, yolo/code) vs OpenCode v2.6.7 standalone CLI (`opencode run --standalone --auto`): both 2/2 passed; GAMA wall 48.9 s, OpenCode 19.75 s (subset only, not a leaderboard; OpenCode argv fixed to positional message for v2.6.7).

- `2027-01-02-swebench-pylint4551-4604-prepare.json`: live `--live --prepare-only` validation of the two remaining pylint mini20 specs: 2/2 prepared (`pylint-dev__pylint-4551` baseline rc=2, `pylint-dev__pylint-4604` baseline rc=4), 0 errors; local host-venv grader approximation, not official/leaderboard. Raises mini20 spec live validation to 19/20 (remaining `psf__requests-1724` quarantined).
