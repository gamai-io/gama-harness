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

- `2027-01-02-swebench-mini20-deepseek-flash-subset.json`: SWE-bench Verified mini20 live local-grader subset (2/20 configured instances), DeepSeek Flash, server 2.18.5 build `bc9473163652809e`: 1 resolved / 1 unresolved / 0 errors — `pallets__flask-5014` resolved (F2P 1/1, P2P 59/59), `pytest-dev__pytest-10356` unresolved (F2P 0/1, P2P 79/79). Local host-venv grader approximation, **not official SWE-bench Docker harness and not a leaderboard**.
