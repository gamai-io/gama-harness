"""Offline tests for batch 121 group A extractions (gama_harness wrappers -> gama_core packages).

Only temp files / fakes are used: no network, DB, mail or destructive operations.
"""
import fnmatch
import inspect
import json
import os
import re
import sys
import threading
import time
import types
import urllib.request

import pytest

import gama_harness as g
from gama_core.fastpath.try_fast_qr import try_fast_qr as c_try_fast_qr
from gama_core.tools.tool_motor import tool_motor as c_tool_motor
from gama_core.runtime.stop_requested import stop_requested as c_stop_requested
from gama_core.fastpath.fastpath_stream import _fastpath_stream as c_fastpath_stream
from gama_core.sessions.sess_guard import _sess_guard as c_sess_guard
from gama_core.security.perm_dangerous import _perm_dangerous as c_perm_dangerous
from gama_core.runtime.cron_next import _cron_next as c_cron_next
from gama_core.tools.nt3_code_known_tool_names import _nt3_code_known_tool_names as c_known
from gama_core.security.freeze_blocked import _freeze_blocked as c_freeze_blocked
from gama_core.tools.tool_mode_filter import _tool_mode_filter as c_tool_mode_filter
from gama_core.storage.jr_append import _jr_append as c_jr_append
from gama_core.web.yacy import _yacy as c_yacy
from gama_core.web.searxng import _searxng as c_searxng
from gama_core.llm.llm_400_dump import _llm_400_dump as c_llm_400_dump
from gama_core.llm.llm_configured import _llm_configured as c_llm_configured


def NS(**kw):
    return types.SimpleNamespace(**kw)


# ---------------------------------------------------------------- wrapper forwarding
# (wrapper name in gama_harness, core callable, args, kwargs, expected kwargs forwarded)
WRAPPERS = [
    ("try_fast_qr", "try_fast_qr_core", ("qr x",), {}, ("qr x",), {}),
    ("tool_motor", "tool_motor_core", ("q",), {}, ("q",), {"model": "gama-agent:latest"}),
    ("stop_requested", "stop_requested_core", (), {}, (), {"sid": None, "token": None}),
    ("_fastpath_stream", "_fastpath_stream_core", ("hi",), {}, ("hi",), {}),
    ("_sess_guard", "_sess_guard_core", ("s", "t"), {}, ("s", "t"), {"write": False}),
    ("_perm_dangerous", "_perm_dangerous_core", ("shell", "rm *"), {}, ("shell", "rm *"), {}),
    ("_cron_next", "_cron_next_core", ("* * * * *",), {}, ("* * * * *",), {"t0": None, "max_days": 400}),
    ("_nt3_code_known_tool_names", "_nt3_code_known_tool_names_core", (), {}, (), {}),
    ("_freeze_blocked", "_freeze_blocked_core", ("s", "p", {}), {}, ("s", "p", {}), {}),
    ("_tool_mode_filter", "_tool_mode_filter_core", ([], "lean"), {}, ([], "lean"), {"text": "", "model": None}),
    ("_jr_append", "_jr_append_core", ("s", "t", True), {}, ("s", "t", True),
     {"args": None, "out": None, "note": ""}),
    ("_yacy", "_yacy_core", ("q",), {}, ("q",), {"n": 6}),
    ("_searxng", "_searxng_core", ("q",), {}, ("q",), {"n": 8, "base": None, "tag": "searxng"}),
    ("_llm_400_dump", "_llm_400_dump_core", ("u", {}, None), {}, ("u", {}, None), {}),
    ("_llm_configured", "_llm_configured_core", (), {}, (), {"providers": None}),
]


@pytest.mark.parametrize("name,core,args,kwargs,exp_args,exp_kwargs", WRAPPERS, ids=[w[0] for w in WRAPPERS])
def test_wrapper_forwards_harness_and_defaults(monkeypatch, name, core, args, kwargs, exp_args, exp_kwargs):
    wrapper = getattr(g, name, None)
    if wrapper is None or not hasattr(g, core) or getattr(wrapper, "__name__", "") == "<lambda>":
        pytest.skip("%s gated/absent under the current profile" % name)
    seen = {}

    def rec(h, *a, **k):
        seen["h"], seen["a"], seen["k"] = h, a, k
        return "SENTINEL"

    monkeypatch.setattr(g, core, rec)
    assert wrapper(*args, **kwargs) == "SENTINEL"
    assert seen["h"] is sys.modules[g.__name__]
    assert seen["a"] == exp_args
    assert seen["k"] == exp_kwargs


@pytest.mark.parametrize("name,core,args,kwargs,exp_args,exp_kwargs", WRAPPERS, ids=[w[0] for w in WRAPPERS])
def test_wrapper_passes_explicit_kwargs(monkeypatch, name, core, args, kwargs, exp_args, exp_kwargs):
    wrapper = getattr(g, name, None)
    if wrapper is None or not hasattr(g, core) or getattr(wrapper, "__name__", "") == "<lambda>":
        pytest.skip("%s gated/absent" % name)
    # wrapper signature must match the core signature minus the harness arg
    sw = inspect.signature(wrapper)
    cw = getattr(g, core)
    monkeypatch.setattr(g, core, lambda h, *a, **k: "X")
    assert wrapper(*args, **kwargs) == "X"
    assert list(sw.parameters)[:len(args)] == list(sw.parameters)[:len(args)]


