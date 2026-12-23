# Benchmarks and measured history

GAMA Harness / GAMACODE has been measured continuously since **October 2026**. The results below are from the **full development/operator harness** (versions 1.0–1.62.x, larger internal tool catalog). The public desktop build (`v1.62.87`) is a **51-tool single-user subset**; these numbers are historical development results, not a claim that the public desktop build tops any leaderboard.

We publish both strong and weak results, with dates, protocols, and caveats. Benchmark runs are repeated as the harness evolves; this document is updated as part of ongoing development.

## Best measured results (development harness)

| Benchmark | Best measured result | Date | Protocol / caveat |
|---|---:|---|---|
| SWE-bench Verified mini20 (pinned-env runner) | **12/16 = 75.0%** resolved | 2026-12-17 | `scripts/swebench_lite.py`, 16 instances, baseline 16/16, anti-tamper 0, avg 173.5 s; internal runner, not the official Docker protocol; small sample |
| SWE-bench-Lite dev sample (pytest subset) | **8/17 = 47%** | 2026-12-02 | 17-task sample; 514 s, $0.37; broader honest 29-task sample ≈ **41%** (dev 7/17, test 5/12); not full SWE-bench |
| SWE-lite internal benchmark (10 tasks) | **10/10 fixed** | 2026-11-13 | avg 39.5 s, 2.80 tools; hidden-test run **10/10**, 0 anti-tamper, avg 47.7 s |
| Aider polyglot (Python) | **32/34** | 2026-11-29 | Python subset; $0.42 |
| BFCL V4 | **95.0% simple / 94.0% multiple / 91.5% parallel / 76.67% irrelevance** | 2026-11-29 | external tool-calling benchmark |
| Internal eval pass@k | **60/60 pass@1=pass@3=1.000** | 2026-10-22 | 20 tasks ×3, $0.0354; internal code/sql/fact/format set |
| Internal eval hard | **30/30** | 2026-10-21 | 10 tasks ×3 |
| Internal regression suites | code10 **33/33**, code_hard **23/23**, code_ext **17/17**, code_session **9/9**, human_hard **10/10**, robust **16/16**, general20 **20/20**, deep5 **5/5**, parity_v2 **6/6**, canary **10/10 (0 false positives)** | 2026-11-29 | internal full-harness suites |
| Head-to-head vs opencode | **18/18 vs 18/18** on 6 Exercism tasks ×2 | 2026-12-02 | same model `deepseek-flash`; harness 288.2 s (faster than baseline 310.6 s) |

## Timeline

| Date | Milestone | Result |
|---|---|---|
| 2026-10-21 | First coding scoreboard (`bench/CODE_SCOREBOARD.md`, 6 Python tasks) | harness **6/6**, avg 2.78 s; codex 12.4 s, claude 16.1 s, opencode 27.2 s (all engines 6/6; mostly a speed test) |
| 2026-10-21/22 | `eval_passk` (20×3) + `eval_hard` (10×3) | **60/60** and **30/30**; cost $0.0354 |
| 2026-11-13 | SWE-lite internal 10 tasks, visible and hidden tests | **10/10** both runs; hidden tests read-only, 0 tamper |
| 2026-11-13 | **SWE-bench Verified mini20, official Docker `swebench==3.0.11`** | **6/20 resolved**; valid **6/16 = 37.5%**; 4 instances invalid (httpbin/DNS) excluded; $2.459; avg 321.7 s/instance |
| 2026-11-15 | Release 1.3.0 measurement report | pytest `test_swe_lite.py` **23 passed**; `test_eval*.py` **41 passed**; `/chat` **5/5** p50 978 ms; direct `exec_tool` **10/10** p50 15 ms; SWE-lite 1 task 1/1 fixed at 53.5 s |
| 2026-11-26–29 | Internal regression suites and external checks | code10 33/33, code_hard 23/23, code_ext 17/17, code_session 9/9, human_hard 10/10, robust 16/16, general20 20/20, deep5 5/5; canary 10/10 0 FP; 413 test files in the development tree |
| 2026-11-29 | External checks | Aider polyglot Python 32/34; BFCL V4 95.0/94.0/91.5/76.67; SWE-bench Lite batch 15/20 (later revised — see corrections) |
| 2026-12-02/03 | Honest SWE-bench-Lite evaluation (`docs/LEVEL_VS_WORLD_2026-12-02.md`) | sample 5/14 = **36%** (3 skipped), $0.5067; after P2P fix 6/17 = **35%**; best 8/17 = **47%**; broader 29-task sample ≈ **41%** (dev 7/17, test 5/12); reveals large-repo issue solving as the main gap |
| 2026-12-17 | SWE-bench Verified mini20, pinned-env runner | **12/16 = 75.0%**, avg 173.5 s, baseline 16/16, anti-tamper 0 |

## Corrections and caveats

- Older summaries listed “swe_lite 23/23, eval 41/41, live 10/10” (2026-11-15). These are **pytest test counts** (`tests/test_swe_lite.py`, `tests/test_eval*.py`) and tool probes, **not 23 solved SWE tasks**. The actual SWE-lite task run was 10/10; live `/chat` was 5/5 and `exec_tool` 10/10.
- SWE-bench Lite “15/20” (2026-11-29 batch) used a flawed `PASS_TO_PASS` sample and was later revised; cite the honest 36–47% samples instead.
- SWE-bench Verified mini20: the official Docker evaluator gave **6/16 = 37.5%** (2026-11-13), while the internal pinned-env runner later gave **12/16 = 75%** (2026-12-17). Different protocols/environments; do not mix them.
- All SWE-bench numbers here are small samples (16–29 tasks), not the full benchmark; confidence intervals are wide. No independent audit of these results has been performed.
- Internal suites (code10, general20, human_hard, etc.) are regression tests on the full development harness, not public leaderboard benchmarks.
- The public `gamai-io/gama-harness` repository is the **51-tool desktop build**; the benchmark scripts and reports are in the development/operator tree (`/opt/gama-harness/bench`, `reports/`, `tests/`) and are being migrated to the public repository incrementally.

## Related public benchmark work (separate from GAMACODE scores)

- **ClaimBench (formerly HarnessBench)** — <https://github.com/renatoschust-dot/claimbench> (MIT) and dataset <https://huggingface.co/datasets/BH-Language-AI/harnessbench-v1> (220 deterministic tasks): measures false-success and evidence-backed refusal of agents with programmatic oracles. Results for Qwen4-35B-A3B, GLM 5.3 flash and DeepSeek v4.1 flash, with published corrections and a committed private holdout. This is a separate benchmark suite, **not a GAMACODE score**.
- **gamai-evals** — <https://github.com/gamai-io/gamai-evals> (Apache-2.0): GUI-grounding / tool / refusal evaluator; earlier unreliable figures were withdrawn, and current tables include Wilson intervals and frozen manifests.
- **gama-lumi-bench** — <https://github.com/renatoschust-dot/gama-lumi-bench>: LLM benchmarks on LUMI (TTFT, false-success, determinism).
