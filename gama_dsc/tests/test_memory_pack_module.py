"""Offline characterization tests for gama_memory_pack.memory_pack_build_inner and harness wrapper."""
import json
import os
import re
import sys
import threading
import time
import types

import pytest

import gama_memory_pack as mp
import gama_harness as g


@pytest.fixture(autouse=True)
def _isolate_memory_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))

QUERY = "kakva je cijena artikla XYZ12345 danas"


class _GMem:
    def __init__(self, result=None, exc=None):
        self.result, self.exc, self.calls = result, exc, []

    def recall(self, text, n):
        self.calls.append((text, n))
        if self.exc:
            raise self.exc
        return self.result


class _SM:
    def __init__(self, result=None, exc=None):
        self.result, self.exc, self.calls = result, exc, []

    def mem_recall(self, text, n):
        self.calls.append((text, n))
        if self.exc:
            raise self.exc
        return self.result


def _ns(**kw):
    ns = types.SimpleNamespace(
        SM=None,
        _GMEM=None,
        _PACK_CACHE={},
        _PACK_INFLIGHT=set(),
        _PACK_LOCK=threading.Lock(),
        _PACK_TTL=60,
        _brain_recall=lambda t, n: "",
        _claude_mem_recall=lambda t, n: "",
        _filter_scope_text=lambda t, sid: t,
        _line_scope=lambda x: "global",
        _mem_fuzzy=lambda t, n: "",
        _mem_pack_sanitize=lambda s: s,
        _safe_sid=lambda s: "S-%s" % s,
        _scope_visible=lambda sc, sid: True,
        _session_lines=lambda sid, n: [],
        _x5_on=lambda: False,
        json=json, os=os, re=re, time=time,
    )
    for k, v in kw.items():
        setattr(ns, k, v)
    return ns


def _run(ns, text=QUERY, pk="k1", sid=None):
    ns._PACK_INFLIGHT.add(pk)
    return mp.memory_pack_build_inner(ns, text, pk, sid=sid)


HDR = "SJETI SE (nasa zajednicka memorija"


def test_trivial_text_caches_empty_and_clears_inflight():
    ns = _ns(_mem_fuzzy=lambda t, n: pytest_fail())
    assert _run(ns, text="daj molim list") == ""
    assert ns._PACK_CACHE["k1"][1] == ""
    assert "k1" not in ns._PACK_INFLIGHT


def pytest_fail():
    raise AssertionError("should not be called")


def test_none_text_is_trivial():
    ns = _ns()
    assert _run(ns, text=None) == ""
    assert "k1" in ns._PACK_CACHE


def test_recall_keyword_allows_short_text():
    ns = _ns(_mem_fuzzy=lambda t, n: "hit")
    out = _run(ns, text="pdv?")
    assert out.startswith(HDR) and "nasa memorija (tolerantno):\nhit" in out


def test_fuzzy_part_and_cache_write():
    calls = []
    ns = _ns(_mem_fuzzy=lambda t, n: calls.append((t, n)) or "fz")
    t0 = time.time()
    out = _run(ns)
    assert calls == [(QUERY, 5)]
    assert out.endswith("nasa memorija (tolerantno):\nfz")
    ts, val = ns._PACK_CACHE["k1"]
    assert val == out and ts >= t0
    assert "k1" not in ns._PACK_INFLIGHT


def test_no_parts_but_ok_caches_empty():
    ns = _ns()
    assert _run(ns) == ""
    assert ns._PACK_CACHE["k1"][1] == ""


def test_all_recalls_fail_no_cache():
    def boom(*a):
        raise RuntimeError("x")
    ns = _ns(_mem_fuzzy=boom, _claude_mem_recall=boom, _brain_recall=boom)
    assert _run(ns) == ""
    assert "k1" not in ns._PACK_CACHE
    assert "k1" not in ns._PACK_INFLIGHT


def test_gmem_lines_formatting_and_limit():
    rows = [{"source": "brain", "text": "A" * 400}] + [{"source": "s%d" % i, "text": "t%d" % i} for i in range(8)]
    rows.append("plain")
    gm = _GMem(rows)
    ns = _ns(_GMEM=gm)
    out = _run(ns)
    assert gm.calls == [(QUERY, 6)]
    lines = out.splitlines()
    assert lines[1] == "- [brain] " + "A" * 300
    body = [l for l in lines if l.startswith("- [")]
    assert len(body) == 6
    # gmem parts present -> no fallback recalls
    assert "claude-mem:" not in out and "memory:" not in out


