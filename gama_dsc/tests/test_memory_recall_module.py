"""Offline characterization tests for gama_memory_recall and the harness wrappers."""
import datetime
import os
import re
import time
import types

import pytest

import gama_memory_recall as mr
import gama_harness as g


class _Resp:
    def __init__(self, data):
        self._d = data

    def json(self):
        return self._d


class _Req:
    def __init__(self, responses=None, exc=None):
        self.responses = list(responses or [])
        self.exc = exc
        self.calls = []

    def get(self, url, headers=None, params=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "params": params, "timeout": timeout})
        if self.exc is not None:
            raise self.exc
        return _Resp(self.responses.pop(0) if self.responses else {})


def _fold(s):
    return s


def _ns(tmp_path=None, **kw):
    logs = []
    h = types.SimpleNamespace(
        _BRAIN_CACHE={},
        _BRAIN_TOOL_DOWN={"until": 0.0},
        _brain_hdr=lambda: {"X": "1"},
        _brain_local_tool_fallback=lambda q, k: {"count": 0},
        _brain_url=lambda: "http://brain",
        _external_profile=lambda: False,
        _folda=_fold,
        _is_synth=lambda t: t.startswith("SYNTH"),
        _mem_drop_line=lambda t: t.startswith("DROP"),
        _mem_fuzzy=lambda q, n: "",
        _mem_scope=lambda: (True, "u1", "own"),
        _re=re, re=re, os=os, time=time,
        requests=_Req(),
        log=lambda m, *a, **k: logs.append(m),
        _GAMA_AGENTS_DIR=str(tmp_path) if tmp_path else "/nonexistent",
        _MEMGREP_CACHE={},
        _code_like=lambda q: False,
        _line_scope=lambda line: "own",
        _safe_sid=lambda s: str(s),
        _scope_visible=lambda sc, sid: True,
        _x5_on=lambda: False,
    )
    h._logs = logs
    for k, v in kw.items():
        setattr(h, k, v)
    return h


@pytest.fixture
def home(tmp_path, monkeypatch):
    hd = tmp_path / "home"
    (hd / ".agents" / "memory" / "gama").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(hd))
    return hd


# ---------------- brain_recall ----------------

def test_external_profile_returns_empty():
    h = _ns(_external_profile=lambda: True)
    assert mr.brain_recall(h, "zebra") == ""
    assert h.requests.calls == []


def test_requests_none_or_empty_q(home):
    h = _ns(requests=None)
    assert mr.brain_recall(h, "zebra") == ""
    h = _ns()
    assert mr.brain_recall(h, "") == ""
    assert h.requests.calls == []


def test_http_hit_and_params_own(home):
    h = _ns(requests=_Req([{"hits": [{"text": "zebra note here"}]}]))
    out = mr.brain_recall(h, "zebra", k=2)
    assert out == "- zebra note here"
    c = h.requests.calls[0]
    assert c["url"] == "http://brain/search"
    assert c["params"] == {"q": "zebra", "k": 2}
    assert c["headers"] == {"X": "1"}
    assert c["timeout"] == 2.5


def test_timeout_env(home, monkeypatch):
    monkeypatch.setenv("GAMA_BRAIN_TIMEOUT", "1.25")
    h = _ns(requests=_Req([{"hits": []}]))
    mr.brain_recall(h, "zebra")
    assert h.requests.calls[0]["timeout"] == 1.25


def test_http_timeout_marks_down_and_local_fallback(home):
    h = _ns(requests=_Req(exc=RuntimeError("Read timeout")),
            _brain_local_tool_fallback=lambda q, k: {"count": 1, "text": "LOCAL"})
    before = time.time()
    assert mr.brain_recall(h, "zebra") == "LOCAL"
    assert h._BRAIN_TOOL_DOWN["until"] >= before + 14
    assert any("timeout" in m for m in h._logs)
    # now tool is down: no HTTP call is made
    h.requests = _Req([{"hits": [{"text": "zebra x"}]}])
    assert mr.brain_recall(h, "zebra") == "LOCAL"
    assert h.requests.calls == []


def test_http_error_logs_greska_and_empty_fallback(home):
    h = _ns(requests=_Req(exc=ConnectionError("refused")))
    assert mr.brain_recall(h, "zebra") == ""
    assert any("greska" in m for m in h._logs)


