"""Batch 130 group B: extracted helper functions (fakes/temp only)."""
import contextvars
import gzip
import importlib
import inspect
import json
import os
import re
import sys
import threading
import time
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


# (harness name, module, core alias in harness, sample args, expected default kwargs)
SPECS = [
    ("_sid_worktree_set", "gama_core.sessions.sid_worktree_set", "_sid_worktree_set_core", ("s", "/w"),
     {"branch": "", "repo": "", "name": ""}),
    ("_get_cur_text", "gama_core.runtime.get_cur_text", "_get_cur_text_core", (), {}),
    ("_set_cur_decision", "gama_core.agent.set_cur_decision", "_set_cur_decision_core", ({"a": 1},), {"sid": None}),
    ("_mcp_reset", "gama_core.mcp.mcp_reset", "_mcp_reset_core", (), {"reason": ""}),
    ("_udiff_hunks", "gama_core.text.udiff_hunks", "_udiff_hunks_core", ("p",), {}),
    ("_jr_tail", "gama_core.storage.jr_tail", "_jr_tail_core", ("s",), {"n": 8}),
    ("_jr_schedule_rotate", "gama_core.storage.jr_schedule_rotate", "_jr_schedule_rotate_core", ("/p",), {}),
    ("checkpoint_list", "gama_core.storage.checkpoint_list", "checkpoint_list_core", (), {}),
    ("fleet_shell", "gama_core.integrations.fleet_shell", "fleet_shell_core", ("n", "ls"), {"timeout": 200}),
    ("wa_send", "gama_core.integrations.wa_send", "wa_send_core", ("1", "t"), {"sender": None}),
    ("_stream_turn_abort", "gama_core.runtime.stream_turn_abort", "_stream_turn_abort_core", ("s",), {}),
    ("_provider_public", "gama_core.llm.provider_public", "_provider_public_core", ({"name": "x"},), {"active": False}),
    ("_unknown_sku_guard", "gama_core.business.unknown_sku_guard", "_unknown_sku_guard_core", ("a", "b"), {}),
    ("_plan_open_items", "gama_core.agent.plan_open_items", "_plan_open_items_core", ("s", {}), {}),
    ("_ui_gzip", "gama_core.runtime.ui_gzip", "_ui_gzip_core", ("a.js", b"x"), {}),
]
IDS = [s[0] for s in SPECS]


def _fake(**kw):
    return types.SimpleNamespace(**kw)


def _mod(path):
    return importlib.import_module(path)


# ---------- signature / defaults ----------

@pytest.mark.parametrize("name,path,alias,args,defaults", SPECS, ids=IDS)
def test_package_signature(name, path, alias, args, defaults):
    fn = getattr(_mod(path), name)
    params = list(inspect.signature(fn).parameters.values())
    assert params[0].name == "harness"
    got = {p.name: p.default for p in params if p.default is not inspect._empty}
    assert got == defaults


@pytest.mark.parametrize("name,path,alias,args,defaults", SPECS, ids=IDS)
def test_wrapper_defaults_preserved(name, path, alias, args, defaults):
    w = inspect.signature(getattr(_harness(), name))
    got = {p.name: p.default for p in w.parameters.values() if p.default is not inspect._empty}
    assert got == defaults


# ---------- wrapper forwarding ----------

@pytest.mark.parametrize("name,path,alias,args,defaults", SPECS, ids=IDS)
def test_wrapper_forwards_harness(name, path, alias, args, defaults, monkeypatch):
    h = _harness()
    if not hasattr(h, alias):
        pytest.skip("core alias %s gated/absent" % alias)
    seen = {}

    def rec(harness, *a, **k):
        seen["h"], seen["a"], seen["k"] = harness, a, k
        return "SENT"

    monkeypatch.setattr(h, alias, rec)
    assert getattr(h, name)(*args) == "SENT"
    assert seen["h"] is sys.modules[h.__name__]
    assert seen["a"] == args
    assert seen["k"] == defaults


@pytest.mark.parametrize("name,path,alias,args,defaults", SPECS, ids=IDS)
def test_wrapper_core_is_package_function(name, path, alias, args, defaults):
    h = _harness()
    if not hasattr(h, alias):
        pytest.skip("core alias gated/absent")
    assert getattr(h, alias) is getattr(_mod(path), name)


# ---------- eager AttributeError on incomplete harness ----------

