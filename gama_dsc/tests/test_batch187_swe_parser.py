"""Batch 187: _parse_pytest_output uses the bottom-most summary line (offline)."""
import importlib.util
import pathlib
import sys

import pytest

BENCH = pathlib.Path(__file__).resolve().parents[2] / "benchmarks"


@pytest.fixture(scope="module")
def parse():
    if str(BENCH) not in sys.path:
        sys.path.insert(0, str(BENCH))
    spec = importlib.util.spec_from_file_location("b187_swebench_adapter", str(BENCH / "swebench_adapter.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod._parse_pytest_output


def test_nested_error_then_outer_failed(parse):
    out = "collected 0 items\n\n=== 1 error in 0.19s ===\n\n=== 2 failed in 0.66s ===\n"
    assert parse(out) == (0, 2, 0)


def test_seconds_word(parse):
    assert parse("F\n=== 1 failed in 1.77 seconds ===\n") == (0, 1, 0)


def test_mixed(parse):
    assert parse("=== 1 failed, 79 passed in 2.10s ===") == (79, 1, 0)


def test_warning(parse):
    assert parse("=== 3 passed, 1 warning in 0.02s ===") == (3, 0, 0)


def test_errors_plural(parse):
    assert parse("=== 10 errors in 1.00 seconds ===") == (0, 0, 10)


def test_fallback_no_summary(parse):
    assert parse("2 failed, 1 passed") == (1, 2, 0)


@pytest.mark.parametrize("val", ["", None, "\n\n"])
def test_empty(parse, val):
    assert parse(val) == (0, 0, 0)


def test_pytest_5631_nested_collection_error(parse):
    out = (
        "____ test_nested ____\n"
        "testdir/test_x.py:10: in test_collect\n"
        "    result = testdir.runpytest()\n"
        "----------------------------- Captured stdout call -----------------------------\n"
        "============================= test session starts ==============================\n"
        "collected 0 items / 1 errors\n\n"
        "==================================== ERRORS ====================================\n"
        "_____________ ERROR collecting test_foo.py _____________\n"
        "E   ImportError: No module named foo\n"
        "=========================== 1 error in 0.19s ===========================\n"
        "=========================== short test summary info ============================\n"
        "FAILED testing/python/test_x.py::test_collect\n"
        "=========================== 1 failed in 1.77 seconds ===========================\n"
    )
    assert parse(out) == (0, 1, 0)