def test_local_fallback_exception_and_zero_count(home):
    def boom(q, k):
        raise RuntimeError("x")
    h = _ns(requests=_Req(exc=ConnectionError("x")), _brain_local_tool_fallback=boom)
    assert mr.brain_recall(h, "zebra") == ""
    h = _ns(_BRAIN_TOOL_DOWN={"until": time.time() + 100},
            _brain_local_tool_fallback=lambda q, k: {"count": 0, "text": "no"})
    assert mr.brain_recall(h, "zebra") == ""


def test_json_failure_returns_empty(home):
    class Bad:
        def json(self):
            raise ValueError("bad")
    req = _Req()
    req.get = lambda *a, **k: Bad()
    h = _ns(requests=req)
    assert mr.brain_recall(h, "zebra") == ""


def test_cache_hit_and_miss(home):
    h = _ns()
    ck = "b|zebra|4"
    h._BRAIN_CACHE[ck] = (time.time(), "CACHED")
    assert mr.brain_recall(h, "Zebra") == "CACHED"
    assert h.requests.calls == []
    # expired -> miss
    h._BRAIN_CACHE[ck] = (time.time() - 1000, "OLD")
    h.requests = _Req([{"hits": [{"text": "zebra fresh"}]}])
    assert mr.brain_recall(h, "zebra") == "- zebra fresh"
    # different k -> different key
    h._BRAIN_CACHE["b|zebra|4"] = (time.time(), "CACHED")
    h.requests = _Req([{"hits": [{"text": "zebra k5"}]}])
    assert mr.brain_recall(h, "zebra", k=5) == "- zebra k5"


def test_synth_and_drop_filtered(home):
    hits = [{"text": "SYNTH zebra"}, {"text": "DROP zebra"}, {"text": "  "},
            {"text": "zebra keep"}]
    h = _ns(requests=_Req([{"hits": hits}]))
    assert mr.brain_recall(h, "zebra", k=10) == "- zebra keep"


def test_token_threshold_filters_hits(home):
    hits = [{"text": "unrelated stuff"}, {"text": "zebra and giraffe"}]
    h = _ns(requests=_Req([{"hits": hits}]))
    assert mr.brain_recall(h, "zebra giraffe", k=5) == "- zebra and giraffe"


def test_stopword_tokens_ignored_and_truncation(home):
    long = "zebra " + "x" * 600
    h = _ns(requests=_Req([{"hits": [{"text": long}]}]))
    out = mr.brain_recall(h, "the zebra", k=3)
    assert out == "- " + long[:400]


def test_k_limits_hits(home):
    hits = [{"text": "zebra %d" % i} for i in range(5)]
    h = _ns(requests=_Req([{"hits": hits}]))
    out = mr.brain_recall(h, "zebra", k=2)
    assert out.splitlines() == ["- zebra 0", "- zebra 1"]


def test_non_owner_scope_params_and_private_filter(home):
    hits = [{"text": "zebra pub", "scope": "x", "ref": "/other"},
            {"text": "zebra mine", "ref": "/private/user/u9/a.md"}]
    h = _ns(_mem_scope=lambda: (False, "u9", "user"), requests=_Req([{"hits": hits}]))
    out = mr.brain_recall(h, "zebra", k=5)
    assert out == "- zebra mine"
    assert h.requests.calls[0]["params"] == {"q": "zebra", "k": 5, "scope": "user", "user_id": "u9"}


def test_non_owner_global_fallback_and_retry(home):
    hits2 = [{"text": "zebra glob", "acl_scope": "global"}, {"text": "zebra priv", "ref": "/zzz"}]
    h = _ns(_mem_scope=lambda: (False, "u9", "user"),
            requests=_Req([{"hits": []}, {"hits": hits2}]))
    out = mr.brain_recall(h, "zebra", k=5)
    assert out == "- zebra glob"
    assert len(h.requests.calls) == 2
    assert "scope" not in h.requests.calls[1]["params"]


def test_global_retry_exception_swallowed(home):
    class R(_Req):
        def get(self, *a, **k):
            self.calls.append(1)
            if len(self.calls) == 1:
                return _Resp({"hits": []})
            raise RuntimeError("boom")
    h = _ns(_mem_scope=lambda: (False, "u9", "user"), requests=R())
    assert mr.brain_recall(h, "zebra") == ""