EAGER = [
    ("_sid_worktree_set", ("s", "/w")),
    ("_get_cur_text", ()),
    ("_set_cur_decision", ({},)),
    ("_mcp_reset", ()),
    ("_udiff_hunks", ("p",)),
    ("_jr_tail", ("s",)),
    ("_jr_schedule_rotate", ("/p",)),
    ("checkpoint_list", ()),
    ("fleet_shell", ("n", "c")),
    ("wa_send", ("1", "t")),
    ("_stream_turn_abort", ("s",)),
    ("_provider_public", ({},)),
    ("_unknown_sku_guard", ("a", "b")),
    ("_plan_open_items", ("s", {})),
    ("_ui_gzip", ("n", b"")),
]
_PATHS = {s[0]: s[1] for s in SPECS}


@pytest.mark.parametrize("name,args", EAGER, ids=[e[0] for e in EAGER])
def test_bad_harness_attribute_error(name, args):
    fn = getattr(_mod(_PATHS[name]), name)
    with pytest.raises(AttributeError):
        fn(_fake(), *args)


# ---------- _sid_worktree_set ----------

def _wt_h(fail=False):
    st = {"loads": 0, "saves": 0}

    def load():
        st["loads"] += 1
        if fail:
            raise RuntimeError("x")

    def save():
        st["saves"] += 1

    return _fake(_SID_WORKTREE={}, _WORKTREE_LOCK=threading.RLock(), _wt_disk_load=load, _wt_disk_save=save), st


def test_wt_set_and_clear():
    from gama_core.sessions.sid_worktree_set import _sid_worktree_set as f
    h, st = _wt_h()
    assert f(h, "s1", "/w", branch="b", repo="r", name="n") is True
    assert h._SID_WORKTREE["s1"] == {"path": "/w", "branch": "b", "repo": "r", "name": "n"}
    assert (st["loads"], st["saves"]) == (1, 1)
    assert f(h, "s1", "") is True
    assert "s1" not in h._SID_WORKTREE
    assert f(h, None, None) is True


def test_wt_set_none_fields_and_cap():
    from gama_core.sessions.sid_worktree_set import _sid_worktree_set as f
    h, _ = _wt_h()
    f(h, "s", "/w", branch=None, repo=None, name=None)
    assert h._SID_WORKTREE["s"]["branch"] == ""
    h._SID_WORKTREE.update({"k%d" % i: {} for i in range(2100)})
    assert f(h, "new", "/n") is True
    assert len(h._SID_WORKTREE) == 2000
    assert "new" in h._SID_WORKTREE


def test_wt_set_error_returns_false():
    from gama_core.sessions.sid_worktree_set import _sid_worktree_set as f
    h, _ = _wt_h(fail=True)
    assert f(h, "s", "/w") is False


# ---------- _get_cur_text ----------

def _txt_h(**kw):
    d = dict(_CUR_SID_V=contextvars.ContextVar("sid_b130", default=""),
             _CUR_TEXT_V=contextvars.ContextVar("txt_b130", default=""),
             _CUR_TEXT_BY_SID={}, _CUR_TEXT_LAST=["", 0, ""], time=time)
    d.update(kw)
    return _fake(**d)


def test_cur_text_paths():
    from gama_core.runtime.get_cur_text import _get_cur_text as f
    h = _txt_h()
    assert f(h) == ""
    h._CUR_TEXT_V.set("direct")
    assert f(h) == "direct"
    h._CUR_TEXT_V.set("")
    h._CUR_SID_V.set("s")
    h._CUR_TEXT_BY_SID["s"] = ("bysid", time.time())
    assert f(h) == "bysid"
    h._CUR_TEXT_BY_SID["s"] = ("old", time.time() - 500)
    h._CUR_TEXT_LAST[:] = ["last", time.time(), "other"]
    assert f(h) == ""
    h._CUR_TEXT_LAST[:] = ["last", time.time(), "s"]
    assert f(h) == "last"


def test_cur_text_last_fallback_no_sid_and_short_last_and_stale():
    from gama_core.runtime.get_cur_text import _get_cur_text as f
    h = _txt_h()
    h._CUR_TEXT_LAST[:] = ["l", time.time()]
    assert f(h) == "l"
    h._CUR_TEXT_LAST[:] = ["l", time.time() - 121, ""]
    assert f(h) == ""


