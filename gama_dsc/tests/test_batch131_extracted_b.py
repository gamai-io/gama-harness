"""Batch 131 group B: extracted helper functions (fakes/temp only)."""
import importlib
import inspect
import os
import re
import sys
import threading
import types

import pytest

H = None


def _harness():
    global H
    if H is None:
        try:
            import gama_harness as m
            H = m
        except BaseException as e:  # pragma: no cover
            pytest.skip("gama_harness import failed: %r" % (e,))
    return H


SPECS = [
    ("_stop_flag_get", "gama_core.runtime.stop_flag_get", ("s",), {}),
    ("_ctx_stat", "gama_core.runtime.ctx_stat", ("s", [], [], "k"), {}),
    ("_compact_threshold", "gama_core.runtime.compact_threshold", (), {"model": None}),
    ("_sess_owner_claim", "gama_core.sessions.sess_owner_claim", ("s", "t"), {}),
    ("_logic_need_check", "gama_core.validation.logic_need_check", ("a", "b"), {}),
    ("_emit_text", "gama_core.runtime.emit_text", ("x",), {"chunk": 48}),
    ("_undo_open_write", "gama_core.storage.undo_open_write", ("/p", "d"), {}),
    ("_ms_mem_allowed", "gama_core.memory.ms_mem_allowed", ("t",), {"sid": ""}),
    ("_eyes_shrink", "gama_core.media.eyes_shrink", (b"x",), {"w": 960, "q": 60}),
    ("_claude_mem_recall", "gama_core.memory.claude_mem_recall", ("q",), {"k": 4}),
    ("_u8_deep", "gama_core.text.u8_deep", ("o",), {"depth": 0}),
    ("_ext_names", "gama_core.tools.ext_names", (), {}),
    ("_plugin_sync_tools", "gama_core.plugins.plugin_sync_tools", (), {}),
    ("_nt6_url_ok", "gama_core.integrations.nt6_url_ok", ("http://x",), {}),
    ("_nt4_type_ok", "gama_core.tools.nt4_type_ok", (1, "integer"), {}),
]
IDS = [s[0] for s in SPECS]


def _fake(**kw):
    return types.SimpleNamespace(**kw)


def _mod(path):
    return importlib.import_module(path)


def _fn(name):
    return getattr(_mod({s[0]: s[1] for s in SPECS}[name]), name)


@pytest.mark.parametrize("name,path,args,defaults", SPECS, ids=IDS)
def test_package_signature(name, path, args, defaults):
    params = list(inspect.signature(getattr(_mod(path), name)).parameters.values())
    assert params[0].name in ("harness", "_h")
    assert params[0].default is inspect._empty
    got = {p.name: p.default for p in params if p.default is not inspect._empty}
    assert got == defaults


@pytest.mark.parametrize("name,path,args,defaults", SPECS, ids=IDS)
def test_wrapper_defaults_preserved(name, path, args, defaults):
    w = inspect.signature(getattr(_harness(), name))
    got = {p.name: p.default for p in w.parameters.values() if p.default is not inspect._empty}
    assert got == defaults


@pytest.mark.parametrize("name,path,args,defaults", SPECS, ids=IDS)
def test_wrapper_forwards_harness(name, path, args, defaults, monkeypatch):
    h = _harness()
    alias = name + "_core"
    if not hasattr(h, alias) or getattr(getattr(h, name), "__name__", "") in ("<lambda>", "_pub_none", "_pub_false"):
        pytest.skip("%s gated under external profile" % name)
    seen = {}

    def rec(harness, *a, **k):
        seen["h"], seen["a"], seen["k"] = harness, a, k
        return "SENT"

    monkeypatch.setattr(h, alias, rec)
    assert getattr(h, name)(*args) == "SENT"
    assert seen["h"] is sys.modules[h.__name__]
    assert seen["a"] == args
    assert seen["k"] == defaults


@pytest.mark.parametrize("name,path,args,defaults", SPECS, ids=IDS)
def test_wrapper_core_is_package_function(name, path, args, defaults):
    h = _harness()
    alias = name + "_core"
    if not hasattr(h, alias):
        pytest.skip("core alias gated/absent")
    assert getattr(h, alias) is getattr(_mod(path), name)


EAGER = [
    ("_stop_flag_get", ("s",)), ("_ctx_stat", ("s", [], [], "k")),
    ("_compact_threshold", ()), ("_sess_owner_claim", ("s", "t")),
    ("_logic_need_check", ("a", "b")), ("_emit_text", ("x",)),
    ("_ms_mem_allowed", ("t",)), ("_claude_mem_recall", ("q",)),
    ("_u8_deep", ("o",)), ("_ext_names", ()), ("_plugin_sync_tools", ()),
    ("_nt6_url_ok", ("http://x",)),
]