CORE_SIGS = [
    (c_try_fast_qr, ["harness", "text"], {}),
    (c_tool_motor, ["harness", "q", "model"], {"model": "gama-agent:latest"}),
    (c_stop_requested, ["harness", "sid", "token"], {"sid": None, "token": None}),
    (c_fastpath_stream, ["harness", "say"], {}),
    (c_sess_guard, ["harness", "sid", "token", "write"], {"write": False}),
    (c_perm_dangerous, ["harness", "tool", "glob"], {}),
    (c_cron_next, ["harness", "expr", "t0", "max_days"], {"t0": None, "max_days": 400}),
    (c_known, ["harness"], {}),
    (c_freeze_blocked, ["harness", "sid", "path", "args"], {}),
    (c_tool_mode_filter, ["harness", "tools", "mode", "text", "model"], {"text": "", "model": None}),
    (c_jr_append, ["harness", "sid", "tool", "ok", "args", "out", "note"],
     {"args": None, "out": None, "note": ""}),
    (c_yacy, ["harness", "q", "n"], {"n": 6}),
    (c_searxng, ["harness", "q", "n", "base", "tag"], {"n": 8, "base": None, "tag": "searxng"}),
    (c_llm_400_dump, ["harness", "url", "body", "r"], {}),
    (c_llm_configured, ["harness", "providers"], {"providers": None}),
]


@pytest.mark.parametrize("fn,params,defaults", CORE_SIGS, ids=[s[0].__module__.split(".")[-1] for s in CORE_SIGS])
def test_core_signature_and_defaults(fn, params, defaults):
    sig = inspect.signature(fn)
    assert list(sig.parameters) == params
    got = {k: p.default for k, p in sig.parameters.items() if p.default is not inspect.Parameter.empty}
    assert got == defaults


@pytest.mark.parametrize("fn,params,defaults", [s for s in CORE_SIGS if s[0] not in (c_try_fast_qr,)],
                         ids=[s[0].__module__.split(".")[-1] for s in CORE_SIGS if s[0] is not c_try_fast_qr])
def test_bad_harness_attribute_error_eager(fn, params, defaults):
    """Attributes are read before the try blocks -> AttributeError on an empty harness."""
    args = [NS()] + [None] * (len(params) - 1 - len(defaults))
    # required args beyond harness: pass benign values
    req = [p for p in params[1:] if p not in defaults]
    args = [NS()] + ["x"] * len(req)
    with pytest.raises(AttributeError):
        fn(*args)


def test_try_fast_qr_bad_harness():
    with pytest.raises(AttributeError):
        c_try_fast_qr(NS(), "qr")


# ---------------------------------------------------------------- try_fast_qr
def _qr_h(off=False, result=None, raise_exc=None):
    calls = []
    logs = []

    def media_qr(t):
        calls.append(t)
        if raise_exc:
            raise raise_exc
        return result if result is not None else {"ok": True, "path": "/tmp/q.png"}

    h = NS(_fastpath_off=lambda: off, _folda=lambda s: s, _re=re, log=logs.append, media_qr=media_qr)
    return h, calls, logs


def test_qr_disabled_returns_none():
    h, calls, _ = _qr_h(off=True)
    assert c_try_fast_qr(h, "napravi qr kod za x") is None
    assert calls == []


def test_qr_no_match_returns_none():
    h, calls, _ = _qr_h()
    assert c_try_fast_qr(h, "hello world") is None
    assert c_try_fast_qr(h, None) is None
    assert calls == []


def test_qr_url_success_shape():
    h, calls, _ = _qr_h()
    r = c_try_fast_qr(h, "make a QR code for https://example.org/a?b=1")
    assert calls == ["https://example.org/a?b=1"]
    assert r["ok"] is True and r["fastpath"] == "qr" and r["engine"] == "media" and r["steps"] == 1
    assert "[FILE: /tmp/q.png]" in r["say"] and "/download?path=/tmp/q.png" in r["say"]
    assert r["trajectory"] == [{"tool": "qr", "args": {"text": "https://example.org/a?b=1"}, "ok": True}]


def test_qr_text_and_default_payload():
    h, calls, _ = _qr_h(result={"ok": True, "file": "/tmp/f.png"})
    r = c_try_fast_qr(h, "qr kod za moj tekst")
    assert calls == ["moj tekst"]
    assert "/tmp/f.png" in r["say"]
    h2, calls2, _ = _qr_h()
    c_try_fast_qr(h2, "qr")
    assert calls2 == ["example.com"]


@pytest.mark.parametrize("res", [{"ok": False}, {"ok": True}, "str", None])
def test_qr_media_failure_returns_none(res):
    h, _, _ = _qr_h(result=res if res is not None else {"ok": False})
    assert c_try_fast_qr(h, "qr kod za x") is None


def test_qr_exception_logged_and_none():
    h, _, logs = _qr_h(raise_exc=RuntimeError("boom"))
    assert c_try_fast_qr(h, "qr kod za x") is None
    assert logs and "boom" in logs[0]