def test_cur_text_errors_swallowed():
    from gama_core.runtime.get_cur_text import _get_cur_text as f
    h = _txt_h(_CUR_TEXT_LAST=[])
    assert f(h) == ""


# ---------- _set_cur_decision ----------

def _dec_h():
    return _fake(_CUR_DECISION_BY_SID={}, _CUR_DECISION_LAST=[None, 0, ""],
                 _CUR_DECISION_V=contextvars.ContextVar("dec_b130", default=None),
                 _CUR_SID_V=contextvars.ContextVar("dsid_b130", default=""), time=time)


def test_set_decision_basic():
    from gama_core.agent.set_cur_decision import _set_cur_decision as f
    h = _dec_h()
    env = {"k": 1}
    assert f(h, env, sid="s") is None
    assert h._CUR_DECISION_V.get() is env
    assert h._CUR_DECISION_LAST[0] is env and h._CUR_DECISION_LAST[2] == "s"
    assert h._CUR_DECISION_BY_SID["s"][0] is env


def test_set_decision_sid_from_contextvar_and_empty():
    from gama_core.agent.set_cur_decision import _set_cur_decision as f
    h = _dec_h()
    h._CUR_SID_V.set("cv")
    f(h, {"a": 1})
    assert "cv" in h._CUR_DECISION_BY_SID
    h2 = _dec_h()
    f(h2, {"a": 1})
    assert h2._CUR_DECISION_BY_SID == {}


def test_set_decision_non_dict_only_sets_var():
    from gama_core.agent.set_cur_decision import _set_cur_decision as f
    h = _dec_h()
    f(h, "str", sid="s")
    assert h._CUR_DECISION_V.get() == "str"
    assert h._CUR_DECISION_LAST[0] is None


def test_set_decision_prune_over_500():
    from gama_core.agent.set_cur_decision import _set_cur_decision as f
    h = _dec_h()
    for i in range(500):
        h._CUR_DECISION_BY_SID["o%d" % i] = ({}, float(i))
    f(h, {"n": 1}, sid="new")
    assert len(h._CUR_DECISION_BY_SID) == 501 - 200
    assert "new" in h._CUR_DECISION_BY_SID and "o0" not in h._CUR_DECISION_BY_SID


# ---------- _mcp_reset ----------

class _Mgr:
    def __init__(self, n=3, boom=False):
        self.n, self.boom, self.stopped = n, boom, 0

    def stop(self):
        self.stopped += 1
        if self.boom:
            raise RuntimeError("bang")
        return self.n


def _mcp_h(old):
    logs = []
    return _fake(_MCPM=[old], _MCPM_LOCK=threading.Lock(),
                 _mcp_is_mgr=lambda o: isinstance(o, _Mgr),
                 log=lambda *a, **k: logs.append(a)), logs


def test_mcp_reset_stops_old():
    from gama_core.mcp.mcp_reset import _mcp_reset as f
    m = _Mgr()
    h, logs = _mcp_h(m)
    assert f(h, reason="why") is m
    assert m.stopped == 1 and h._MCPM[0] is None
    assert "why" in logs[0][0] and "3" in logs[0][0]
    assert f(h) is None
    assert m.stopped == 1


def test_mcp_reset_none_and_stop_error():
    from gama_core.mcp.mcp_reset import _mcp_reset as f
    h, logs = _mcp_h(None)
    assert f(h) is None and logs == []
    m = _Mgr(boom=True)
    h, logs = _mcp_h(m)
    assert f(h) is m
    assert logs[0][1] == "error" and "bang" in logs[0][0]


# ---------- _udiff_hunks ----------

PATCH = "--- a/x.py\n+++ b/x.py\n@@ -1,2 +1,2 @@\n-a\n+b\n c\n@@ -10 +10 @@\n-z\n+y\n"


def test_udiff_hunks():
    from gama_core.text.udiff_hunks import _udiff_hunks as f
    h = _fake(_re=re)
    out = f(h, PATCH)
    assert [o["idx"] for o in out] == [1, 2]
    assert out[0]["file"] == "x.py"
    assert out[0]["header"].startswith("@@ -1,2")
    assert out[0]["lines"] == 4
    assert out[1]["lines"] == 3