@pytest.mark.parametrize("name,args", EAGER, ids=[e[0] for e in EAGER])
def test_bad_harness_attribute_error(name, args):
    with pytest.raises(AttributeError):
        _fn(name)(_fake(), *args)


# ---------- _stop_flag_get ----------

def _stop_h(flags, ttl=120.0, now=1000.0, ttl_raises=False):
    def ttl_f():
        if ttl_raises:
            raise RuntimeError("x")
        return ttl
    return _fake(_STOP_FLAGS=flags, _STOP_FLAGS_LOCK=threading.Lock(), _stop_ttl=ttl_f,
                 time=_fake(time=lambda: now))


def test_stop_flag_get_cases():
    f = _fn("_stop_flag_get")
    assert f(_stop_h({}), "") is False
    assert f(_stop_h({}), None) is False
    assert f(_stop_h({}), "s") is False
    assert f(_stop_h({"s": 990.0}), " s ") is True
    fl = {"s": 100.0}
    assert f(_stop_h(fl), "s") is False
    assert "s" not in fl
    assert f(_stop_h({"s": 1.0}, ttl=0), "s") is True  # ttl<=0 never expires
    assert f(_stop_h({"s": 1.0}, ttl_raises=True), "s") is False  # default 120 -> expired
    assert f(_stop_h({"s": 950.0}, ttl_raises=True), "s") is True


# ---------- _ctx_stat ----------

def test_ctx_stat_records_and_prunes():
    f = _fn("_ctx_stat")
    st = {}
    h = _fake(_CTX_STATS=st, _CTX_STATS_LOCK=threading.Lock(),
              _hist_tokens=lambda m: 10 * len(m), time=_fake(time=lambda: 5.7))
    f(h, "sid", [1, 2, 3, 4], [1, 2], "k")
    assert st["sid"] == {"ts": 5, "kind": "k", "msgs_full": 4, "msgs_sent": 2,
                         "tokens_full": 40, "tokens_sent": 20, "saved_pct": 50.0}
    f(h, None, [], None, "z")
    assert st[""]["saved_pct"] == 0.0 and st[""]["msgs_sent"] == 0
    big = {"k%d" % i: {"ts": i} for i in range(1100)}
    h2 = _fake(_CTX_STATS=big, _CTX_STATS_LOCK=threading.Lock(),
               _hist_tokens=lambda m: 1, time=_fake(time=lambda: 9))
    f(h2, "new", [1], [1], "k")
    assert len(big) == 1001 and "new" in big and "k0" not in big


def test_ctx_stat_swallows_errors():
    def boom(m):
        raise ValueError("x")
    h = _fake(_CTX_STATS={}, _CTX_STATS_LOCK=threading.Lock(), _hist_tokens=boom, time=_fake(time=lambda: 1))
    assert _fn("_ctx_stat")(h, "s", [1], [1], "k") is None
    assert h._CTX_STATS == {}


# ---------- _compact_threshold ----------

def _ct_h(win, env):
    return _fake(_context_window=lambda m: win, os=_fake(environ=env))


def test_compact_threshold():
    f = _fn("_compact_threshold")
    assert f(_ct_h(100000, {}), "gpt") == 80000
    assert f(_ct_h(1000000, {}), "Claude-x") == 367000
    assert f(_ct_h(1000000, {"GAMA_COMPACT_PCT": "0.5"}), "claude") == 500000
    assert f(_ct_h(1000000, {}), "gpt") == 800000
    assert f(_ct_h(100000, {"GAMA_COMPACT_PCT": "bad"}), None) == 80000
    assert f(_ct_h(100000, {"GAMA_COMPACT_PCT": "5"}), None) == 95000
    assert f(_ct_h(100000, {"GAMA_COMPACT_PCT": "0.01"}), None) == 20000
    assert f(_ct_h(1000, {}), None) == 2000


# ---------- _sess_owner_claim ----------

def _claim_h(hash_val="HASH"):
    logs, saves = [], []
    owners = {}
    h = _fake(SESS_OWNERS=owners, SESS_OWNERS_LOCK=threading.Lock(),
              _sess_owners_save=lambda: saves.append(1),
              _sid_owner_hash=lambda t, s: hash_val,
              log=logs.append, threading=threading, time=_fake(time=lambda: 42.9))
    return h, owners, logs, saves


