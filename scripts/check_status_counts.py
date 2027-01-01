#!/usr/bin/env python3
"""Verify canonical status numbers stay consistent across docs and source."""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _must(text: str, pattern: str, label: str):
    m = re.search(pattern, text)
    if not m:
        raise SystemExit(f"check_status_counts: missing {label} (pattern {pattern!r})")
    return m


def main() -> int:
    status = (ROOT / "docs" / "STATUS.md").read_text(encoding="utf-8")
    lines = int(_must(status, r"`gama_harness\.py`:\s*\*\*([\d,]+) lines\*\*", "STATUS harness lines").group(1).replace(",", ""))
    tm = _must(status, r"Full pytest:\s*\*\*([\d,]+) passed, ([\d,]+) skipped\*\*", "STATUS pytest counts")
    tests = int(tm.group(1).replace(",", ""))
    skips = int(tm.group(2).replace(",", ""))
    actual_lines = len((ROOT / "gama_harness.py").read_text(encoding="utf-8").splitlines())
    if actual_lines != lines:
        raise SystemExit(f"check_status_counts: gama_harness.py is {actual_lines} lines, STATUS says {lines}")

    k = round(lines / 1000, 1)
    checks = [
        ("README.md", [f"~{k:.1f}k-line monolith", "docs/STATUS.md"]),
        ("docs/ARCHITECTURE.md", [f"{lines:,} lines", f"{tests} passed, {skips} skipped"]),
        ("docs/COMPARISON.md", [f"{tests} passed, {skips} skipped", f"~{k:.1f}k lines"]),
        ("docs/PRODUCT_ASSESSMENT_2027-01-01.md", [f"{lines:,}".replace(",", ".") + " linija", f"{tests:,}".replace(",", ".") + f" passed / {skips} skipped", f"{k:.1f}".replace(".", ",") + "k"]),
        ("CHANGELOG.md", [f"current `main` full pytest is {tests:,} passed / {skips} skipped"]),
    ]
    for rel, needles in checks:
        text = (ROOT / rel).read_text(encoding="utf-8")
        for needle in needles:
            if needle not in text:
                raise SystemExit(f"check_status_counts: {rel} missing {needle!r}")
    print(f"STATUS OK: harness {lines} lines, pytest {tests} passed / {skips} skipped, k={k:.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