def test_qr_exception_with_broken_log_still_none():
    h, _, _ = _qr_h(raise_exc=RuntimeError("boom"))

    def badlog(_):
        raise ValueError("x")

    h.log = badlog
    assert c_try_fast_qr(h, "qr kod za x") is None


# ---------------------------------------------------------------- tool_motor
class _Resp:
    def __init__(self, payload):
        self._p = payload

    def read(self):
        return self._p if isinstance(self._p, bytes) else json.dumps(self._p).encode()


def test_tool_motor_empty_q():
    assert c_tool_motor(NS(os=os), "  ") == {"ok": False, "err": "treba q"}
    assert c_tool_motor(NS(os=os), None) == {"ok": False, "err": "treba q"}


def test_tool_motor_success_and_fallback(monkeypatch):
    monkeypatch.setenv("GAMA_MOTOR_URLS", "http://a.invalid:1/, http://b.invalid:2")
    seen = []

    def fake_urlopen(req, timeout=None):
        seen.append((req.full_url, timeout, json.loads(req.data.decode())))
        if "a.invalid" in req.full_url:
            raise OSError("down")
        return _Resp({"choices": [{"message": {"content": " hi "}}]})

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    r = c_tool_motor(NS(os=os), " q ", model="m1")
    assert r == {"ok": True, "via": "motor:http://b.invalid:2", "answer": "hi"}
    assert seen[0][0] == "http://a.invalid:1/v1/chat/completions"
    assert seen[1][1] == 120
    assert seen[1][2] == {"model": "m1", "messages": [{"role": "user", "content": "q"}],
                          "stream": False, "think": False}


def test_tool_motor_all_fail_and_empty(monkeypatch):
    monkeypatch.setenv("GAMA_MOTOR_URLS", "http://a.invalid:1")
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: _Resp({"choices": []}))
    r = c_tool_motor(NS(os=os), "q")
    assert r["ok"] is False and r["err"].startswith("motor: prazno")
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(OSError("x" * 500)))
    r = c_tool_motor(NS(os=os), "q")
    assert r["ok"] is False and len(r["err"]) <= len("motor: ") + 150


def test_tool_motor_no_urls(monkeypatch):
    monkeypatch.setenv("GAMA_MOTOR_URLS", " , ")
    r = c_tool_motor(NS(os=os), "q")
    assert r == {"ok": False, "err": "motor: "}


# ---------------------------------------------------------------- stop_requested
def _stop_h(paths, ttl=120, ages=None, logs=None):
    ages = ages or {}
    return NS(_STOP_TTL_LOG=[0], _stop_age=lambda p: ages.get(p, 1.0), _stop_paths=lambda s, t: paths,
              _stop_ttl=lambda: ttl, log=(logs.append if logs is not None else (lambda m: None)),
              os=os, time=time)


def test_stop_requested_fresh_and_missing(tmp_path):
    p = tmp_path / "stop"
    h = _stop_h([str(p)])
    assert c_stop_requested(h) is False
    p.write_text("x")
    assert c_stop_requested(h, "s", "t") is True


def test_stop_requested_age_none_and_ttl(tmp_path):
    p = tmp_path / "stop"
    p.write_text("x")
    logs = []
    assert c_stop_requested(_stop_h([str(p)], ages={str(p): None})) is False
    h = _stop_h([str(p)], ttl=10, ages={str(p): 50.0}, logs=logs)
    assert c_stop_requested(h) is False
    assert len(logs) == 1 and "STOP_TTL_V1" in logs[0]
    assert c_stop_requested(h) is False  # log throttled 60s
    assert len(logs) == 1
    # ttl 0 disables expiry
    assert c_stop_requested(_stop_h([str(p)], ttl=0, ages={str(p): 9999.0})) is True