def test_local_files_owner_scan(home):
    d = home / ".agents" / "memory" / "gama"
    (d / "zebra-notes.md").write_text(
        "---\ntags: zebra\n---\n# zebra title\nzebra short\n"
        "zebra long line number 42 here\nSYNTH zebra synthetic line\n")
    (d / "other.md").write_text("zebra second file line ok\n")
    h = _ns(requests=_Req([{"hits": []}]))
    out = mr.brain_recall(h, "zebra", k=4)
    lines = out.splitlines()
    assert lines[0] == "- [fajl zebra-notes.md] zebra long line number 42 here"
    assert "- [fajl other.md] zebra second file line ok" in lines


def test_local_files_non_owner_private_dir(home):
    d = home / ".agents" / "memory" / "private" / "user" / "u9"
    d.mkdir(parents=True)
    (d / "me.md").write_text("zebra private line content\n")
    h = _ns(_mem_scope=lambda: (False, "u9", "user"), requests=_Req([{"hits": []}, {"hits": []}]))
    out = mr.brain_recall(h, "zebra")
    assert out == "- [fajl me.md] zebra private line content"


def test_large_file_skipped(home):
    d = home / ".agents" / "memory" / "gama"
    (d / "big.md").write_text("zebra " + "y" * 800_001)
    h = _ns(requests=_Req([{"hits": []}]))
    assert mr.brain_recall(h, "zebra") == ""


def test_fuzzy_fallback_filtered_by_tokens(home):
    h = _ns(requests=_Req([{"hits": []}]),
            _mem_fuzzy=lambda q, n: "zebra line\nnothing here\nanother zebra")
    assert mr.brain_recall(h, "zebra") == "zebra line\nanother zebra"


def test_fuzzy_without_tokens_passthrough_and_error(home):
    h = _ns(requests=_Req([{"hits": []}]), _mem_fuzzy=lambda q, n: "FZ")
    assert mr.brain_recall(h, "ab") == "FZ"  # no tokens >=3 chars
    def boom(q, n):
        raise RuntimeError("x")
    h = _ns(requests=_Req([{"hits": []}]), _mem_fuzzy=boom)
    assert mr.brain_recall(h, "zebra") == ""


def test_fuzzy_not_used_when_out_present(home):
    called = []
    h = _ns(requests=_Req([{"hits": [{"text": "zebra a"}]}]),
            _mem_fuzzy=lambda q, n: called.append(1) or "FZ")
    assert mr.brain_recall(h, "zebra") == "- zebra a"
    assert called == []


# ---------------- fresh_mem_grep ----------------

def _mem(tmp_path, sub, name, text, age=0):
    d = tmp_path / "memory" / sub
    d.mkdir(parents=True, exist_ok=True)
    p = d / name
    p.write_text(text)
    if age:
        t = time.time() - age
        os.utime(p, (t, t))
    return p


def test_grep_external_and_no_tokens(tmp_path):
    assert mr.fresh_mem_grep(_ns(tmp_path, _external_profile=lambda: True), "zebracorn") == ""
    assert mr.fresh_mem_grep(_ns(tmp_path), "") == ""
    assert mr.fresh_mem_grep(_ns(tmp_path), "give list the") == ""  # generic only


def test_grep_basic_files(tmp_path):
    _mem(tmp_path, "gama", "a.md", "first\nzebracorn is here\nlast\n")
    out = mr.fresh_mem_grep(_ns(tmp_path), "zebracorn")
    assert out == "a.md:2: zebracorn is here"


def test_grep_limit_and_dedup(tmp_path):
    _mem(tmp_path, "gama", "a.md", "zebracorn 1\nzebracorn 2\nzebracorn 1\nzebracorn 3\n")
    out = mr.fresh_mem_grep(_ns(tmp_path), "zebracorn", limit=2)
    assert out.splitlines() == ["a.md:1: zebracorn 1", "a.md:2: zebracorn 2"]
    out = mr.fresh_mem_grep(_ns(tmp_path), "zebracorn", limit=10)
    assert len(out.splitlines()) == 3  # duplicate removed


