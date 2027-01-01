# GAMACODE status (single source of truth)

_Last updated: 2027-01-01 (batch 156)._

## Current snapshot

- Public release: **2.18.5** (public `VERSION` unchanged).
- `gama_harness.py`: **5,174 lines** (from 97,958 at the refactor baseline; -92,784 / ~94.72%).
- Full pytest: **26,832 passed, 97 skipped** (plus 1,429 subtests), security directory scan **CLEAN**.
- Deployed runtime: canonical + owner/8433/7150 active; fleet oracle/linux3 synced and healthy; `gama-harness-sync` includes `gama_core` and `gama_agent` (fixed 2027-01-01).
- Monolith composition: ~1,954 compact wrapper pairs + imports are a deliberate compatibility/contract floor; remaining code is wiring, constants, and small helpers.

## Refactor finish plan

1. Batches 154-155 extracted tool/FS/sandbox/optional wiring, runtime classes, HTTP route allowlists, MCP bridge wiring, prompt setup, requests keep-alive, and public-profile overrides.
2. Batch 156 (done) extracted 116 remaining non-anchor helper functions into `gama_core/runtime/small_helpers.py`.
3. Optional final safe extraction (batch 157): path/misc wiring (~-100-150 lines), targeting ~5.0k floor. Then freeze monolith line-count reduction. Do not replace literal wrappers with dynamic generation: 109 test files (~4,751 tests) inspect wrapper AST/source and `test_batch148/152` enforce ≥1,900 compact literal blocks.
4. Execute `docs/PRODUCT_ASSESSMENT_2027-01-01.md` P0 items: ruff/mypy minimal gates + single-source status (ruff and status script done), external multi-model benchmark evidence, sandbox/security default, docs/IDE/distribution follow-through.

## Counts consistency

`scripts/check_status_counts.py` compares this file with `README.md`, `docs/ARCHITECTURE.md`, `docs/COMPARISON.md`, `docs/PRODUCT_ASSESSMENT_2027-01-01.md`, `CHANGELOG.md`, and the actual `gama_harness.py` line count. Run it in CI (and after every refactor batch).
