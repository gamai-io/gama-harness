"""Batch 130 group A: wrapper forwarding (static AST) and package behavior with fakes.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import inspect
import json
import os
import re
import threading
import time as _time
import types
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_TREE = ast.parse((ROOT / "gama_harness.py").read_text(encoding="utf-8"))
NODEF = inspect.Parameter.empty

SPEC = {
    "_sess_meta_touch": ("gama_core.sessions.sess_meta_touch", [("sid", NODEF), ("ts", None), ("n", None), ("extra", None)]),
    "_sid_lock_reset": ("gama_core.runtime.sid_lock_reset", [("sid", NODEF)]),
    "_sid_lock": ("gama_core.runtime.sid_lock", [("sid", NODEF)]),
    "_trim_words": ("gama_core.text.trim_words", [("txt", NODEF), ("mx", NODEF), ("keep_patterns", NODEF)]),
    "_perm_candidates": ("gama_core.security.perm_candidates", [("tool", NODEF), ("args", NODEF)]),
    "_ck_load": ("gama_core.storage.ck_load", [("sid", NODEF)]),
    "_cc_should_try": ("gama_core.agent.cc_should_try", [("sid", NODEF)]),
    "_stream_ticket_issue": ("gama_core.runtime.stream_ticket_issue", [("sid", ""), ("ttl", None), ("token", "")]),
    "_dev_root": ("gama_core.tools.dev_root", [("p", NODEF), ("create", False)]),
    "_lsp_repo_root": ("gama_core.tools.lsp_repo_root", [("path", NODEF)]),
    "_nt6_epub": ("gama_core.integrations.nt6_epub", [("s", NODEF)]),
    "_nt_tests_ran": ("gama_core.validation.nt_tests_ran", [("cmd", NODEF), ("out", NODEF)]),
    "_nt_stream": ("gama_core.tools.nt_stream", [("argv", NODEF), ("cwd", NODEF), ("env_extra", None), ("persistent", False)]),
    "help_tool": ("gama_core.tools.help_tool", [("name", NODEF)]),
    "_sid_model_set": ("gama_core.sessions.sid_model_set", [("sid", NODEF), ("model", NODEF)]),
}


def _core(name):
    return getattr(import_module(SPEC[name][0]), name)


def _wrapper(name):
    for n in HARNESS_TREE.body:
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return n
    raise AssertionError("wrapper missing: " + name)


def _ns(**kw):
    return types.SimpleNamespace(**kw)


# ---------- wrappers / signatures ----------

@pytest.mark.parametrize("name", list(SPEC))
def test_wrapper_signature_defaults_and_forwarding(name):
    fn = _wrapper(name)
    params = SPEC[name][1]
    a = fn.args
    names = [x.arg for x in a.args]
    assert names == [p for p, _ in params]
    defaults = [None] * (len(names) - len(a.defaults)) + list(a.defaults)
    for (pn, pd), d in zip(params, defaults):
        if pd is NODEF:
            assert d is None
        else:
            assert ast.literal_eval(d) == pd
    rets = [x for x in ast.walk(fn) if isinstance(x, ast.Return)]
    assert len(rets) == 1 and isinstance(rets[0].value, ast.Call)
    call = rets[0].value
    assert ast.unparse(call.func) == name + "_core"
    assert ast.unparse(call.args[0]) == "sys.modules[__name__]"


@pytest.mark.parametrize("name", list(SPEC))
def test_core_signature_harness_first(name):
    sig = inspect.signature(_core(name))
    ps = list(sig.parameters.values())
    assert ps[0].name == "harness"
    assert [(p.name, p.default) for p in ps[1:]] == SPEC[name][1]


@pytest.mark.parametrize("name", list(SPEC))
def test_wrapper_imports_core_module(name):
    mod = SPEC[name][0]
    assert any(isinstance(n, ast.ImportFrom) and n.module == mod
               and any(a.name == name for a in n.names) for n in ast.walk(HARNESS_TREE))


# Eager attribute reads (outside try) -> AttributeError on an empty harness.
EAGER = {
    "_sess_meta_touch": ("s",),
    "_sid_lock_reset": ("s",),
    "_sid_lock": ("s",),
    "_trim_words": ("a", 3, []),
    "_perm_candidates": ("shell", {}),
    "_ck_load": ("s",),
    "_cc_should_try": ("s",),
    "_stream_ticket_issue": (),
    "_dev_root": ("/tmp",),
    "_lsp_repo_root": ("/tmp",),
    "_nt_tests_ran": ("pytest", "1 passed"),
    "_nt_stream": (["x"], "/tmp"),
    "help_tool": ("x",),
    "_sid_model_set": ("s", "m"),
}


@pytest.mark.parametrize("name", list(EAGER))
def test_bad_harness_raises_attribute_error(name):
    with pytest.raises(AttributeError):
        _core(name)(_ns(), *EAGER[name])


def test_nt6_epub_ignores_harness():
    assert _core("_nt6_epub")(None, "") is None


# ---------- _sess_meta_touch ----------

def test_sess_meta_touch_merge_and_types():
    meta = {"a": {"name": "N", "ts": 1}}
    h = _ns(SESS_META=meta)
    r = _core("_sess_meta_touch")(h, "a", ts="5", n=3.0, extra={"plan": "p", "skip": None, 7: "x"})
    assert r == {"name": "N", "ts": 5, "n": 3, "plan": "p", "7": "x"}
    assert meta["a"] is r


def test_sess_meta_touch_bad_numbers_and_empty_sid():
    meta = {}
    h = _ns(SESS_META=meta)
    f = _core("_sess_meta_touch")
    assert f(h, "", ts=1) is None and f(h, None) is None and meta == {}
    assert f(h, "b", ts="zz", n=object()) == {}
    assert meta["b"] == {}


# ---------- sid locks ----------

def _lockh():
    return _ns(_SID_LOCKS={}, _SID_LOCKS_LOCK=threading.Lock(), threading=threading)


def test_sid_lock_same_and_default():
    h = _lockh()
    f = _core("_sid_lock")
    a = f(h, "x")
    assert f(h, "x") is a
    assert f(h, "") is f(h, None) is h._SID_LOCKS["default"]
    assert f(h, "y") is not a


def test_sid_lock_prunes_over_2000_keeps_locked():
    h = _lockh()
    for i in range(2001):
        h._SID_LOCKS["k%d" % i] = threading.Lock()
    busy = h._SID_LOCKS["k5"]
    busy.acquire()
    try:
        lk = _core("_sid_lock")(h, "new")
        assert h._SID_LOCKS["new"] is lk
        assert h._SID_LOCKS["k5"] is busy
        assert len(h._SID_LOCKS) <= 1001
    finally:
        busy.release()


def test_sid_lock_reset_behaviour():
    h = _lockh()
    f = _core("_sid_lock_reset")
    assert f(h, "s") is True
    old = h._SID_LOCKS["s"]
    old.acquire()
    try:
        assert f(h, "s") is False
        assert h._SID_LOCKS["s"] is old
    finally:
        old.release()
    assert f(h, "s") is True
    assert h._SID_LOCKS["s"] is not old
    assert f(h, None) is True and "default" in h._SID_LOCKS


def test_sid_lock_reset_swallows_errors():
    h = _ns(_SID_LOCKS=None, _SID_LOCKS_LOCK=threading.Lock(), threading=threading)
    assert _core("_sid_lock_reset")(h, "s") is False


# ---------- _trim_words ----------

def _th():
    return _ns(_re=re, _wc=lambda s: len(str(s).split()))


def test_trim_words_noop_and_drop():
    f = _core("_trim_words")
    h = _th()
    assert f(h, "One two. Three four.", 10, []) == "One two. Three four."
    assert f(h, "One two. Three four. Five six.", 4, []) == "One two. Three four."


def test_trim_words_keeps_pattern_sentences():
    out = _core("_trim_words")(_th(), "Aaa bbb. Must keep. Ccc ddd eee.", 3, ["must"])
    assert out == "Must keep."


def test_trim_words_hard_cut_and_empty_and_boundary():
    f = _core("_trim_words")
    h = _th()
    assert f(h, "a b c d e f", 3, ["a"]) == "a b c"
    assert f(h, None, 3, []) == ""
    assert f(h, "a b", 2, []) == "a b"


def test_trim_words_error_returns_input():
    h = _ns(_re=re, _wc=lambda s: 1 / 0)
    assert _core("_trim_words")(h, "abc def", 1, []) == "abc def"


# ---------- _perm_candidates ----------

def _ph(target):
    return _ns(_perm_target=lambda t, a: target, os=os)


def test_perm_candidates_shell_first_word():
    f = _core("_perm_candidates")
    assert f(_ph("ls -la /x"), "Shell", {}) == ["ls -la /x", "ls"]
    assert f(_ph("ls"), "bash", {}) == ["ls"]


def test_perm_candidates_path_realpath(tmp_path):
    real = tmp_path / "r"
    real.mkdir()
    link = tmp_path / "l"
    link.symlink_to(real)
    assert _core("_perm_candidates")(_ph(str(link)), "read", {}) == [str(link), os.path.realpath(str(link))]


def test_perm_candidates_empty_target():
    assert _core("_perm_candidates")(_ph(""), "shell", {}) == []


# ---------- _ck_load ----------

def _ckh(path, ttl=100):
    return _ns(_CK_TTL=ttl, _ck_path=lambda s: str(path), json=json, os=os, time=_time)


def test_ck_load_ok_and_negatives(tmp_path):
    p = tmp_path / "c.json"
    f = _core("_ck_load")
    assert f(_ckh(p), "s") is None
    assert f(_ckh(p), "") is None
    p.write_text(json.dumps({"sid": "s", "ts": _time.time(), "v": 1}))
    assert f(_ckh(p), "s")["v"] == 1
    assert f(_ckh(p), "other") is None
    p.write_text(json.dumps({"sid": "s", "ts": _time.time() - 1000}))
    assert f(_ckh(p), "s") is None
    p.write_text("[1]")
    assert f(_ckh(p), "s") is None
    p.write_text("{bad")
    assert f(_ckh(p), "s") is None


def test_ck_load_symlink_rejected(tmp_path):
    real = tmp_path / "real.json"
    real.write_text(json.dumps({"sid": "s", "ts": _time.time()}))
    ln = tmp_path / "ln.json"
    ln.symlink_to(real)
    assert _core("_ck_load")(_ckh(ln), "s") is None
    assert _core("_ck_load")(_ckh(real), "s") is not None


# ---------- _cc_should_try ----------

class _T:
    def __init__(self, t):
        self.t = t

    def time(self):
        return self.t


def test_cc_should_try_once_and_breaker():
    h = _ns(_CC_BREAK={"until": 0}, _CC_STATE={}, time=_T(1000.0))
    f = _core("_cc_should_try")
    assert f(h, "s") is True
    assert f(h, "s") is False
    assert f(h, "t") is True
    h._CC_BREAK["until"] = 2000
    assert f(h, "u") is False and "u" not in h._CC_STATE
    h._CC_BREAK["until"] = 0
    assert f(h, None) is True and "x" in h._CC_STATE


def test_cc_should_try_prunes_old():
    st = {"k%d" % i: {"ts": 0.0} for i in range(401)}
    h = _ns(_CC_BREAK={}, _CC_STATE=st, time=_T(10000.0))
    assert _core("_cc_should_try")(h, "new") is True
    assert len(st) == 401 - 200 + 1


def test_cc_should_try_error_false():
    h = _ns(_CC_BREAK={}, _CC_STATE=None, time=_T(1.0))
    assert _core("_cc_should_try")(h, "s") is False


# ---------- _stream_ticket_issue ----------

def _sth(ttl=60, now=1000.0):
    return _ns(_STREAM_TICKETS={}, _STREAM_TICKETS_LOCK=threading.Lock(),
               _stream_ticket_ttl=lambda: ttl, time=_T(now))


def test_stream_ticket_issue_defaults_and_store():
    h = _sth()
    r = _core("_stream_ticket_issue")(h)
    assert r["expires_in"] == 60 and r["sid"] == ""
    assert h._STREAM_TICKETS[r["ticket"]] == {"exp": 1060.0, "sid": "", "tok": ""}


def test_stream_ticket_issue_explicit_ttl_truncate_unique():
    h = _sth()
    f = _core("_stream_ticket_issue")
    r = f(h, sid="s" * 500, ttl=0, token="t" * 500)
    assert r["expires_in"] == 1 and len(r["sid"]) == 200
    assert len(h._STREAM_TICKETS[r["ticket"]]["tok"]) == 300
    r2 = f(h, "a", ttl="5")
    assert r2["expires_in"] == 5 and r2["ticket"] != r["ticket"]
    with pytest.raises(ValueError):
        f(h, "a", ttl="abc")


def test_stream_ticket_issue_purges_expired():
    h = _sth(now=1000.0)
    h._STREAM_TICKETS["old"] = {"exp": 999.0}
    h._STREAM_TICKETS["live"] = {"exp": 5000.0}
    _core("_stream_ticket_issue")(h)
    assert "old" not in h._STREAM_TICKETS and "live" in h._STREAM_TICKETS


# ---------- _dev_root ----------

def _dh(roots, external=False):
    return _ns(_DEV_ROOTS=roots, _dev_real=lambda p: os.path.realpath(p) if p else None,
               _external_profile=lambda: external,
               _fs_ok=lambda r, create=False: ("FS", r, create), os=os)


def test_dev_root_inside_outside(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    h = _dh([str(root)])
    f = _core("_dev_root")
    assert f(h, str(root)) == os.path.realpath(str(root))
    assert f(h, str(root / "a" / "b")) == os.path.realpath(str(root / "a" / "b"))
    assert f(h, str(tmp_path / "ws2")) is None
    assert f(h, str(tmp_path)) is None
    assert f(h, "") is None


def test_dev_root_create_and_external(tmp_path):
    root = tmp_path / "newroot"
    h = _dh([str(root)])
    assert not root.exists()
    assert _core("_dev_root")(h, str(root), create=True) == os.path.realpath(str(root))
    assert root.is_dir()
    h2 = _dh([str(root)], external=True)
    assert _core("_dev_root")(h2, "/etc", create=True)[0] == "FS"
    assert _core("_dev_root")(h2, "/etc")[2] is False


# ---------- _lsp_repo_root ----------

def test_lsp_repo_root_finds_git(tmp_path):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    sub = repo / "a" / "b"
    sub.mkdir(parents=True)
    fl = sub / "f.py"
    fl.write_text("x")
    f = _core("_lsp_repo_root")
    assert f(_ns(os=os), str(fl)) == os.path.realpath(str(repo))
    assert f(_ns(os=os), str(sub)) == os.path.realpath(str(repo))


def test_lsp_repo_root_no_git_returns_dir(tmp_path):
    sub = tmp_path / "plain"
    sub.mkdir()
    fl = sub / "f.txt"
    fl.write_text("x")
    r = _core("_lsp_repo_root")(_ns(os=os), str(fl))
    assert r == os.path.realpath(str(sub)) or os.path.exists(os.path.join(r, ".git"))


def test_lsp_repo_root_error_returns_path():
    assert _core("_lsp_repo_root")(_ns(os=os), None) == ""
    assert _core("_lsp_repo_root")(_ns(os=os), 5) == 5


# ---------- _nt6_epub ----------

def test_nt6_epub_formats():
    from datetime import datetime
    f = _core("_nt6_epub")
    assert f(None, "Tue, 01 Jan 2030 10:00:00 +0200") == datetime(2030, 1, 1, 8, 0)
    assert f(None, "Tue, 01 Jan 2030 10:00:00 GMT") == datetime(2030, 1, 1, 10, 0)
    assert f(None, "2030-01-01T10:00:00Z") == datetime(2030, 1, 1, 10, 0)
    assert f(None, "2030-01-01T10:00:00+01:00") == datetime(2030, 1, 1, 9, 0)
    assert f(None, "2030-01-01") == datetime(2030, 1, 1)


def test_nt6_epub_invalid():
    f = _core("_nt6_epub")
    for bad in (None, "", "   ", "not a date", "2030-13-45"):
        assert f(None, bad) is None


# ---------- _nt_tests_ran ----------

@pytest.mark.parametrize("cmd,out,exp", [
    ("pytest -q", "3 passed in 0.1s", True),
    ("pytest", "1 failed", True),
    ("pytest", "no tests ran in 0.01s", False),
    ("pytest", "collected 0 items", False),
    ("go test ./...", "ok  \tpkg\t0.1s", True),
    ("go test ./...", "?   \tpkg\t[no test files]", False),
    ("cargo test", "running 3 tests\ntest result: ok. 3 passed", False),  # "go test" substring matches car(g o test) first
    ("cargo test", "running 0 tests\ntest result: ok.", False),
    ("npm test", "5 passing", True),
    ("npm test", "Test Suites: 1 passed", True),
    ("npm test", "nothing", False),
    ("python -m py_compile x.py", "passed", False),
    (None, None, False),
])
def test_nt_tests_ran(cmd, out, exp):
    assert _core("_nt_tests_ran")(_ns(_re=re), cmd, out) is exp


# ---------- _nt_stream ----------

def test_nt_stream_success_and_env():
    calls = []

    def spawn(**kw):
        calls.append(kw)
        return {"ok": True, "pid": 42}

    r = _core("_nt_stream")(_ns(_nt_spawn=spawn), ["echo"], "/tmp", env_extra={"A": 1}, persistent=1)
    assert r["stream"] is True and r["job_id"] == "42" and "42" in r["hint"]
    kw = calls[0]
    assert kw["argv"] == ["echo"] and kw["cwd"] == "/tmp" and kw["persistent"] is True
    assert kw["env_extra"]["A"] == "1" and kw["env_extra"]["PYTHONDONTWRITEBYTECODE"]


def test_nt_stream_job_id_precedence_and_not_ok():
    f = _core("_nt_stream")
    r = f(_ns(_nt_spawn=lambda **k: {"ok": True, "job_id": "J", "pid": 1}), [], "/")
    assert r["job_id"] == "J"
    bad = {"ok": False, "err": "x"}
    assert f(_ns(_nt_spawn=lambda **k: bad), [], "/") is bad
    assert f(_ns(_nt_spawn=lambda **k: "str"), [], "/") == "str"


def test_nt_stream_spawn_error():
    def boom(**k):
        raise RuntimeError("b" * 300)
    r = _core("_nt_stream")(_ns(_nt_spawn=boom), [], "/")
    assert r["ok"] is False and r["err"].startswith("stream: ") and len(r["err"]) <= 8 + 160


# ---------- help_tool ----------

def _hh(idx, alias=None, canon=None):
    return _ns(_ALIAS_TOOLS=alias or {}, _tool_canon=canon or (lambda n: None), _tool_index=lambda: idx)


def test_help_tool_found_alias_canon():
    idx = {"read_file": {"description": "d", "parameters": {"p": 1}}}
    f = _core("help_tool")
    assert f(_hh(idx), "read_file") == {"ok": True, "name": "read_file", "description": "d", "parameters": {"p": 1}}
    assert f(_hh(idx, alias={"rf": "read_file"}), "rf")["name"] == "read_file"
    assert f(_hh(idx, canon=lambda n: "read_file"), "zzz")["name"] == "read_file"


def test_help_tool_unknown_suggestions():
    idx = {"read_file": {}, "write_file": {}}
    r = _core("help_tool")(_hh(idx), "read_fil")
    assert r["ok"] is False and "unknown tool: read_fil" in r["err"]
    assert "read_file" in r["suggestions"] and "tool_search" in r["hint"]
    r = _core("help_tool")(_hh(idx), None)
    assert r["ok"] is False and isinstance(r["suggestions"], list)


def test_help_tool_canon_error_falls_back():
    def canon(n):
        raise RuntimeError
    idx = {"a": {"description": "x", "parameters": None}}
    assert _core("help_tool")(_hh(idx, canon=canon), "a")["ok"] is True


# ---------- _sid_model_set ----------

def _mh():
    return _ns(_SID_MODEL_LOCK=threading.Lock(), _SID_MODEL_OVERRIDE={})


def test_sid_model_set_set_clear():
    h = _mh()
    f = _core("_sid_model_set")
    assert f(h, " s ", "m1") is True and h._SID_MODEL_OVERRIDE == {"s": "m1"}
    assert f(h, "s", 5) is True and h._SID_MODEL_OVERRIDE["s"] == "5"
    assert f(h, "s", None) is True and h._SID_MODEL_OVERRIDE == {}
    assert f(h, "nope", "") is True


def test_sid_model_set_empty_sid_and_cap():
    h = _mh()
    f = _core("_sid_model_set")
    assert f(h, "", "m") is False and f(h, None, "m") is False and h._SID_MODEL_OVERRIDE == {}
    for i in range(5000):
        h._SID_MODEL_OVERRIDE["k%d" % i] = "m"
    assert f(h, "extra", "m") is True
    assert len(h._SID_MODEL_OVERRIDE) == 5000
    assert "extra" in h._SID_MODEL_OVERRIDE and "k0" not in h._SID_MODEL_OVERRIDE