def test_udiff_hunks_boundaries():
    from gama_core.text.udiff_hunks import _udiff_hunks as f
    h = _fake(_re=re)
    assert f(h, "") == [] and f(h, None) == [] and f(h, "no hunks here") == []
    out = f(h, "--- a/only.txt\n@@ -1 +1 @@\n+x")
    assert out[0]["file"] == "only.txt"
    assert f(h, "@@ -1 +1 @@\n+x")[0]["file"] == ""
    big = "+++ b/f\n@@ h\n" + "\n".join("l" * 100 for _ in range(20))
    p = f(h, big)[0]["preview"]
    assert len(p) <= 400 and p.count("\n") <= 7


def test_udiff_hunks_bad_re_swallowed():
    from gama_core.text.udiff_hunks import _udiff_hunks as f
    assert f(_fake(_re=_fake()), "@@ x") == []


# ---------- _jr_tail ----------

def test_jr_tail(tmp_path):
    from gama_core.storage.jr_tail import _jr_tail as f
    p = tmp_path / "j.jsonl"
    rows = [json.dumps({"tool": "t%d" % i, "args": {"a": i}, "ok": True, "out": "o" * 200}) for i in range(10)]
    rows.insert(5, "not json")
    p.write_text("\n".join(rows) + "\n", encoding="utf-8")
    h = _fake(_jr_path=lambda sid: str(p), json=json, os=os)
    out = f(h, "s", n=3).splitlines()
    assert len(out) == 3 and out[-1].startswith("- t9 ")
    assert "ok=True" in out[0]
    assert len(out[0].split("| ", 1)[1]) == 140
    assert len(f(h, "s").splitlines()) == 7  # 8 raw lines incl. one invalid JSON line skipped
    assert "t0" not in f(h, "s")


def test_jr_tail_missing_and_errors(tmp_path):
    from gama_core.storage.jr_tail import _jr_tail as f
    h = _fake(_jr_path=lambda s: str(tmp_path / "none"), json=json, os=os)
    assert f(h, "s") == ""
    (tmp_path / "e").write_text("{}\n")
    h2 = _fake(_jr_path=lambda s: str(tmp_path / "e"), json=json, os=os)
    assert f(h2, "s", n="bad") == ""
    assert isinstance(f(h2, "s", n=1), str)


# ---------- _jr_schedule_rotate ----------

def _rot_h(calls):
    ev = threading.Event()

    def rot(p):
        calls.append(p)
        ev.set()
    return _fake(_JR_LOCK=threading.Lock(), _JR_ROT_PENDING=set(), _jr_rotate=rot, threading=threading), ev


def test_jr_schedule_rotate_starts_and_dedups():
    from gama_core.storage.jr_schedule_rotate import _jr_schedule_rotate as f
    calls = []
    h, ev = _rot_h(calls)
    assert f(h, "/p") is True
    assert ev.wait(2) and calls == ["/p"]
    assert f(h, "/p") is False
    assert f(h, "/q") is True


def test_jr_schedule_rotate_busy_lock_and_thread_failure():
    from gama_core.storage.jr_schedule_rotate import _jr_schedule_rotate as f
    h, _ = _rot_h([])
    h._JR_LOCK.acquire()
    try:
        assert f(h, "/p") is False
    finally:
        h._JR_LOCK.release()
    assert h._JR_ROT_PENDING == set()

    class T:
        def Thread(self, **k):
            raise RuntimeError("no threads")
    h2, _ = _rot_h([])
    h2.threading = T()
    assert f(h2, "/p") is False
    assert h2._JR_ROT_PENDING == set()


# ---------- checkpoint_list ----------

def test_checkpoint_list(tmp_path):
    from gama_core.storage.checkpoint_list import checkpoint_list as f
    d = tmp_path / "ck"
    h = _fake(CHECK_DIR=str(d), os=os)
    r = f(h)
    assert r == {"ok": True, "checkpoints": []} and d.is_dir()
    (d / "ck_1.tar.gz").write_bytes(b"abc")
    (d / "ck_1.tar.gz.label").write_text(" hello \n")
    (d / "ck_2.tar.gz").write_bytes(b"")
    (d / "other.txt").write_text("x")
    (d / "ck_3.tar.gz.label").write_text("x")
    r = f(h)
    ids = [c["id"] for c in r["checkpoints"]]
    assert ids == ["ck_2.tar.gz", "ck_1.tar.gz"]
    c1 = r["checkpoints"][1]
    assert c1["bytes"] == 3 and c1["label"] == "hello" and c1["ts"] > 0


