# GAMACODE status (single source of truth)

_Last updated: 2027-01-01 (batch 155, commit `7352b42`)._

## Current snapshot

- Public release: **2.18.5** (public `VERSION` unchanged).
- `gama_harness.py`: **5,457 lines** (from 97,958 at the refactor baseline; -92,501 / ~94.43%).
- Full pytest: **26,341 passed, 97 skipped** (plus 1,429 subtests), security directory scan **CLEAN**.
- Deployed runtime: canonical build `d98f930001a7f919`; owner/8433/7150 `a7767ca439b50076`; fleet oracle/linux3 synced and healthy; `gama-harness-sync` includes `gama_core` and `gama_agent` (fixed 2027-01-01).
- Monolith composition: ~1,954 compact wrapper pairs + imports are a deliberate compatibility/contract floor; remaining code is wiring, constants, and small helpers.

## Refactor finish plan

1. Batch 155 (done) extracted runtime classes, HTTP route allowlists, MCP bridge wiring, prompt setup, requests keep-alive, and public-profile overrides.
2. Optional final safe extraction (batch 156): small non-anchor helper functions and remaining path/misc wiring (~-300 lines), targeting ~4.9-5.0k lines floor.
3. Freeze monolith line-count reduction. Do not replace literal wrappers with dynamic generation: 109 test files (~4,751 tests) inspect wrapper AST/source and `test_batch148/152` enforce ≥1,900 compact literal blocks.
4. Execute `docs/PRODUCT_ASSESSMENT_2027-01-01.md` P0 items: ruff/mypy minimal gates + single-source status (ruff and status script done here), external multi-model benchmark evidence, sandbox/security default, docs/IDE/distribution follow-through.

## Counts consistency

`scripts/check_status_counts.py` compares this file with `README.md`, `docs/ARCHITECTURE.md`, `docs/COMPARISON.md`, `docs/PRODUCT_ASSESSMENT_2027-01-01.md`, `CHANGELOG.md`, and the actual `gama_harness.py` line count. Run it in CI (and after every refactor batch).