def test_gmem_non_dict_row_and_empty_text_skipped():
    ns = _ns(_GMEM=_GMem([{"source": "a", "text": ""}, "raw"]))
    out = _run(ns)
    assert "- [?] raw" in out and "[a]" not in out


def test_gmem_none_falls_back_to_claude_and_brain():
    cm, br = [], []
    ns = _ns(_GMEM=_GMem(None),
             _claude_mem_recall=lambda t, n: cm.append(n) or "CM",
             _brain_recall=lambda t, n: br.append(n) or "BR")
    out = _run(ns)
    assert cm == [4] and br == [5]
    assert "claude-mem:\nCM" in out and "memory:\nBR" in out
    assert out.index("claude-mem:") < out.index("memory:")


def test_gmem_error_falls_back():
    ns = _ns(_GMEM=_GMem(exc=RuntimeError("x")), _brain_recall=lambda t, n: "BR")
    out = _run(ns)
    assert "memory:\nBR" in out


def test_fallback_skipped_when_fuzzy_present():
    ns = _ns(_mem_fuzzy=lambda t, n: "fz", _brain_recall=lambda t, n: pytest_fail())
    assert "memory:\n" not in _run(ns).replace("nasa memorija (tolerantno):\n", "")


def test_scope_filter_applied_only_when_x5_on():
    seen = []
    flt = lambda t, sid: seen.append((t, sid)) or t.replace("secret", "")
    ns = _ns(_mem_fuzzy=lambda t, n: "a secret b", _filter_scope_text=flt)
    assert "a secret b" in _run(ns, sid="s1")
    assert seen == []
    ns = _ns(_mem_fuzzy=lambda t, n: "a secret b", _filter_scope_text=flt, _x5_on=lambda: True)
    out = _run(ns, sid="s1")
    assert "a  b" in out and "secret" not in out
    assert seen[0] == ("a secret b", "s1")


def test_scope_filter_empties_fuzzy_and_gmem():
    ns = _ns(_x5_on=lambda: True, _filter_scope_text=lambda t, s: "",
             _mem_fuzzy=lambda t, n: "x", _GMEM=_GMem([{"source": "a", "text": "t"}]))
    assert _run(ns) == ""
    assert ns._PACK_CACHE["k1"][1] == ""