def test_grep_old_and_big_files_skipped(tmp_path):
    _mem(tmp_path, "gama", "old.md", "zebracorn old\n", age=8 * 86400)
    _mem(tmp_path, "gama", "big.md", "zebracorn big\n" + "x" * 300_001)
    _mem(tmp_path, "gama", "ok.md", "zebracorn ok\n")
    out = mr.fresh_mem_grep(_ns(tmp_path), "zebracorn", limit=10)
    assert out == "ok.md:1: zebracorn ok"


def test_grep_other_dirs(tmp_path):
    _mem(tmp_path, "transakcije", "t.md", "zebracorn tx\n")
    _mem(tmp_path, "transactions", "x.md", "zebracorn en\n")
    out = mr.fresh_mem_grep(_ns(tmp_path), "zebracorn", limit=10, tail=False)
    assert set(out.splitlines()) == {"t.md:1: zebracorn tx", "x.md:1: zebracorn en"}


def test_grep_non_owner_scope_root_and_no_tail(tmp_path):
    _mem(tmp_path, "gama", "a.md", "zebracorn global\n")
    _mem(tmp_path, "private/user/u7/gama", "p.md", "zebracorn mine\n")
    today = datetime.date.today().isoformat()
    _mem(tmp_path, "transakcije", today + ".md", "[GAMA-MEM] zebracorn tail\n")
    h = _ns(tmp_path, _mem_scope=lambda: (False, "u7", "user"))
    out = mr.fresh_mem_grep(h, "zebracorn", limit=10, tail=True)
    assert out == "p.md:1: zebracorn mine"


def test_grep_tail(tmp_path):
    today = datetime.date.today().isoformat()
    _mem(tmp_path, "transakcije", today + ".md",
         "noise zebracorn\n[GAMA-MEM] zebracorn one\nmemory_write zebracorn two\n[GAMA-MEM] other\n")
    out = mr.fresh_mem_grep(_ns(tmp_path), "zebracorn", limit=2, tail=True)
    assert out.splitlines() == [
        "transakcije/%s.md: memory_write zebracorn two" % today,
        "transakcije/%s.md: [GAMA-MEM] zebracorn one" % today,
    ]
    # tail=False falls through to file scan (no tail prefix)
    out = mr.fresh_mem_grep(_ns(tmp_path), "zebracorn", limit=1, tail=False)
    assert out == "%s.md:1: noise zebracorn" % today


def test_grep_tail_limit_then_files_dedup(tmp_path):
    today = datetime.date.today().isoformat()
    _mem(tmp_path, "transakcije", today + ".md", "[GAMA-MEM] zebracorn one\n")
    out = mr.fresh_mem_grep(_ns(tmp_path), "zebracorn", limit=5, tail=True)
    # same text already emitted by tail is not repeated by the file scan
    assert out.splitlines() == ["transakcije/%s.md: [GAMA-MEM] zebracorn one" % today]


def test_grep_scope_visibility_filter(tmp_path):
    _mem(tmp_path, "gama", "a.md", "zebracorn mine\nzebracorn theirs\n")
    h = _ns(tmp_path, _line_scope=lambda line: "theirs" if "theirs" in line else "mine",
            _scope_visible=lambda sc, sid: sc == "mine" and sid == "S1")
    assert mr.fresh_mem_grep(h, "zebracorn", limit=10, sid="S1") == "a.md:1: zebracorn mine"


def test_grep_scope_visible_exception_keeps_line(tmp_path):
    _mem(tmp_path, "gama", "a.md", "zebracorn mine\n")
    def boom(sc, sid):
        raise RuntimeError("x")
    h = _ns(tmp_path, _scope_visible=boom)
    assert mr.fresh_mem_grep(h, "zebracorn") == "a.md:1: zebracorn mine"


def test_grep_sid_x5_session_file(tmp_path):
    _mem(tmp_path, "sessions", "S1.md", "zebracorn session\n")
    # x5 off: sessions dir not scanned
    assert mr.fresh_mem_grep(_ns(tmp_path), "zebracorn", sid="S1") == ""
    # x5 on, sid given
    out = mr.fresh_mem_grep(_ns(tmp_path, _x5_on=lambda: True), "zebracorn", sid="S1")
    assert out == "S1.md:1: zebracorn session"
    # x5 on, no sid
    assert mr.fresh_mem_grep(_ns(tmp_path, _x5_on=lambda: True), "zebracorn") == ""