def test_sess_owner_claim_new_and_existing():
    f = _fn("_sess_owner_claim")
    h, owners, logs, saves = _claim_h()
    assert f(h, "sid1", "tok") == "HASH"
    assert owners["sid1"] == {"h": "HASH", "ts": 42}
    assert logs and "sid1" in logs[0]
    for t in threading.enumerate():
        if t.name == "owner-save":
            t.join(2)
    assert saves == [1]
    owners["sid1"] = {"h": "OTHER", "ts": 1}
    logs.clear()
    assert f(h, "sid1", "tok") == "HASH"
    assert owners["sid1"]["h"] == "OTHER" and not logs


def test_sess_owner_claim_empty():
    f = _fn("_sess_owner_claim")
    h, owners, logs, _ = _claim_h()
    assert f(h, "", "t") == "HASH" and not owners
    h2, o2, _, _ = _claim_h(hash_val="")
    assert f(h2, "s", "t") == "" and not o2


def test_sess_owner_claim_thread_failure_falls_back():
    f = _fn("_sess_owner_claim")
    h, owners, logs, saves = _claim_h()

    class T:
        def Thread(self, **k):
            raise RuntimeError("no")
    h.threading = T()
    assert f(h, "s", "t") == "HASH"
    assert saves == [1]


# ---------- _logic_need_check ----------

def _re_h():
    return _fake(_folda=lambda s: s, _re=re)


def test_logic_need_check():
    f = _fn("_logic_need_check")
    h = _re_h()
    q = "Marko i Ana sjede za stolom. odgovori jednom linijom"
    assert f(h, q, "Marko, Ana") is True
    assert f(h, q, "a\nb") is False
    assert f(h, q, "```x```") is False
    assert f(h, q, "x" * 521) is False
    assert f(h, q + "x" * 700, "a") is False
    assert f(h, "uporedi " + q, "a") is False
    assert f(h, "nista posebno sjedi", "a") is False
    assert f(h, "jednom linijom bla", "a") is False
    assert f(h, None, None) is False
    bad = _fake(_folda=lambda s: 1 / 0, _re=re)
    assert f(bad, q, "a") is False


# ---------- _emit_text ----------

def _emit_h(stop_after=None):
    ev, slept, stops = [], [], []
    calls = {"n": 0}

    def flagged(sid):
        calls["n"] += 1
        return stop_after is not None and calls["n"] > stop_after
    h = _fake(_cur_sid_any=lambda: "S", _emit_stop_event=stops.append, _stop_flagged=flagged,
              emit_event=ev.append, time=_fake(sleep=slept.append))
    return h, ev, slept, stops


def test_emit_text_chunks():
    f = _fn("_emit_text")
    h, ev, slept, stops = _emit_h()
    f(h, "abcdefg", chunk=3)
    assert [e["text"] for e in ev] == ["abc", "def", "g"]
    assert all(e["type"] == "gama_text" for e in ev)
    assert len(slept) == 3 and not stops
    h, ev, *_ = _emit_h()
    f(h, "")
    assert ev == []
    h, ev, *_ = _emit_h()
    f(h, None)
    assert ev == []


def test_emit_text_stop_and_errors():
    f = _fn("_emit_text")
    h, ev, slept, stops = _emit_h(stop_after=1)
    f(h, "abcdef", chunk=2)
    assert [e["text"] for e in ev] == ["ab"] and stops == ["S"]
    h, *_ = _emit_h()
    h.emit_event = lambda e: 1 / 0
    assert f(h, "abc") is None


# ---------- _undo_open_write ----------

def test_undo_open_write(tmp_path):
    f = _fn("_undo_open_write")
    p = tmp_path / "a.txt"
    f(_fake(), str(p), "héllo")
    assert p.read_bytes() == "héllo".encode("utf-8")
    assert (p.stat().st_mode & 0o777) == 0o600
    f(_fake(), str(p), "x")
    assert p.read_text() == "x"


def test_undo_open_write_errors(tmp_path):
    f = _fn("_undo_open_write")
    with pytest.raises(OSError):
        f(_fake(), str(tmp_path / "nodir" / "a"), "x")
    target = tmp_path / "t.txt"
    target.write_text("keep")
    link = tmp_path / "l"
    os.symlink(str(target), str(link))
    with pytest.raises(OSError):
        f(_fake(), str(link), "evil")
    assert target.read_text() == "keep"
    with pytest.raises(AttributeError):
        f(_fake(), str(tmp_path / "b"), b"bytes")


# ---------- _ms_mem_allowed ----------