def test_transakcije_lines(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    d = tmp_path / ".agents" / "memory" / "transakcije"
    d.mkdir(parents=True)
    lines = ["- l%d" % i for i in range(8)] + ["", "  "]
    (d / (time.strftime("%Y-%m-%d") + ".md")).write_text("\n".join(lines), encoding="utf-8")
    out = _run(_ns())
    assert "danasnje lekcije:\n- l2\n- l3\n- l4\n- l5\n- l6\n- l7" in out
    assert "l1" not in out


def test_transakcije_scope_filter(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    d = tmp_path / ".agents" / "memory" / "transakcije"
    d.mkdir(parents=True)
    (d / (time.strftime("%Y-%m-%d") + ".md")).write_text("keep\ndrop\n", encoding="utf-8")
    ns = _ns(_x5_on=lambda: True, _line_scope=lambda x: x,
             _scope_visible=lambda sc, sid: sc == "keep" and sid == "s9")
    out = _run(ns, sid="s9")
    assert "- keep" in out and "drop" not in out


def test_session_lines_only_when_x5(monkeypatch):
    calls = []
    sl = lambda sid, n: calls.append((sid, n)) or ["- own1", "own2"]
    assert _run(_ns(_session_lines=sl), sid="a") == ""
    assert calls == []
    out = _run(_ns(_session_lines=sl, _x5_on=lambda: True), sid="a")
    assert calls == [("a", 6)]
    assert "vlastita sesija (S-a):\n- own1\n- own2" in out


def test_sm_mem_recall_string_and_json_and_truncate():
    sm = _SM("R" * 900)
    out = _run(_ns(SM=sm))
    assert sm.calls == [(QUERY, 3)]
    assert out.endswith("CBR/mem:\n" + "R" * 800)
    out = _run(_ns(SM=_SM({"k": "č"})))
    assert 'CBR/mem:\n{"k": "č"}' in out


def test_sm_without_method_or_error_or_empty():
    assert _run(_ns(SM=object())) == ""
    assert _run(_ns(SM=_SM(exc=RuntimeError("x")))) == ""
    assert _run(_ns(SM=_SM(""))) == ""


def test_sm_scope_filtered():
    ns = _ns(SM=_SM("abc"), _x5_on=lambda: True, _filter_scope_text=lambda t, s: "")
    assert _run(ns) == ""


def test_sanitize_wraps_full_text():
    got = []
    ns = _ns(_mem_fuzzy=lambda t, n: "fz", _mem_pack_sanitize=lambda s: got.append(s) or "SAN")
    assert _run(ns) == "SAN"
    assert got[0].startswith(HDR) and got[0].endswith("fz")
    assert ns._PACK_CACHE["k1"][1] == "SAN"


def test_part_order():
    ns = _ns(_mem_fuzzy=lambda t, n: "FZ", _GMEM=_GMem([{"source": "s", "text": "G"}]),
             SM=_SM("CB"), _x5_on=lambda: True, _session_lines=lambda s, n: ["me"])
    out = _run(ns, sid="q")
    idx = [out.index(m) for m in ("nasa memorija", "- [s] G", "vlastita sesija", "CBR/mem:")]
    assert idx == sorted(idx)


def test_cache_cap_prunes_to_512_evicting_expired_first():
    ns = _ns(_mem_fuzzy=lambda t, n: "fz", _PACK_TTL=60)
    now = time.time()
    for i in range(600):
        ns._PACK_CACHE["old%d" % i] = (now - 1000, "x")
    _run(ns)
    assert len(ns._PACK_CACHE) <= 512
    assert "k1" in ns._PACK_CACHE


def test_cache_cap_fifo_when_none_expired():
    ns = _ns(_mem_fuzzy=lambda t, n: "fz", _PACK_TTL=10 ** 9)
    now = time.time()
    for i in range(520):
        ns._PACK_CACHE["f%d" % i] = (now, "x")
    _run(ns)
    assert len(ns._PACK_CACHE) == 512
    assert "f0" not in ns._PACK_CACHE and "k1" in ns._PACK_CACHE


def test_inflight_discard_other_keys_untouched():
    ns = _ns()
    ns._PACK_INFLIGHT.add("other")
    _run(ns)
    assert ns._PACK_INFLIGHT == {"other"}


def test_inflight_discard_error_swallowed():
    class BadLock:
        def __enter__(self):
            raise RuntimeError("x")

        def __exit__(self, *a):
            return False
    ns = _ns(_mem_fuzzy=lambda t, n: "fz", _PACK_LOCK=BadLock())
    assert _run(ns).startswith(HDR)


def test_sid_forwarded_to_fuzzy_filter():
    seen = []
    ns = _ns(_x5_on=lambda: True, _mem_fuzzy=lambda t, n: "fz",
             _filter_scope_text=lambda t, sid: seen.append(sid) or t)
    _run(ns, sid="sidZ")
    assert seen == ["sidZ"]


def test_wrapper_forwards_harness_and_sid(monkeypatch):
    calls = []

    def fake(h, text, pk, sid=None):
        calls.append((h, text, pk, sid))
        return "ret"
    monkeypatch.setattr(g, "_memory_pack_build_inner_core", fake)
    assert g._memory_pack_build_inner("t", "pk", "sidW") == "ret"
    assert calls == [(sys.modules[g.__name__], "t", "pk", "sidW")]
    assert g._memory_pack_build_inner("t2", "pk2") == "ret"
    assert calls[-1][3] is None


def test_outer_build_swallows_errors_and_clears_inflight(monkeypatch):
    def fake(h, text, pk, sid=None):
        raise RuntimeError("boom")
    monkeypatch.setattr(g, "_memory_pack_build_inner_core", fake)
    g._PACK_INFLIGHT.add("tmp-pk-x")
    assert g._memory_pack_build("t", "tmp-pk-x", "s") == ""
    assert "tmp-pk-x" not in g._PACK_INFLIGHT
