# Benchmarks

This public repository ships the GAMACODE desktop agent. Internal development/operator benchmark suites, private datasets and infrastructure-specific benchmark artifacts are not part of this repository or desktop bundle.

For public product information and any published benchmark summaries, see https://gamai.io/gamacode-en.html and https://gamai.io/benchmarks-en.html.

You can evaluate GAMACODE on your own tasks and models locally; results depend on the configured provider, model, tools and task set.


## Reproducible local coding benchmark

The public repository includes a self-contained runner and six small Python repair tasks:

```bash
python3 benchmarks/gamacode_bench.py --url http://127.0.0.1:7125 --token "$GAMA_HARNESS_TOKEN" \
  --model deepseek-flash --out benchmarks/results/latest.json
```

Each task runs in a fresh temp directory, must fail its tests before the agent runs, is sent to `/chat`
with `tool_mode=code`, and is scored by rerunning the tests. The JSON report (`schema_version: 1`) records pass/fail/error/invalid counts,
agent latency, restored-test metadata, server version/build and available token usage. This is a transparent smoke benchmark for
edits + test verification, not a leaderboard; see `benchmarks/README.md` for methodology and limits.