def test_ms_mem_allowed():
    f = _fn("_ms_mem_allowed")

    def mk(kind):
        return _fake(_intent_get=lambda sid: {"kind": kind} if kind else None, _re=re)
    assert f(mk("question"), "what is this") is False
    assert f(mk("compare"), "x") is False
    assert f(mk("research"), "x") is False
    assert f(mk("task"), "x") is True
    assert f(mk(None), "x") is True
    assert f(mk("question"), "Sjeti se klijent ponude") is True
    assert f(mk("research"), "koja je sifra") is True
    assert f(mk("question"), "FAKTURA") is True
    assert f(mk("question"), None) is False

    def boom(sid):
        raise RuntimeError
    assert f(_fake(_intent_get=boom, _re=re), "x") is True


# ---------- _eyes_shrink ----------

def test_eyes_shrink_passthrough():
    f = _fn("_eyes_shrink")
    assert f(_fake(), b"") == b""
    assert f(_fake(), None) is None
    small = b"x" * 100
    assert f(_fake(), small) is small
    big = b"\x00" * (130 * 1024)  # not an image -> best effort returns input
    assert f(_fake(), big) is big


def test_eyes_shrink_real_image():
    Image = pytest.importorskip("PIL.Image")
    import io
    import random
    rnd = random.Random(1)
    im = Image.frombytes("RGB", (1200, 900), bytes(rnd.getrandbits(8) for _ in range(1200 * 900 * 3)))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=100)
    data = buf.getvalue()
    assert len(data) > 120 * 1024
    out = _fn("_eyes_shrink")(_fake(), data, w=300, q=50)
    assert out != data and len(out) < len(data)
    assert Image.open(io.BytesIO(out)).width == 300


# ---------- _claude_mem_recall ----------

class _Resp:
    def __init__(self, data):
        self._d = data

    def json(self):
        return self._d


def _rq(data=None, raises=False):
    calls = []

    def get(url, params=None, timeout=None):
        calls.append((url, params, timeout))
        if raises:
            raise RuntimeError("net")
        return _Resp(data)
    return _fake(get=get), calls


def test_claude_mem_recall():
    f = _fn("_claude_mem_recall")
    items = [{"title": "A", "subtitle": "sub"}, {"title": "B"}, {"title": "  "},
             {"title": "SYN", "subtitle": "x"}, {"title": "C", "subtitle": "s"}]
    rq, calls = _rq({"items": items})
    h = _fake(_is_synth=lambda t: t.startswith("SYN"), requests=rq)
    assert f(h, "query", k=3) == "- A: sub\n- B"  # k slices before filtering
    assert calls[0][1] == {"q": "query", "limit": 3}
    assert "127.0.0.1" in calls[0][0]
    f(h, "q" * 500)
    assert len(calls[-1][1]["q"]) == 200


def test_claude_mem_recall_negative():
    f = _fn("_claude_mem_recall")
    rq, calls = _rq({"items": []})
    assert f(_fake(_is_synth=lambda t: False, requests=rq), "") == ""
    assert not calls
    assert f(_fake(_is_synth=lambda t: False, requests=None), "q") == ""
    assert f(_fake(_is_synth=lambda t: False, requests=rq), "q") == ""
    rq2, _ = _rq(raises=True)
    assert f(_fake(_is_synth=lambda t: False, requests=rq2), "q") == ""
    rq3, _ = _rq(None)
    assert f(_fake(_is_synth=lambda t: False, requests=rq3), "q") == ""


# ---------- _u8_deep ----------

def _u8_h():
    h = _fake(_u8=lambda s: s.upper())
    h._u8_deep = lambda o, depth=0: _fn("_u8_deep")(h, o, depth)
    return h


def test_u8_deep_recursive():
    h = _u8_h()
    f = _fn("_u8_deep")
    assert f(h, "a") == "A"
    assert f(h, ["a", ("b", {"k": "c", "n": 1}), 2, None]) == ["A", ("B", {"k": "C", "n": 1}), 2, None]
    assert f(h, 5) == 5


def test_u8_deep_depth_limit_and_error():
    h = _u8_h()
    f = _fn("_u8_deep")
    assert f(h, "a", 7) == "a"
    bad = _fake(_u8=lambda s: 1 / 0)
    bad._u8_deep = h._u8_deep
    assert f(bad, "x") == "x"


# ---------- _ext_names ----------

def _ext_h(defs, cache, now=1000.0, raises=False):
    def ed():
        if raises:
            raise RuntimeError
        return defs
    return _fake(_EXT_NAMES_C=cache, _external_defs=ed, time=_fake(time=lambda: now))


