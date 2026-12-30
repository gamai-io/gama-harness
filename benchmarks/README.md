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
2. has its baseline tests run (must fail, otherwise marked `invalid_baseline`);
3. is sent to `/chat` with `tool_mode=code`; the prompt names the temp directory;
4. is scored in a fresh copy: original test files are restored, symlinks and
   shadow/blocklist files are skipped, and Python tests run with `-E -s -B` and a
   scrubbed environment; then tests are rerun.

The runner sets the per-session permission mode through `/permissions/mode`
(default `yolo`, because unattended benchmark runs have no approver; pass
`--permission-mode acceptEdits` or `''` if your server is configured another way).
`--shared-dir` opts into 0777 task dirs when the harness runs as another OS user;
the default 0700 dir is private.

Options: `--list`, `--only id1,id2`, `--timeout`, `--out report.json`,
`--keep`, `--shared-dir`, `--json`, `--require-health/--no-require-health`.
Token is sent only over HTTPS or loopback HTTP; cross-origin redirects are blocked.
Exit code is 0 only when the run completes with no failed/error/invalid tasks.

## Tasks

`tasks.json` (`local-coding-v1`) contains six self-contained Python tasks:
order-preserving dedupe, slugify, duration parsing, interval merging, list
chunking and RFC 4180 CSV escaping. They exercise editing files, running
tests and following an issue — not broad repository reasoning.

## Results

No external leaderboard claim is made. The JSON report (`schema_version: 1`) records per-task status, latency, restored tests,
server version/build and available usage; usage may be absent if the provider does not
return it. `suite` is `local-coding-v1`. Commit results only with the
exact command, server version/build, model and date so they can be reproduced.
