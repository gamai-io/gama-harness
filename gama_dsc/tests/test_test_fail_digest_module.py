"""Offline characterization tests for gama_test_fail_digest and its harness wrapper."""
import re
import types

import gama_harness as g
import gama_test_fail_digest as m


def _ns():
    return types.SimpleNamespace(_re=re)


def _d(out, **kw):
    return m.test_fail_digest(_ns(), out, **kw)


PYTEST_OUT = """\
============ FAILURES ============
____ test_a ____
tests/test_a.py:12: in test_a
E   assert 1 == 2
E   AssertionError
============ short test summary info ============
FAILED tests/test_a.py::test_a - assert 1 == 2
ERROR tests/test_b.py::test_b - ImportError
"""


# ---- out variants ----
def test_none_empty_and_falsy():
    assert _d(None) == ""
    assert _d("") == ""
    assert _d(b"") == ""
    assert _d({}) == ""
    assert _d(0) == ""


def test_bytes_stringified_repr_is_single_line_no_match():
    # str(b"...") yields a repr with no line starting with FAILED
    assert _d(b"FAILED x\n") == ""


def test_dict_stringified_no_match():
    assert _d({"out": "FAILED a"}) == ""


def test_unicode_kept():
    r = _d("FAILED tests/t.py::test_š - ćčž")
    assert r == "PALI TESTOVI (1):\n- FAILED tests/t.py::test_š - ćčž"


def test_no_failures_returns_empty():
    assert _d("===== 3 passed in 0.1s =====") == ""


def test_only_locations_returns_empty():
    assert _d("tests/test_a.py:12: in test_a") == ""


# ---- extraction ----
def test_full_pytest_output():
    r = _d(PYTEST_OUT)
    assert r == (
        "PALI TESTOVI (2):\n"
        "- FAILED tests/test_a.py::test_a - assert 1 == 2\n"
        "- ERROR tests/test_b.py::test_b - ImportError\n"
        "TVRDNJE/TACKE PADA:\n"
        "- E   assert 1 == 2\n"
        "- E   AssertionError\n"
        "LOKACIJE: tests/test_a.py:12"
    )


def test_assertionerror_line_and_two_space_E():
    r = _d("E  boom\nAssertionError: x")
    assert "- E  boom" in r
    assert "- AssertionError: x" in r
    assert r.startswith("TVRDNJE/TACKE PADA:")


def test_multiple_failures_count_and_dedup():
    out = "FAILED a\nFAILED a\nFAILED b\n"
    r = _d(out)
    assert r.startswith("PALI TESTOVI (3):")  # count before dedup
    assert r.count("- FAILED a") == 1
    assert "- FAILED b" in r


def test_assert_limit_six_and_loc_limit_five():
    out = "FAILED x\n" + "\n".join("E   e%d" % i for i in range(10))
    out += "\n" + "\n".join("f%d.py:%d: in t" % (i, i) for i in range(8))
    r = _d(out, limit_chars=10000)
    assert "e5" in r and "e6" not in r
    assert "f4.py:4" in r and "f5.py:5" not in r


def test_loc_dedup_and_whitespace_stripped():
    out = "   FAILED x   \n  a.py:1: e\n  a.py:1: e\n"
    r = _d(out)
    assert "- FAILED x" in r
    assert r.endswith("LOKACIJE: a.py:1")


def test_line_truncation_fail_160_assert_200():
    r = _d("FAILED " + "x" * 500 + "\nE   " + "y" * 500, limit_chars=10000)
    lines = r.splitlines()
    assert len(lines[1]) == 2 + 160
    assert len(lines[3]) == 2 + 200


# ---- limit_chars ----
def test_default_limit_1300():
    r = _d("FAILED " + "a" * 150 + "\n" + "\n".join("FAILED t%d " % i + "z" * 140 for i in range(30)))
    assert len(r) == 1300


def test_custom_limit():
    assert _d(PYTEST_OUT, limit_chars=20) == "PALI TESTOVI (2):\n- "


def test_limit_zero_empty():
    assert _d(PYTEST_OUT, limit_chars=0) == ""


def test_limit_negative_slices_from_end():
    full = _d(PYTEST_OUT, limit_chars=10000)
    assert _d(PYTEST_OUT, limit_chars=-5) == full[:-5]


def test_limit_string_swallowed_returns_empty():
    assert _d(PYTEST_OUT, limit_chars="10") == ""


def test_limit_none_returns_full():
    assert _d(PYTEST_OUT, limit_chars=None) == _d(PYTEST_OUT, limit_chars=10000)


# ---- malformed / result shapes ----
def test_malformed_harness_without_re_raises_attribute_error():
    import pytest
    with pytest.raises(AttributeError):
        m.test_fail_digest(types.SimpleNamespace(), PYTEST_OUT)


def test_re_failure_swallowed():
    class BadRe:
        @staticmethod
        def search(*a, **k):
            raise RuntimeError("x")

    assert m.test_fail_digest(types.SimpleNamespace(_re=BadRe), "FAILED a\na.py:1: x") == ""


def test_garbage_lines():
    assert _d("\x00\x01\n\n   \nE\nERROR") == ""
    assert _d("ERROR x") == "PALI TESTOVI (1):\n- ERROR x"


def test_result_is_str_for_object_out():
    class O:
        def __str__(self):
            return "FAILED obj"

    assert _d(O()) == "PALI TESTOVI (1):\n- FAILED obj"


def test_str_raising_returns_empty():
    class O:
        def __str__(self):
            raise ValueError

    assert _d(O()) == ""


# ---- wrapper ----
def test_wrapper_default_limit_and_namespace(monkeypatch):
    calls = []

    def fake(harness, out, limit_chars=None):
        calls.append((harness, out, limit_chars))
        return "R"

    monkeypatch.setattr(g, "_test_fail_digest_core", fake)
    assert g._test_fail_digest("o") == "R"
    assert calls[0][0] is g
    assert calls[0][1:] == ("o", 1300)


def test_wrapper_keyword_forwarding(monkeypatch):
    calls = []
    monkeypatch.setattr(
        g, "_test_fail_digest_core",
        lambda harness, out, **kw: calls.append((out, kw)) or "ok",
    )
    assert g._test_fail_digest("o", limit_chars=7) == "ok"
    assert g._test_fail_digest("p", 9) == "ok"
    assert calls == [("o", {"limit_chars": 7}), ("p", {"limit_chars": 9})]


def test_wrapper_real_end_to_end():
    assert g._test_fail_digest(PYTEST_OUT) == _d(PYTEST_OUT)
    assert g._test_fail_digest(None) == ""
    assert len(g._test_fail_digest(PYTEST_OUT, limit_chars=10)) == 10