def test_checkpoint_list_cap_and_error(tmp_path):
    from gama_core.storage.checkpoint_list import checkpoint_list as f
    d = tmp_path / "ck"
    d.mkdir()
    for i in range(25):
        (d / ("ck_%02d.tar.gz" % i)).write_bytes(b"x")
    r = f(_fake(CHECK_DIR=str(d), os=os))
    assert len(r["checkpoints"]) == 20 and r["checkpoints"][0]["id"] == "ck_24.tar.gz"
    fpath = tmp_path / "afile"
    fpath.write_text("x")
    r = f(_fake(CHECK_DIR=str(fpath / "sub"), os=os))
    assert r["ok"] is False and r["err"]


# ---------- fleet_shell ----------

def _fs_h(local, requests=None, config=None, hc=None):
    return _fake(CONFIG=config or {}, _is_local_target=lambda n: local,
                 hc=hc or (lambda cmd, timeout=0: {"ok": True, "out": "O:" + cmd, "t": timeout}),
                 os=os, requests=requests)


def test_fleet_shell_local():
    from gama_core.integrations.fleet_shell import fleet_shell as f
    r = f(_fs_h(True), "me", "ls -l", timeout=5)
    assert r == {"ok": True, "out": "O:shell ls -l", "node": "me", "err": ""}
    r = f(_fs_h(False), "", "x")
    assert r["out"] == "O:shell x"
    r = f(_fs_h(True, hc=lambda c, timeout=0: {"ok": False, "err": "bad"}), "n", "x")
    assert r["ok"] is False and r["err"] == "bad"


def test_fleet_shell_no_requests():
    from gama_core.integrations.fleet_shell import fleet_shell as f
    r = f(_fs_h(False, requests=None), "n", "c")
    assert r == {"ok": False, "err": "requests is not installed"}


class _Resp:
    def __init__(self, j, bad=False):
        self.j, self.bad = j, bad

    def raise_for_status(self):
        if self.bad:
            raise RuntimeError("500")

    def json(self):
        return self.j


def test_fleet_shell_remote_fake_requests(monkeypatch):
    from gama_core.integrations.fleet_shell import fleet_shell as f
    monkeypatch.delenv("GAMA_HC_TOKEN", raising=False)
    cap = {}

    def post(url, json=None, timeout=None):
        cap.update(url=url, json=json, timeout=timeout)
        return _Resp({"results": {"n1": {"ok": True, "out": "hi"}}})
    h = _fs_h(False, requests=_fake(post=post), config={"fleet_most": "http://fake/f", "hc_tok": "T"})
    r = f(h, "n1", "uptime", timeout=9)
    assert r == {"ok": True, "out": "hi", "node": "n1", "err": ""}
    assert cap == {"url": "http://fake/f", "json": {"to": "n1", "cmd": "shell uptime", "tok": "T"}, "timeout": 9}
    monkeypatch.setenv("GAMA_HC_TOKEN", "ENV")
    f(h, "n1", "x")
    assert cap["json"]["tok"] == "ENV"
    r = f(h, "missing", "x")
    assert r["ok"] is False and r["out"] == ""
    h2 = _fs_h(False, requests=_fake(post=lambda *a, **k: _Resp({}, bad=True)))
    r = f(h2, "n", "c")
    assert r["ok"] is False and "fleet(n)" in r["err"]


def test_fleet_shell_default_url():
    from gama_core.integrations.fleet_shell import fleet_shell as f
    cap = {}

    def post(url, **k):
        cap["u"] = url
        return _Resp({})
    f(_fs_h(False, requests=_fake(post=post)), "n", "c")
    assert cap["u"] == "http://127.0.0.1:7200/fleet"


# ---------- wa_send ----------

def _wa_h(requests, guard=(True, "")):
    return _fake(_wa_base=lambda: "http://wa", _wa_chatid=lambda n: str(n) + "@c.us",
                 _wa_guard=lambda n, s: guard, _wa_headers=lambda: {"H": "1"},
                 _wa_session=lambda: "sess", requests=requests)