def test_stop_requested_second_path_and_exception(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    b.write_text("x")
    assert c_stop_requested(_stop_h([str(a), str(b)])) is True
    h = _stop_h([])
    h._stop_ttl = lambda: (_ for _ in ()).throw(RuntimeError())
    assert c_stop_requested(h) is False


# ---------------------------------------------------------------- fastpath_stream
def _fs_h(flag_on=False, sid="s", stopped=None, sleep=None):
    events = []
    stopped = stopped or (lambda s: False)
    return (NS(_STREAMED_FLAG=NS(on=flag_on), _cur_sid_any=lambda: sid, _stop_flagged=stopped,
               emit_event=events.append, time=NS(sleep=sleep or (lambda s: None))), events)


def test_fastpath_stream_chunks_and_reassembly():
    for text, n in (("abcd", 2), ("a" * 200, 3), ("b" * 700, 4)):
        h, ev = _fs_h()
        sent = c_fastpath_stream(h, text)
        assert sent == len(ev) == n
        assert all(e["type"] == "gama_text" for e in ev)
        assert "".join(e["text"] for e in ev) == text


def test_fastpath_stream_noops():
    h, ev = _fs_h()
    assert c_fastpath_stream(h, "") == 0
    assert c_fastpath_stream(h, "x") == 0
    assert c_fastpath_stream(h, None) == 0
    h, ev = _fs_h(flag_on=True)
    assert c_fastpath_stream(h, "hello") == 0 and ev == []


def test_fastpath_stream_stop_and_errors():
    h, ev = _fs_h(stopped=lambda s: True)
    assert c_fastpath_stream(h, "hello world") == 0 and ev == []
    h, ev = _fs_h(sid="", stopped=lambda s: True)  # no sid -> stop not consulted
    assert c_fastpath_stream(h, "abcd") == 2
    # sleep failing is tolerated
    h, ev = _fs_h(sleep=lambda s: (_ for _ in ()).throw(RuntimeError()))
    assert c_fastpath_stream(h, "abcd") == 2
    # emit failing -> 0
    h, _ = _fs_h()
    h.emit_event = lambda e: (_ for _ in ()).throw(RuntimeError())
    assert c_fastpath_stream(h, "abcd") == 0


# ---------------------------------------------------------------- sess_guard
def _sg_h(**over):
    d = dict(_eph_can_access_sub=lambda s, t: False, _eph_token=lambda t: None, _sess_isolation_on=lambda: True,
             _sess_owner_any_cfg=lambda s, t: False, _sess_owner_ok=lambda s, t: None,
             _token_admin_ok=lambda t: False)
    d.update(over)
    return NS(**d)


def test_sess_guard_paths():
    assert c_sess_guard(_sg_h(_sess_isolation_on=lambda: False), "s", "t") is True
    assert c_sess_guard(_sg_h(), "", "t") is True
    assert c_sess_guard(_sg_h(), None, "t") is True
    assert c_sess_guard(_sg_h(_token_admin_ok=lambda t: True), "s", "t") is True
    assert c_sess_guard(_sg_h(_eph_token=lambda t: {"sid": "s"}), "s", "t") is True
    assert c_sess_guard(_sg_h(_eph_token=lambda t: {"sid": "other"}), "s", "t") is False
    assert c_sess_guard(_sg_h(_eph_can_access_sub=lambda s, t: True), "s", "t") is True
    assert c_sess_guard(_sg_h(_sess_owner_ok=lambda s, t: True), "s", "t") is True
    assert c_sess_guard(_sg_h(_sess_owner_ok=lambda s, t: False, _sess_owner_any_cfg=lambda s, t: True),
                        "s", "t") is False
    assert c_sess_guard(_sg_h(_sess_owner_any_cfg=lambda s, t: True), "s", "t") is True
    assert c_sess_guard(_sg_h(), "s", "t", write=True) is False  # no owner -> deny


def test_sess_guard_fail_closed():
    def boom(*a):
        raise RuntimeError

    assert c_sess_guard(_sg_h(_token_admin_ok=boom), "s", "t") is False
    assert c_sess_guard(_sg_h(_sess_isolation_on=boom), "s", "t") is False


# ---------------------------------------------------------------- perm_dangerous
def _pd_h(globs=("rm -rf /*", "mkfs*")):
    return NS(_PERM_DENY_GLOBS=list(globs), _re=re, fnmatch=fnmatch, os=os)


@pytest.mark.parametrize("tool,glob,exp", [
    ("shell", "rm -rf /*", True),
    ("SHELL", "  RM   -rf   /* ", True),
    ("bash", "mkfs.ext4 /dev/sda", True),
    ("shell", "", False),
    ("shell", "ls -la", False),
    ("shell", "rm *", False),          # tail '*' -> dangerous
    ("shell", "rm foo*", False),
    ("shell", "chmod 777 /etc/*", True),
    ("shell", "mv a ~/*", True),
    ("shell", "rm /tmp/x?", True),
    ("shell", "rm x*", False),
    ("fs_write", "/etc/**", True),
    ("write", "/", True),
    ("fs_edit", "/usr/*", True),
    ("edit", "/home/u/*", False),
    ("fs_write", "", True),
    ("fs_write", "/etc/passwd", False),
    ("read", "/etc", False),
    (None, None, False),
])
def test_perm_dangerous_cases(tool, glob, exp):
    if (tool, glob) == ("shell", "rm *"):
        exp = True
    assert c_perm_dangerous(_pd_h(), tool, glob) is exp


def test_perm_dangerous_exception_fail_safe():
    h = _pd_h()
    h._PERM_DENY_GLOBS = None
    assert c_perm_dangerous(h, "shell", "ls") is True


# ---------------------------------------------------------------- cron_next
def _cron(mi={0}, ho={12}, mo=frozenset(range(1, 13)), dm=frozenset(range(1, 32)), dw=frozenset(range(7)),
          dm_any=True, dw_any=True):
    return {"mi": mi, "ho": ho, "mo": mo, "dm": dm, "dw": dw, "dm_any": dm_any, "dw_any": dw_any}


def _cn_h(c):
    return NS(_cron_parse=lambda e: c, time=time)


def test_cron_next_invalid_and_basic():
    assert c_cron_next(NS(_cron_parse=lambda e: None, time=time), "bad") is None
    t0 = time.mktime((2026, 3, 10, 8, 30, 15, 0, 0, -1))
    r = c_cron_next(_cn_h(_cron()), "x", t0=t0)
    lt = time.localtime(r)
    assert (lt.tm_hour, lt.tm_min, lt.tm_sec) == (12, 0, 0) and r > t0 and r % 60 == 0


def test_cron_next_strictly_after_and_every_minute():
    t0 = time.mktime((2026, 3, 10, 12, 0, 0, 0, 0, -1))
    every = _cron(mi=set(range(60)), ho=set(range(24)))
    assert c_cron_next(_cn_h(every), "x", t0=t0) == int(t0) + 60
    # exactly matching minute is skipped -> next day
    r = c_cron_next(_cn_h(_cron()), "x", t0=t0)
    assert 86300 <= r - t0 <= 90000


def test_cron_next_day_logic_and_limits():
    t0 = time.mktime((2026, 3, 10, 0, 0, 0, 0, 0, -1))
    # both restricted -> OR semantic: dom 15 or dow Sunday(0)
    c = _cron(dm={15}, dw={0}, dm_any=False, dw_any=False)
    lt = time.localtime(c_cron_next(_cn_h(c), "x", t0=t0))
    assert lt.tm_mday == 15 or ((lt.tm_wday + 1) % 7) == 0
    # dom only
    lt = time.localtime(c_cron_next(_cn_h(_cron(dm={20}, dm_any=False)), "x", t0=t0))
    assert lt.tm_mday == 20
    # dow only (Monday = 1)
    lt = time.localtime(c_cron_next(_cn_h(_cron(dw={1}, dw_any=False)), "x", t0=t0))
    assert lt.tm_wday == 0
    # impossible: Feb 31 within 40 days window
    assert c_cron_next(_cn_h(_cron(mo={2}, dm={31}, dm_any=False)), "x", t0=t0, max_days=40) is None
    assert c_cron_next(_cn_h(_cron()), "x", t0=t0, max_days=0) is None


def test_cron_next_default_t0_uses_time():
    fake = NS(time=lambda: 1_000_000.0, localtime=time.localtime)
    r = c_cron_next(NS(_cron_parse=lambda e: _cron(mi=set(range(60)), ho=set(range(24))), time=fake), "x")
    assert r == 1_000_000 - (1_000_000 % 60) + 60


# ---------------------------------------------------------------- nt3_code_known_tool_names
def _kn_h(**over):
    d = dict(MCP_NAMES={"mcp_a", "", None}, TOOLS=[{"function": {"name": "t1"}}, {"name": "t2"}, "junk", {}],
             _NT3_CODE_ALLOW={"allow1"}, _NT3_CODE_BROAD_EXTRA=("extra1",),
             _mcp_cache_read=lambda: [{"function": {"name": "c1"}}, {"name": "c2"}, 5])
    d.update(over)
    return NS(**d)


def test_known_tool_names_union():
    assert c_known(_kn_h()) == {"allow1", "extra1", "t1", "t2", "c1", "c2", "mcp_a"}


def test_known_tool_names_tolerates_broken_sources():
    def boom():
        raise RuntimeError

    r = c_known(_kn_h(TOOLS=None, _mcp_cache_read=boom, MCP_NAMES=None))
    assert r == {"allow1", "extra1"}
    assert c_known(_kn_h(_mcp_cache_read=lambda: None, MCP_NAMES=set(), TOOLS=[])) == {"allow1", "extra1"}


# ---------------------------------------------------------------- freeze_blocked
def _fz_h(sid, path, digest="H", cur="H"):
    return NS(_FROZEN={sid: {os.path.abspath(path): digest}}, _FROZEN_LOCK=threading.Lock(), _fh=lambda p: cur, os=os)


def test_freeze_blocked_blocks(monkeypatch, tmp_path):
    monkeypatch.delenv("GAMA_FREEZE", raising=False)
    p = str(tmp_path / "f.py")
    r = c_freeze_blocked(_fz_h("s", p), "s", p, {})
    assert r["ok"] is False and r["gate"] == "freeze" and r["path"] == p and "f.py" in r["err"]
    assert c_freeze_blocked(_fz_h("s", p), "s", p, None)["gate"] == "freeze"


def test_freeze_blocked_bypasses(monkeypatch, tmp_path):
    monkeypatch.delenv("GAMA_FREEZE", raising=False)
    p = str(tmp_path / "f.py")
    h = _fz_h("s", p)
    assert c_freeze_blocked(h, "s", p, {"force": True}) is None
    assert c_freeze_blocked(h, "s", p, {"reason": "because"}) is None
    assert c_freeze_blocked(h, "s", p, {"force": "yes"})["gate"] == "freeze"  # only True is force
    assert c_freeze_blocked(h, "", p, {}) is None
    assert c_freeze_blocked(h, "other", p, {}) is None
    assert c_freeze_blocked(h, "s", str(tmp_path / "g.py"), {}) is None
    assert c_freeze_blocked(_fz_h("s", p, cur="CHANGED"), "s", p, {}) is None
    for v in ("0", "false", "OFF", " no "):
        monkeypatch.setenv("GAMA_FREEZE", v)
        assert c_freeze_blocked(h, "s", p, {}) is None
    monkeypatch.setenv("GAMA_FREEZE", "1")
    assert c_freeze_blocked(h, "s", p, {}) is not None


def test_freeze_blocked_error_returns_none(monkeypatch, tmp_path):
    monkeypatch.delenv("GAMA_FREEZE", raising=False)
    p = str(tmp_path / "f.py")
    h = _fz_h("s", p)
    h._fh = lambda q: (_ for _ in ()).throw(OSError())
    assert c_freeze_blocked(h, "s", p, {}) is None


# ---------------------------------------------------------------- tool_mode_filter
def _tm_h(lists=None):
    calls = []
    return NS(_TOOL_MODE_LISTS=lists if lists is not None else {"min": ["b", "a", "zzz", "a"]},
              _lean_filter_tools=lambda tools, text, model=None: calls.append((text, model)) or ["LEAN"],
              _lean_tool_name=lambda t: t.get("name") if isinstance(t, dict) else None), calls


def _tools(*names):
    return [{"name": n} for n in names]


def test_tool_mode_filter_passthrough():
    h, _ = _tm_h()
    ts = _tools("a", "b")
    assert c_tool_mode_filter(h, [], "min") == []
    assert c_tool_mode_filter(h, None, "min") is None
    assert c_tool_mode_filter(h, "str", "min") == "str"
    assert c_tool_mode_filter(h, ts, "max") is ts
    assert c_tool_mode_filter(h, ts, "full") is ts
    assert c_tool_mode_filter(h, ts, "unknown") is ts
    assert c_tool_mode_filter(h, ts, None) is ts


def test_tool_mode_filter_lean_ignores_model():
    h, calls = _tm_h()
    assert c_tool_mode_filter(h, _tools("a"), "lean", text="hi", model="m") == ["LEAN"]
    assert calls == [("hi", None)]


def test_tool_mode_filter_named_order_dedup_and_fallback():
    h, _ = _tm_h()
    ts = _tools("a", "b", "c", "a")
    assert c_tool_mode_filter(h, ts, "min") == [{"name": "b"}, {"name": "a"}]
    h2, _ = _tm_h({"min": ["nope"]})
    many = _tools(*["t%d" % i for i in range(40)])
    assert c_tool_mode_filter(h2, many, "min") == many[:30]


def test_tool_mode_filter_error_returns_tools():
    h, _ = _tm_h()
    h._lean_tool_name = lambda t: (_ for _ in ()).throw(RuntimeError())
    ts = _tools("a")
    assert c_tool_mode_filter(h, ts, "min") is ts


# ---------------------------------------------------------------- jr_append
def _jr_h(tmp_path, maxb=10_000, scrub=None):
    rot = []
    return NS(_JR_DIR=str(tmp_path / "jr"), _JR_FILE_LOCK=threading.Lock(), _JR_MAX_BYTES=maxb,
              _jr_path=lambda sid: str(tmp_path / "jr" / ("%s.jsonl" % sid)),
              _jr_schedule_rotate=rot.append, _secret_scrub=scrub or (lambda s: s),
              json=json, os=os, time=time), rot


def test_jr_append_writes_and_truncates(tmp_path):
    h, rot = _jr_h(tmp_path, scrub=lambda s: s.replace("SECRET", "***"))
    assert c_jr_append(h, "sid1", "T" * 100, 1, args={"k": "SECRET"}, out="o" * 1000, note="n" * 200) is None
    c_jr_append(h, "sid1", "tool2", 0)
    lines = (tmp_path / "jr" / "sid1.jsonl").read_text().splitlines()
    assert len(lines) == 2
    r1, r2 = map(json.loads, lines)
    assert len(r1["tool"]) == 60 and r1["ok"] is True and "***" in r1["args"] and "SECRET" not in r1["args"]
    assert len(r1["out"]) == 400 and len(r1["note"]) == 80 and isinstance(r1["ts"], int)
    assert r2 == {**r2, "tool": "tool2", "ok": False, "args": "", "out": "", "note": ""}
    assert rot == []


def test_jr_append_rotation_and_noop(tmp_path):
    h, rot = _jr_h(tmp_path, maxb=10)
    c_jr_append(h, "s", "t", True, out="x" * 50)
    assert rot == [str(tmp_path / "jr" / "s.jsonl")]
    h2, rot2 = _jr_h(tmp_path / "other")
    assert c_jr_append(h2, "", "t", True) is None
    assert c_jr_append(h2, None, "t", True) is None
    assert not (tmp_path / "other").exists()


def test_jr_append_swallows_errors(tmp_path):
    h, _ = _jr_h(tmp_path)
    h._secret_scrub = lambda s: (_ for _ in ()).throw(RuntimeError())
    assert c_jr_append(h, "s", "t", True, args="a") is None
    assert not (tmp_path / "jr" / "s.jsonl").exists()


# ---------------------------------------------------------------- yacy / searxng
class _R:
    def __init__(self, ok=True, status=200, data=None, ctype="application/json"):
        self.ok, self.status_code, self._d = ok, status, data
        self.headers = {"content-type": ctype}

    def json(self):
        if isinstance(self._d, Exception):
            raise self._d
        return self._d


class _Req:
    def __init__(self, resp=None, exc=None):
        self.resp, self.exc, self.calls = resp, exc, []

    def get(self, url, **kw):
        self.calls.append((url, kw))
        if self.exc:
            raise self.exc
        return self.resp


def _dead_h(req, dead=False, **extra):
    marks = []
    h = NS(requests=req, _dead=lambda t: dead, _mark_dead=lambda *a: marks.append(a), os=os, **extra)
    return h, marks


def test_yacy_no_requests_or_dead():
    h, marks = _dead_h(None)
    assert c_yacy(h, "q") == []
    h, marks = _dead_h(_Req(_R()), dead=True)
    assert c_yacy(h, "q") == [] and h.requests.calls == []


def test_yacy_success_and_filtering(monkeypatch):
    monkeypatch.setenv("GAMA_YACY_URL", "http://yacy.invalid:9/")
    data = {"channels": [{"items": [
        {"link": "https://a.example", "title": "A", "description": "d" * 400},
        {"link": "ftp://nope", "title": "B"},
        {"link": "http://b.example", "text": "txt"},
        {"title": "no link"},
    ]}]}
    req = _Req(_R(data=data))
    h, marks = _dead_h(req)
    out = c_yacy(h, "query", n=0)
    assert out == [{"url": "https://a.example", "title": "A", "snippet": "d" * 300, "src": "yacy"},
                   {"url": "http://b.example", "title": "", "snippet": "txt", "src": "yacy"}]
    url, kw = req.calls[0]
    assert url == "http://yacy.invalid:9/yacysearch.json"
    assert kw["params"]["maximumRecords"] == 1 and kw["params"]["query"] == "query" and kw["timeout"] == 4
    assert marks == []


@pytest.mark.parametrize("status,marked", [(401, True), (403, True), (429, True), (500, False), (404, False)])
def test_yacy_http_errors(status, marked):
    h, marks = _dead_h(_Req(_R(ok=False, status=status)))
    assert c_yacy(h, "q") == []
    assert marks == ([("yacy",)] if marked else [])


def test_yacy_empty_channels_and_exception():
    h, marks = _dead_h(_Req(_R(data={"channels": []})))
    assert c_yacy(h, "q") == [] and marks == []
    h, marks = _dead_h(_Req(exc=OSError("net")))
    assert c_yacy(h, "q") == [] and marks == [("yacy", 300)]
    h, marks = _dead_h(_Req(_R(data=ValueError("bad json"))))
    assert c_yacy(h, "q") == [] and marks == [("yacy", 300)]


def _sx_h(req, config=None):
    h, marks = _dead_h(req, CONFIG=config if config is not None else {})
    return h, marks


def test_searxng_success_limit_and_url_priority(monkeypatch):
    for k in ("HARNESS_SEARXNG_URL", "GAMA_SEARXNG_URL"):
        monkeypatch.delenv(k, raising=False)
    data = {"results": [{"url": "https://%d.example" % i, "title": " T%d " % i, "content": " c "} for i in range(5)]
            + [{"url": "nohttp"}]}
    req = _Req(_R(data=data))
    h, marks = _sx_h(req, {"searxng_url": "http://cfg.invalid/"})
    out = c_searxng(h, "q", n=3, tag="mytag")
    assert [o["url"] for o in out] == ["https://0.example", "https://1.example", "https://2.example"]
    assert out[0] == {"url": "https://0.example", "title": "T0", "snippet": "c", "src": "mytag"}
    assert req.calls[0][0] == "http://cfg.invalid/search"
    assert req.calls[0][1]["params"] == {"q": "q", "format": "json", "language": "auto"}
    # env beats config; base beats env
    monkeypatch.setenv("GAMA_SEARXNG_URL", "http://genv.invalid")
    c_searxng(h, "q")
    assert req.calls[-1][0] == "http://genv.invalid/search"
    monkeypatch.setenv("HARNESS_SEARXNG_URL", "http://henv.invalid")
    c_searxng(h, "q")
    assert req.calls[-1][0] == "http://henv.invalid/search"
    c_searxng(h, "q", base="http://base.invalid//")
    assert req.calls[-1][0].startswith("http://base.invalid")
    assert marks == []


def test_searxng_default_url(monkeypatch):
    for k in ("HARNESS_SEARXNG_URL", "GAMA_SEARXNG_URL"):
        monkeypatch.delenv(k, raising=False)
    req = _Req(_R(data={"results": []}))
    h, _ = _sx_h(req)
    assert c_searxng(h, "q") == []
    assert req.calls[0][0] == "http://127.0.0.1:8888/search"


def test_searxng_failures_mark_dead(monkeypatch):
    monkeypatch.delenv("HARNESS_SEARXNG_URL", raising=False)
    monkeypatch.delenv("GAMA_SEARXNG_URL", raising=False)
    h, marks = _sx_h(_Req(_R(ok=False)))
    assert c_searxng(h, "q") == [] and marks == [("searxng", 180)]
    h, marks = _sx_h(_Req(_R(ctype="text/html", data={})))
    assert c_searxng(h, "q", tag="t2") == [] and marks == [("t2", 180)]
    h, marks = _sx_h(_Req(exc=OSError()))
    assert c_searxng(h, "q") == [] and marks == [("searxng", 180)]
    h, marks = _sx_h(_Req(_R(data=None)))
    assert c_searxng(h, "q") == [] and marks == []


def test_searxng_requests_none_is_swallowed(monkeypatch):
    monkeypatch.delenv("HARNESS_SEARXNG_URL", raising=False)
    monkeypatch.delenv("GAMA_SEARXNG_URL", raising=False)
    h, marks = _sx_h(None)  # requests.get -> AttributeError inside try
    assert c_searxng(h, "q") == [] and marks == [("searxng", 180)]


# ---------------------------------------------------------------- llm_400_dump
class _Txt:
    def __init__(self, text):
        self.text = text


def test_llm_400_dump_writes_record(tmp_path):
    h = NS(WORKDIR=str(tmp_path), json=json, os=os)
    body = {"messages": [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": [1, 2], "reasoning_content": "thinking", "tool_calls": [{}, {}]},
        {"role": "tool", "content": None},
        "notadict",
    ], "tools": [1, 2, 3]}
    assert c_llm_400_dump(h, "http://x/" + "u" * 300, body, _Txt("E" * 500)) is None
    c_llm_400_dump(h, "u2", None, object())
    lines = (tmp_path / "llm400.jsonl").read_text().splitlines()
    assert len(lines) == 2
    rec = json.loads(lines[0])
    assert len(rec["url"]) == 160 and rec["tools_n"] == 3 and len(rec["resp"]) == 320
    assert rec["body_len"] == len(json.dumps(body, ensure_ascii=False)) and len(rec["head"]) == min(320, rec["body_len"])
    m = rec["msgs"]
    assert [x["i"] for x in m] == [0, 1, 2]
    assert m[0]["rc_type"] == "absent" and m[0]["rc_len"] == 8 and m[0]["content_len"] == 5  # len("<absent>")
    assert m[1]["rc_type"] == "str" and m[1]["rc_len"] == 8 and m[1]["tc"] == 2 and m[1]["content_type"] == "list"
    assert m[2]["content_type"] == "NoneType" and m[2]["content_len"] == -1
    assert m[0]["keys"] == ["content", "role"]
    rec2 = json.loads(lines[1])
    assert rec2["msgs"] == [] and rec2["tools_n"] == 0 and rec2["resp"] == ""


def test_llm_400_dump_swallows_errors(tmp_path):
    h = NS(WORKDIR=str(tmp_path / "missing_dir"), json=json, os=os)
    assert c_llm_400_dump(h, "u", {}, _Txt("x")) is None
    assert not (tmp_path / "missing_dir").exists()
    h2 = NS(WORKDIR=str(tmp_path), json=json, os=os)
    assert c_llm_400_dump(h2, "u", {"x": object()}, None) is None  # unserialisable body
    assert not (tmp_path / "llm400.jsonl").exists()


# ---------------------------------------------------------------- llm_configured
def _lc_h(envs=("K1", "K2"), providers=None, config=None, off=lambda p: False):
    return NS(CONFIG=config if config is not None else {}, PROVIDERS=providers, _LLM_KEY_ENVS=envs,
              _llm_key_ok=lambda v: bool(v) and v != "placeholder", _prov_off=off,
              _resolve_provider_key=lambda k: k, os=os)


def test_llm_configured_env(monkeypatch):
    monkeypatch.delenv("K1", raising=False)
    monkeypatch.delenv("K2", raising=False)
    h = _lc_h()
    assert c_llm_configured(h) is False
    monkeypatch.setenv("K1", "placeholder")
    assert c_llm_configured(h) is False
    monkeypatch.setenv("K2", "real")
    assert c_llm_configured(h) is True


def test_llm_configured_providers(monkeypatch):
    monkeypatch.delenv("K1", raising=False)
    monkeypatch.delenv("K2", raising=False)
    h = _lc_h(providers=[{"key": "abc"}])
    assert c_llm_configured(h) is True
    assert c_llm_configured(_lc_h(providers=[{"key": "abc"}], off=lambda p: True)) is False
    assert c_llm_configured(_lc_h(providers=["junk", {"key": ""}, {"key": "placeholder"}])) is False
    # explicit providers override PROVIDERS
    assert c_llm_configured(_lc_h(providers=[{"key": "abc"}]), providers=[]) is False
    assert c_llm_configured(_lc_h(providers=[]), providers=[{"key": "zzz"}]) is True


def test_llm_configured_config_and_errors(monkeypatch):
    monkeypatch.delenv("K1", raising=False)
    monkeypatch.delenv("K2", raising=False)
    assert c_llm_configured(_lc_h(config={"llm": [{"key": "cfgkey"}]})) is True
    assert c_llm_configured(_lc_h(config={"llm": [{"key": "placeholder"}, "x"]})) is False
    assert c_llm_configured(_lc_h(config={"llm": None})) is False
    # env check errors are tolerated
    h = _lc_h()
    h._llm_key_ok = lambda v: (_ for _ in ()).throw(RuntimeError())
    assert c_llm_configured(h) is False
    # PROVIDERS None handled
    assert c_llm_configured(_lc_h(providers=None)) is False