def test_ext_names():
    f = _fn("_ext_names")
    cache = {"ts": 0, "set": set()}
    defs = [{"function": {"name": "a"}}, {"function": {}}, {}, {"function": {"name": "b"}}]
    assert f(_ext_h(defs, cache)) == {"a", "b"}
    assert cache["set"] == {"a", "b"} and cache["ts"] == 1000.0
    # fresh cache -> no call
    assert f(_ext_h(None, cache, now=1100.0, raises=True)) == {"a", "b"}
    # expired -> refresh
    assert f(_ext_h([{"function": {"name": "z"}}], cache, now=1400.0)) == {"z"}


def test_ext_names_empty_and_errors():
    f = _fn("_ext_names")
    cache = {"ts": 0, "set": set()}
    assert f(_ext_h([], cache)) == set()
    assert cache["ts"] == 0
    assert f(_ext_h(None, cache, raises=True)) == set()
    assert f(_ext_h(None, cache)) == set()


# ---------- _plugin_sync_tools ----------

def test_plugin_sync_tools():
    f = _fn("_plugin_sync_tools")
    tools = [{"function": {"name": "bash"}}, {"function": {"name": "plugin__old"}}, {}, {"function": None}]
    handlers = {"plugin__old", "bash"}
    known = {"ts": 5.0, "names": {"x"}}
    h = _fake(PLUGIN_TOOLS={"plugin__b": {"description": "B", "schema": {"type": "object", "x": 1}},
                            "plugin__a": {}},
              TOOLS=tools, _HANDLER_NAMES=handlers, _KNOWN_TOOLS=known, _PLUGIN_LOCK=threading.RLock())
    same = tools
    f(h)
    assert h.TOOLS is same  # in-place
    names = [(t.get("function") or {}).get("name") for t in tools]
    assert names == ["bash", None, None, "plugin__a", "plugin__b"]
    assert tools[3]["function"]["description"] == ""
    assert tools[3]["function"]["parameters"] == {"type": "object", "properties": {}}
    assert tools[4]["function"]["parameters"]["x"] == 1
    assert handlers == {"bash", "plugin__a", "plugin__b"}
    assert known == {"ts": 0.0, "names": set()}
    snap = list(tools)
    f(h)  # idempotent
    assert tools == snap


def test_plugin_sync_tools_removes_all_when_none_active():
    tools = [{"function": {"name": "plugin__x"}}]
    h = _fake(PLUGIN_TOOLS={}, TOOLS=tools, _HANDLER_NAMES={"plugin__x"},
              _KNOWN_TOOLS={"ts": 1, "names": {1}}, _PLUGIN_LOCK=threading.RLock())
    _fn("_plugin_sync_tools")(h)
    assert tools == [] and h._HANDLER_NAMES == set()


# ---------- _nt6_url_ok ----------

def test_nt6_url_ok():
    f = _fn("_nt6_url_ok")
    seen = []

    def ssrf(u):
        seen.append(u)
        return (("bad" not in u), "blocked", [])
    h = _fake(_ssrf_check=ssrf)
    assert f(h, "https://example.com/x") == (True, "")
    assert f(h, "http://bad.example") == (False, "blocked (bad.example)")
    assert f(h, "ftp://example.com") == (False, "samo http/https")
    assert f(h, "file:///etc/passwd") == (False, "samo http/https")
    assert f(h, "") == (False, "samo http/https")
    assert f(h, None) == (False, "samo http/https")
    assert f(h, "http://") == (False, "nema hosta")
    assert seen == ["https://example.com/x", "http://bad.example"]
    h2 = _fake(_ssrf_check=lambda u: (False, "", []))
    assert f(h2, "http://a.b") == (False, "URL odbijen")


# ---------- _nt4_type_ok ----------

@pytest.mark.parametrize("v,t,exp", [
    ("s", "string", True), (1, "string", False),
    (1, "number", True), (1.5, "number", True), (True, "number", False), ("1", "number", False),
    (1, "integer", True), (1.0, "integer", False), (False, "integer", False),
    (True, "boolean", True), (0, "boolean", False),
    ([], "array", True), ((), "array", False),
    ({}, "object", True), ([], "object", False),
    (None, "null", True), (0, "null", False),
    ("x", "unknown", True), (None, None, True),
])
def test_nt4_type_ok(v, t, exp):
    assert _fn("_nt4_type_ok")(_fake(), v, t) is exp


def test_wrapper_nt4_type_ok_real():
    h = _harness()
    assert h._nt4_type_ok(True, "integer") is False
    assert h._nt4_type_ok(3, "number") is True