def test_wa_send_gates():
    from gama_core.integrations.wa_send import wa_send as f
    assert f(_wa_h(None), "1", "t") == {"ok": False, "err": "requests is not installed"}
    rq = _fake(post=lambda *a, **k: pytest.fail("no network"))
    assert f(_wa_h(rq), "1", "   ") == {"ok": False, "err": "empty text"}
    assert f(_wa_h(rq), "1", None)["err"] == "empty text"
    assert f(_wa_h(rq, guard=(False, "blocked")), "1", "t") == {"ok": False, "err": "blocked"}


def test_wa_send_fake_post():
    from gama_core.integrations.wa_send import wa_send as f
    cap = {}

    class R:
        ok = True
        status_code = 200
        text = ""

    def post(url, headers=None, json=None, timeout=None):
        cap.update(url=url, headers=headers, json=json, timeout=timeout)
        return R()
    assert f(_wa_h(_fake(post=post)), "387", "  hi  ") == {"ok": True, "to": "387@c.us"}
    assert cap["url"] == "http://wa/api/sendText" and cap["timeout"] == 30
    assert cap["json"] == {"session": "sess", "chatId": "387@c.us", "text": "hi"}

    class Bad(R):
        ok = False
        status_code = 503
        text = "x" * 500
    r = f(_wa_h(_fake(post=lambda *a, **k: Bad())), "1", "t")
    assert r["ok"] is False and r["err"].startswith("http 503 ") and len(r["err"]) == len("http 503 ") + 150

    def boom(*a, **k):
        raise RuntimeError("down")
    r = f(_wa_h(_fake(post=boom)), "1", "t")
    assert r == {"ok": False, "err": "wa_send: down"}


# ---------- _stream_turn_abort ----------

def test_stream_abort_calls_all_and_strips():
    from gama_core.runtime.stream_turn_abort import _stream_turn_abort as f
    calls = []
    h = _fake(_cancel_sid_io=lambda s: calls.append(("io", s)),
              _deadline_mark=lambda s: calls.append(("dl", s)),
              _stop_flag_set=lambda s: calls.append(("st", s)))
    assert f(h, "  abc ") is None
    assert calls == [("st", "abc"), ("dl", "abc"), ("io", "abc")]


def test_stream_abort_empty_and_failures():
    from gama_core.runtime.stream_turn_abort import _stream_turn_abort as f
    calls = []

    def rec(tag, boom=False):
        def g(s):
            calls.append(tag)
            if boom:
                raise RuntimeError(tag)
        return g
    h = _fake(_cancel_sid_io=rec("io"), _deadline_mark=rec("dl"), _stop_flag_set=rec("st"))
    f(h, "")
    f(h, None)
    f(h, "   ")
    assert calls == []
    h = _fake(_cancel_sid_io=rec("io"), _deadline_mark=rec("dl", True), _stop_flag_set=rec("st", True))
    f(h, "s")
    assert calls == ["st", "dl", "io"]


# ---------- _provider_public ----------

def _pp_h(ok=True):
    return _fake(_llm_key_ok=lambda k: ok and bool(k), _resolve_provider_key=lambda k: k)


def test_provider_public_defaults():
    from gama_core.llm.provider_public import _provider_public as f
    r = f(_pp_h(), {})
    assert r == {"name": "provider", "base": "", "model": "", "tier": "main", "enabled": True,
                 "key_set": False, "active": False, "api": ""}


def test_provider_public_full_and_api_fallback():
    from gama_core.llm.provider_public import _provider_public as f
    p = {"name": "a", "base": "b", "model": "m", "tier": "fast", "enabled": False, "key": "k", "api": " GEMINI "}
    r = f(_pp_h(), p, active=True)
    assert r["api"] == "gemini" and r["enabled"] is False and r["key_set"] and r["active"] is True
    assert "key" not in r
    assert f(_pp_h(), {"api": "weird", "kind": "Anthropic"})["api"] == "anthropic"
    assert f(_pp_h(), {"api": "weird", "kind": "nope"})["api"] == ""
    assert f(_pp_h(), {"enabled": None})["enabled"] is True
    assert f(_pp_h(ok=False), {"key": "k"})["key_set"] is False


def test_provider_public_non_dict_errors():
    from gama_core.llm.provider_public import _provider_public as f
    with pytest.raises(AttributeError):
        f(_pp_h(), None)


# ---------- _unknown_sku_guard ----------

def _sku(say, text):
    from gama_core.business.unknown_sku_guard import _unknown_sku_guard as f
    return f(_fake(_re=re), say, text)


