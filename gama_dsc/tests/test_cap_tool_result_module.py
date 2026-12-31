"""Offline characterization tests for gama_cap_tool_result.cap_tool_result and harness wrapper g._cap_tool_result."""
import json
import os
import sys
import threading
import types

import pytest

import gama_cap_tool_result as mod
import gama_harness as g


def _tm(s, n):
    return s[: n // 2] + "<MID>" + s[-(n // 2):]


def _make_ns(**over):
    ns = types.SimpleNamespace(
        _TRUNC_LOCK=threading.Lock(),
        _TRUNC_STATS={},
        _external_profile=lambda: True,
        _looks_like_raw_json=lambda s: s.lstrip().startswith(("{", "[")),
        _sanitize_tool_result=lambda r: r,
        _truncate_middle=_tm,
        _truncate_middle_enabled=lambda: True,
        json=json,
        os=os,
    )
    for k, v in over.items():
        setattr(ns, k, v)
    return ns


@pytest.fixture(autouse=True)
def _isolate(monkeypatch):
    monkeypatch.delenv("GAMA_TOOL_MAX_OUT", raising=False)
    # Offline: neutralize paging/truncate side modules (import inside function).
    monkeypatch.setitem(sys.modules, "gama_tool_paging", None)
    monkeypatch.setitem(sys.modules, "gama_tool_truncate", None)


def test_small_values_unchanged():
    ns = _make_ns()
    d = {"ok": True, "out": "abc"}
    assert mod.cap_tool_result(ns, d) == {"ok": True, "out": "abc"}
    assert mod.cap_tool_result(ns, "hello") == "hello"
    assert mod.cap_tool_result(ns, [1, 2, 3]) == [1, 2, 3]
    assert mod.cap_tool_result(ns, 5) == 5
    assert mod.cap_tool_result(ns, None) is None


def test_sanitize_called_and_result_used():
    seen = []

    def san(r):
        seen.append(r)
        return "SANITIZED"

    ns = _make_ns(_sanitize_tool_result=san)
    assert mod.cap_tool_result(ns, "orig") == "SANITIZED"
    assert seen == ["orig"]


def test_sanitize_error_propagates():
    def boom(r):
        raise RuntimeError("x")

    with pytest.raises(RuntimeError):
        mod.cap_tool_result(_make_ns(_sanitize_tool_result=boom), "a")


def test_max_chars_zero_or_negative_disables_cap():
    ns = _make_ns()
    big = "x" * 500
    assert mod.cap_tool_result(ns, big, max_chars=0) == big
    assert mod.cap_tool_result(ns, big, max_chars=-5) == big


def test_env_zero_disables(monkeypatch):
    monkeypatch.setenv("GAMA_TOOL_MAX_OUT", "0")
    big = "x" * 300000
    assert mod.cap_tool_result(_make_ns(), big) == big


def test_env_cap_applied_small_uses_middle(monkeypatch):
    monkeypatch.setenv("GAMA_TOOL_MAX_OUT", "100")
    out = mod.cap_tool_result(_make_ns(), "a" * 500)
    assert out == _tm("a" * 500, 100)


def test_env_invalid_and_blank_default_200000(monkeypatch):
    big = "y" * 200001
    for v in ("abc", "  ", ""):
        monkeypatch.setenv("GAMA_TOOL_MAX_OUT", v)
        out = mod.cap_tool_result(_make_ns(), big)
        assert out == _tm(big, 200000)


def test_arg_overrides_env(monkeypatch):
    monkeypatch.setenv("GAMA_TOOL_MAX_OUT", "10")
    assert mod.cap_tool_result(_make_ns(), "z" * 50, max_chars=0) == "z" * 50


def test_invalid_max_chars_falls_back_default():
    s = "q" * 100
    assert mod.cap_tool_result(_make_ns(), s, max_chars="bad") == s


def test_dict_small_cap_middle_and_truncated_flag():
    ns = _make_ns()
    d = {"out": "a" * 200, "err": "b" * 10, "other": "c" * 500}
    r = mod.cap_tool_result(ns, d, max_chars=50)
    assert r["out"] == _tm("a" * 200, 50)
    assert r["err"] == "b" * 10
    assert r["other"] == "c" * 500
    assert r["truncated"] is True


def test_dict_large_cap_middle_enabled():
    ns = _make_ns()
    d = {"stdout": "s" * 6000}
    r = mod.cap_tool_result(ns, d, max_chars=5000)
    assert r["stdout"] == _tm("s" * 6000, 5000)
    assert r["truncated"] is True


def test_dict_middle_disabled_head_marker():
    ns = _make_ns(_truncate_middle_enabled=lambda: False)
    d = {"text": "t" * 5100}
    r = mod.cap_tool_result(ns, d, max_chars=5000)
    assert r["text"] == "t" * 5000 + "\n... [TRUNCATED 100 chars]"
    assert r["truncated"] is True


def test_dict_small_cap_middle_disabled_head_marker():
    ns = _make_ns(_truncate_middle_enabled=lambda: False)
    r = mod.cap_tool_result(ns, {"content": "k" * 60}, max_chars=50)
    assert r["content"] == "k" * 50 + "\n... [TRUNCATED 10 chars]"


def test_string_plain_middle():
    r = mod.cap_tool_result(_make_ns(), "p" * 300, max_chars=100)
    assert r == _tm("p" * 300, 100)


def test_string_raw_json_small_cap_head_marker():
    s = '{"a": "' + "x" * 300 + '"}'
    r = mod.cap_tool_result(_make_ns(), s, max_chars=100)
    assert r == s[:100] + "\n... [TRUNCATED %d chars]" % (len(s) - 100)


def test_string_raw_json_large_cap_head_marker():
    s = "[" + "1," * 4000 + "1]"
    r = mod.cap_tool_result(_make_ns(), s, max_chars=5000)
    assert r == s[:5000] + "\n... [TRUNCATED %d chars]" % (len(s) - 5000)


def test_string_large_cap_middle_vs_disabled():
    s = "w" * 6000
    assert mod.cap_tool_result(_make_ns(), s, max_chars=5000) == _tm(s, 5000)
    ns = _make_ns(_truncate_middle_enabled=lambda: False)
    assert mod.cap_tool_result(ns, s, max_chars=5000) == s[:5000] + "\n... [TRUNCATED 1000 chars]"


def test_string_at_cap_unchanged():
    s = "e" * 100
    assert mod.cap_tool_result(_make_ns(), s, max_chars=100) == s


def test_list_oversized_returns_items_dict():
    res = [{"i": i, "pad": "p" * 50} for i in range(1000)]
    r = mod.cap_tool_result(_make_ns(), res, max_chars=5000)
    assert r["ok"] is True and r["truncated"] is True and r["total"] == 1000
    assert 50 <= len(r["items"]) < 1000
    assert r["items"] == res[: len(r["items"])]


def test_list_min_items_floor():
    res = [{"pad": "p" * 1000} for _ in range(100)]
    r = mod.cap_tool_result(_make_ns(), res, max_chars=2000)
    assert len(r["items"]) == 50


def test_list_under_cap_unchanged_and_unserializable_default_str():
    res = [object()]
    assert mod.cap_tool_result(_make_ns(), res, max_chars=5000) is res


def test_list_json_error_treated_empty_blob():
    class J:
        @staticmethod
        def dumps(*a, **k):
            raise ValueError("no")

    res = [1] * 100
    assert mod.cap_tool_result(_make_ns(json=J), res, max_chars=5000) is res


def test_external_profile_skips_paging(monkeypatch):
    called = []
    fake = types.SimpleNamespace(page_result=lambda r: called.append(r) or ("PAGED", {"strategy": "paged"}))
    monkeypatch.setitem(sys.modules, "gama_tool_paging", fake)
    s = "m" * 6000
    r = mod.cap_tool_result(_make_ns(_external_profile=lambda: True), s, max_chars=5000)
    assert called == []
    assert r == _tm(s, 5000)


def test_non_external_uses_paged_result(monkeypatch):
    fake = types.SimpleNamespace(page_result=lambda r: ("PAGED", {"strategy": "paged"}))
    monkeypatch.setitem(sys.modules, "gama_tool_paging", fake)
    r = mod.cap_tool_result(_make_ns(_external_profile=lambda: False), "m" * 6000, max_chars=5000)
    assert r == "PAGED"


def test_non_external_non_paged_strategy_ignored(monkeypatch):
    fake = types.SimpleNamespace(page_result=lambda r: ("PAGED", {"strategy": "none"}))
    monkeypatch.setitem(sys.modules, "gama_tool_paging", fake)
    s = "m" * 6000
    r = mod.cap_tool_result(_make_ns(_external_profile=lambda: False), s, max_chars=5000)
    assert r == _tm(s, 5000)


def test_paging_exception_swallowed(monkeypatch):
    def bad(r):
        raise RuntimeError("x")

    monkeypatch.setitem(sys.modules, "gama_tool_paging", types.SimpleNamespace(page_result=bad))
    s = "m" * 6000
    assert mod.cap_tool_result(_make_ns(_external_profile=lambda: False), s, max_chars=5000) == _tm(s, 5000)


def test_truncate_module_stats_updated(monkeypatch):
    fake = types.SimpleNamespace(
        truncate_result=lambda r: ("SHORT", {"bytes_before": 100, "bytes_after": 10, "saved_bytes": 90, "tokens_saved_est": 22})
    )
    monkeypatch.setitem(sys.modules, "gama_tool_truncate", fake)
    ns = _make_ns()
    r = mod.cap_tool_result(ns, "n" * 6000, max_chars=5000)
    assert r == "SHORT"
    assert ns._TRUNC_STATS == {"calls": 1, "bytes_saved": 90, "tokens_saved_est": 22}
    mod.cap_tool_result(ns, "n" * 6000, max_chars=5000)
    assert ns._TRUNC_STATS == {"calls": 2, "bytes_saved": 180, "tokens_saved_est": 44}


def test_truncate_module_no_gain_keeps_result(monkeypatch):
    fake = types.SimpleNamespace(truncate_result=lambda r: ("SHORT", {"bytes_before": 10, "bytes_after": 10}))
    monkeypatch.setitem(sys.modules, "gama_tool_truncate", fake)
    ns = _make_ns()
    s = "n" * 6000
    assert mod.cap_tool_result(ns, s, max_chars=5000) == _tm(s, 5000)
    assert ns._TRUNC_STATS == {}


def test_truncate_module_exception_swallowed(monkeypatch):
    def bad(r):
        raise RuntimeError("x")

    monkeypatch.setitem(sys.modules, "gama_tool_truncate", types.SimpleNamespace(truncate_result=bad))
    s = "n" * 6000
    assert mod.cap_tool_result(_make_ns(), s, max_chars=5000) == _tm(s, 5000)


def test_stats_lock_error_swallowed(monkeypatch):
    fake = types.SimpleNamespace(truncate_result=lambda r: ("SHORT", {"bytes_before": 9, "bytes_after": 1}))
    monkeypatch.setitem(sys.modules, "gama_tool_truncate", fake)
    ns = _make_ns(_TRUNC_LOCK=object())  # no context manager protocol
    assert mod.cap_tool_result(ns, "n" * 6000, max_chars=5000) == "SHORT"


def test_stats_lock_held_during_update(monkeypatch):
    fake = types.SimpleNamespace(truncate_result=lambda r: ("S", {"bytes_before": 9, "bytes_after": 1}))
    monkeypatch.setitem(sys.modules, "gama_tool_truncate", fake)
    events = []

    class L:
        def __enter__(self):
            events.append("enter")

        def __exit__(self, *a):
            events.append("exit")

    ns = _make_ns(_TRUNC_LOCK=L())
    mod.cap_tool_result(ns, "n" * 6000, max_chars=5000)
    assert events == ["enter", "exit"]
    assert ns._TRUNC_STATS["calls"] == 1


def test_wrapper_forwards_max_chars(monkeypatch):
    calls = []

    def fake(h, res, max_chars=None):
        calls.append((h, res, max_chars))
        return "R"

    monkeypatch.setattr(g, "_cap_tool_result_core", fake)
    assert g._cap_tool_result("x", max_chars=7) == "R"
    assert g._cap_tool_result("y") == "R"
    assert calls[0] == (sys.modules[g.__name__], "x", 7)
    assert calls[1][2] is None


def test_wrapper_live_small_and_zero():
    d = {"ok": True, "out": "hi"}
    assert g._cap_tool_result(dict(d)) == d
    big = "x" * 300
    assert g._cap_tool_result(big, max_chars=0) == big