def test_grep_x5_safe_sid_error_ignored(tmp_path):
    _mem(tmp_path, "gama", "a.md", "zebracorn ok\n")
    def boom(s):
        raise ValueError("bad")
    h = _ns(tmp_path, _x5_on=lambda: True, _safe_sid=boom)
    assert mr.fresh_mem_grep(h, "zebracorn", sid="S1") == "a.md:1: zebracorn ok"


def test_grep_files_cache(tmp_path):
    p = _mem(tmp_path, "gama", "a.md", "zebracorn 1\n")
    h = _ns(tmp_path)
    assert mr.fresh_mem_grep(h, "zebracorn") == "a.md:1: zebracorn 1"
    assert len(h._MEMGREP_CACHE) == 1
    _mem(tmp_path, "gama", "b.md", "zebracorn 2\n")  # not in cached list
    assert mr.fresh_mem_grep(h, "zebracorn", limit=10) == "a.md:1: zebracorn 1"
    h._MEMGREP_CACHE.clear()
    assert len(mr.fresh_mem_grep(h, "zebracorn", limit=10).splitlines()) == 2


def test_grep_cache_cleared_when_big(tmp_path):
    _mem(tmp_path, "gama", "a.md", "zebracorn 1\n")
    h = _ns(tmp_path, _MEMGREP_CACHE={("k%d" % i, 0): (0, []) for i in range(40)})
    mr.fresh_mem_grep(h, "zebracorn")
    assert h._MEMGREP_CACHE == {}


def test_grep_code_like_and_export_skipped(tmp_path):
    _mem(tmp_path, "gama", "a.md", "zapamti zebracorn ok\n")
    assert mr.fresh_mem_grep(_ns(tmp_path, _code_like=lambda q: True), "zebracorn") == ""
    assert mr.fresh_mem_grep(_ns(tmp_path), "napravi zebracorn fajl") == ""
    # memory signal overrides skips; all query tokens must still match the line
    out = mr.fresh_mem_grep(_ns(tmp_path, _code_like=lambda q: True), "zapamti zebracorn")
    assert out == "a.md:1: zapamti zebracorn ok"


def test_grep_all_first_three_tokens_required(tmp_path):
    _mem(tmp_path, "gama", "a.md", "zebracorn only\nzebracorn giraffes both\n")
    out = mr.fresh_mem_grep(_ns(tmp_path), "zebracorn giraffes", limit=10)
    assert out == "a.md:2: zebracorn giraffes both"


def test_grep_line_truncation_and_exception(tmp_path):
    _mem(tmp_path, "gama", "a.md", "zebracorn " + "z" * 500 + "\n")
    out = mr.fresh_mem_grep(_ns(tmp_path), "zebracorn")
    assert out == "a.md:1: " + ("zebracorn " + "z" * 500)[:300]
    h = _ns(tmp_path, _mem_scope=lambda: 1 / 0)
    assert mr.fresh_mem_grep(h, "zebracorn") == ""


# ---------------- wrappers ----------------

def test_brain_recall_wrapper_forwards(monkeypatch):
    if getattr(g._brain_recall, "__name__", "") != "_brain_recall":
        pytest.skip("external profile masks _brain_recall")
    seen = {}
    def fake(harness, q, k=4):
        seen.update(h=harness, q=q, k=k)
        return "R"
    monkeypatch.setattr(g, "_brain_recall_core", fake)
    assert g._brain_recall("qq", k=7) == "R"
    assert seen["q"] == "qq" and seen["k"] == 7 and seen["h"] is g
    g._brain_recall("zz")
    assert seen["k"] == 4


def test_fresh_mem_grep_wrapper_forwards(monkeypatch):
    if getattr(g._fresh_mem_grep, "__name__", "") != "_fresh_mem_grep":
        pytest.skip("external profile masks _fresh_mem_grep")
    seen = {}
    def fake(harness, text, limit=3, tail=True, sid=None):
        seen.update(h=harness, text=text, limit=limit, tail=tail, sid=sid)
        return "F"
    monkeypatch.setattr(g, "_fresh_mem_grep_core", fake)
    assert g._fresh_mem_grep("tt", limit=9, tail=False, sid="S") == "F"
    assert seen == {"h": g, "text": "tt", "limit": 9, "tail": False, "sid": "S"}
    g._fresh_mem_grep("t2")
    assert (seen["limit"], seen["tail"], seen["sid"]) == (3, True, None)