def test_sku_guard_strips_prices():
    out = _sku("Artikl ne postoji, ali slican kosta 12,50 KM i 3 BAM.", "Koliko kosta artikl X?")
    assert "KM" not in out and "BAM" not in out and out.count("[bez cijene]") == 2


def test_sku_guard_passthrough():
    say = "Artikl ne postoji, 12 KM"
    assert _sku(say, "bok") == say
    assert _sku(say, "koliko je sati") == say
    assert _sku("Ima artikl 12 KM", "Koliko kosta artikl") == "Ima artikl 12 KM"
    assert _sku(say, "koliko kosta fajl artikl") == say
    assert _sku("ne postoji /tmp/x 5 KM", "cijena artikl") == "ne postoji /tmp/x 5 KM"
    assert _sku(None, None) == ""


def test_sku_guard_error_returns_say():
    from gama_core.business.unknown_sku_guard import _unknown_sku_guard as f
    assert f(_fake(_re=_fake()), "orig", "t") == "orig"


# ---------- _plan_open_items ----------

def _po_h(items):
    return _fake(_COMPLETE_CLAIM_RE=re.compile(r"gotovo|done", re.I),
                 _todo_read=lambda sid: {"items": items}, os=os)


ITEMS = [{"text": "a", "done": True}, {"text": "b" * 100, "done": False}, {"text": "c"}]


def test_plan_open_items_positive(monkeypatch):
    from gama_core.agent.plan_open_items import _plan_open_items as f
    monkeypatch.delenv("GAMA_PLAN_OPEN", raising=False)
    for eng in ("agent", "code_mode"):
        r = f(_po_h(ITEMS), "s", {"engine": eng, "say": "Sve je GOTOVO"})
        assert r == ["b" * 70, "c"]


def test_plan_open_items_negative(monkeypatch):
    from gama_core.agent.plan_open_items import _plan_open_items as f
    monkeypatch.delenv("GAMA_PLAN_OPEN", raising=False)
    h = _po_h(ITEMS)
    assert f(h, "s", {"engine": "chat", "say": "done"}) == []
    assert f(h, "s", {"engine": "agent", "say": "radim"}) == []
    assert f(_po_h([{"text": "x", "done": True}]), "s", {"engine": "agent", "say": "done"}) == []
    assert f(_po_h([]), "s", {"engine": "agent", "say": "done"}) == []
    assert f(h, "s", None) == []


def test_plan_open_items_env_off_and_cap(monkeypatch):
    from gama_core.agent.plan_open_items import _plan_open_items as f
    o = {"engine": "agent", "say": "done"}
    for v in ("0", "false", "OFF", " no "):
        monkeypatch.setenv("GAMA_PLAN_OPEN", v)
        assert f(_po_h(ITEMS), "s", o) == []
    monkeypatch.setenv("GAMA_PLAN_OPEN", "1")
    many = [{"text": str(i)} for i in range(9)]
    assert len(f(_po_h(many), "s", o)) == 5


# ---------- _ui_gzip ----------

def test_ui_gzip_compress_cache_and_errors(tmp_path):
    from gama_core.runtime.ui_gzip import _ui_gzip as f
    (tmp_path / "a.js").write_bytes(b"x")
    cache = {}
    h = _fake(_UI_DIR=str(tmp_path), _UI_GZ_CACHE=cache, os=os)
    data = b"hello" * 100
    b1 = f(h, "a.js", data)
    assert gzip.decompress(b1) == data and len(cache) == 1
    assert f(h, "a.js", b"DIFFERENT") is b1
    assert f(h, "missing.js", data) is None
    (tmp_path / "a.js").write_bytes(b"xy")
    b2 = f(h, "a.js", b"new")
    assert gzip.decompress(b2) == b"new"


def test_ui_gzip_cache_evict_and_bad_data(tmp_path):
    from gama_core.runtime.ui_gzip import _ui_gzip as f
    (tmp_path / "a.js").write_bytes(b"x")
    cache = {("k%d" % i, 0, 0): b"" for i in range(97)}
    h = _fake(_UI_DIR=str(tmp_path), _UI_GZ_CACHE=cache, os=os)
    assert f(h, "a.js", b"d") is not None
    assert len(cache) == 1
    assert f(h, "a.js", "not bytes") is not None
    cache.clear()
    assert f(h, "a.js", "not bytes") is None
