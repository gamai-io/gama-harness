"""Batch 140 group A: wrapper forwarding (static AST) and package behavior with fakes.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import contextvars
import inspect
import json
import os
import re
import sys
import threading
import time
import types
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_TREE = ast.parse((ROOT / "gama_harness.py").read_text(encoding="utf-8"))
NODEF = inspect.Parameter.empty

SPEC = {
    "try_fast_price_change_ask": ("gama_core.fastpath.try_fast_price_change_ask", [("text", NODEF)]),
    "_agent_mode": ("gama_core.sessions.agent_mode", [("sid", NODEF)]),
    "_approvals_read": ("gama_core.storage.approvals_read", []),
    "_approve_sid_set": ("gama_core.sessions.approve_sid_set", [("sid", NODEF), ("on", NODEF)]),
    "_ast_rename": ("gama_core.tools.ast_rename", [("args", NODEF)]),
    "_bench_net_forced": ("gama_core.runtime.bench_net_forced", [("sid", None)]),
    "_bench_sid_has": ("gama_core.runtime.bench_sid_has", [("sid", NODEF)]),
    "_busy_try_acquire": ("gama_core.runtime.busy_try_acquire", []),
    "_canon_node_name": ("gama_core.integrations.canon_node_name", [("v", NODEF)]),
    "_chat_sql_data_signal": ("gama_core.business.chat_sql_data_signal", [("text", NODEF)]),
    "_clear_cur_sid": ("gama_core.sessions.clear_cur_sid", []),
    "_ct_index_save": ("gama_core.storage.ct_index_save", [("items", NODEF)]),
    "_ct_max_bytes": ("gama_core.storage.ct_max_bytes", []),
    "_ct_read_manifest": ("gama_core.storage.ct_read_manifest", [("cid", NODEF)]),
    "_ctx_tail": ("gama_core.sessions.ctx_tail", [("hist", NODEF), ("n", 6), ("limit", 1500)]),
    "_dec_note_fail": ("gama_core.agent.dec_note_fail", [("reason", "")]),
    "_default_tool_cwd": ("gama_core.tools.default_tool_cwd", []),
    "_demojibake": ("gama_core.text.demojibake", [("s", NODEF)]),
    "_emit_stop_event": ("gama_core.runtime.emit_stop_event", [("sid", None)]),
    "_fc_checks_for_paths": ("gama_core.validation.fc_checks_for_paths", [("paths", NODEF), ("sid", None)]),
    "_fleet_mod": ("gama_core.integrations.fleet_mod", []),
    "_free_api": ("gama_core.runtime.free_api", []),
    "_git_push": ("gama_core.tools.git_push", [("args", NODEF)]),
    "_hook_env": ("gama_core.hooks.hook_env", [("sid", None), ("tool", None)]),
    "_intent_llm_call": ("gama_core.agent.intent_llm_call", [("prompt", NODEF)]),
    "_is_local_target": ("gama_core.llm.is_local_target", [("node", NODEF)]),
    "_last_file_for": ("gama_core.sessions.last_file_for", [("sid", NODEF)]),
    "_lsp_abs": ("gama_core.tools.lsp_abs", [("p", NODEF)]),
    "_lsp_ret_path": ("gama_core.tools.lsp_ret_path", [("a", NODEF)]),
    "_lsp_servers": ("gama_core.tools.lsp_servers", [("args", NODEF)]),
}
NAMES = sorted(SPEC)


def _core(name):
    return getattr(import_module(SPEC[name][0]), name)


def _wrapper(name):
    for n in HARNESS_TREE.body:
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return n
    raise AssertionError("wrapper missing: " + name)


def _H(**kw):
    return types.SimpleNamespace(**kw)


def _boom(*a, **k):
    raise RuntimeError("boom")


# ---------------- wrapper / signature ----------------

@pytest.mark.parametrize("name", NAMES)
def test_wrapper_forwards_harness_module(name):
    fn = _wrapper(name)
    rets = [n for n in ast.walk(fn) if isinstance(n, ast.Return)]
    assert len(rets) == 1
    call = rets[0].value
    assert isinstance(call, ast.Call)
    assert call.func.id == name + "_core"
    assert ast.unparse(call.args[0]) == "sys.modules[__name__]"
    fwd = [ast.unparse(a) for a in call.args[1:]] + [k.arg for k in call.keywords]
    assert fwd == [a.arg for a in fn.args.args]


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_preserves_defaults(name):
    fn = _wrapper(name)
    exp = [d for _, d in SPEC[name][1] if d is not NODEF]
    got = [ast.literal_eval(d) for d in fn.args.defaults]
    assert got == exp
    assert [a.arg for a in fn.args.args] == [p for p, _ in SPEC[name][1]]


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_imports_core_from_package(name):
    mod = SPEC[name][0]
    found = [n for n in HARNESS_TREE.body if isinstance(n, ast.ImportFrom) and n.module == mod]
    assert found
    al = found[0].names[0]
    assert al.name == name and al.asname == name + "_core"


@pytest.mark.parametrize("name", NAMES)
def test_package_signature_and_defaults(name):
    params = list(inspect.signature(_core(name)).parameters.values())
    assert params[0].name == "harness"
    got = [(p.name, p.default) for p in params[1:]]
    assert got == SPEC[name][1]


# ---------------- behavior ----------------

def test_try_fast_price_change_ask():
    f = _core("try_fast_price_change_ask")
    h = _H(_fastpath_off=lambda: False, _re=re)
    r = f(h, "promijeni cijenu")
    assert r["ok"] is True and r["fastpath"] == "price-change-ask" and r["steps"] == 1
    assert r["trajectory"] == []
    # code present -> no ask
    assert f(h, "promijeni cijenu za XHD211") is None
    # unrelated / empty / None
    assert f(h, "koliko je sati") is None
    assert f(h, "") is None
    assert f(h, None) is None
    # fastpath off
    assert f(_H(_fastpath_off=lambda: True, _re=re), "promijeni cijenu") is None
    # regex failure swallowed
    bad = _H(_fastpath_off=lambda: False, _re=_H(search=_boom))
    assert f(bad, "promijeni cijenu") is None
    with pytest.raises(AttributeError):
        f(_H(), "x")
    with pytest.raises(AttributeError):
        f(_H(_fastpath_off=lambda: False), "x")


def test_agent_mode():
    f = _core("_agent_mode")
    now = time.time()
    h = _H(_AGENT_MODES={"s1": ("plan", now), "old": ("x", now - 90000)},
           _AGENT_MODES_LOCK=threading.Lock(), time=time)
    assert f(h, "s1") == "plan"
    assert f(h, "old") == ""
    assert f(h, "missing") == ""
    assert f(h, None) == ""
    h2 = _H(_AGENT_MODES={"s1": "bad"}, _AGENT_MODES_LOCK=threading.Lock(), time=time)
    assert f(h2, "s1") == ""
    with pytest.raises(AttributeError):
        f(_H(), "s1")
    with pytest.raises(AttributeError):
        f(_H(_AGENT_MODES={}, _AGENT_MODES_LOCK=threading.Lock()), "s1")


def test_approvals_read(tmp_path):
    f = _core("_approvals_read")
    p = tmp_path / "ap.json"
    p.write_text(json.dumps({"items": {"a": 1}, "extra": 2}), encoding="utf-8")
    assert f(_H(APPROVALS_FILE=str(p), json=json)) == {"version": 1, "items": {"a": 1}}
    p.write_text(json.dumps({"items": []}), encoding="utf-8")
    assert f(_H(APPROVALS_FILE=str(p), json=json)) == {"version": 1, "items": {}}
    p.write_text("not json{", encoding="utf-8")
    assert f(_H(APPROVALS_FILE=str(p), json=json)) == {"version": 1, "items": {}}
    p.write_text("[1]", encoding="utf-8")
    assert f(_H(APPROVALS_FILE=str(p), json=json))["items"] == {}
    assert f(_H(APPROVALS_FILE=str(tmp_path / "none.json"), json=json))["items"] == {}
    with pytest.raises(AttributeError):
        f(_H(json=json))
    with pytest.raises(AttributeError):
        f(_H(APPROVALS_FILE="x"))


def test_approve_sid_set():
    f = _core("_approve_sid_set")
    sids = {}
    h = _H(_APPROVE_LOCK=threading.Lock(), _APPROVE_SIDS=sids, time=time)
    f(h, "s1", True)
    assert "s1" in sids and isinstance(sids["s1"], float)
    f(h, "s1", False)
    assert sids == {}
    f(h, "missing", False)  # no KeyError
    f(h, None, True)
    assert "" in sids
    # bad lock swallowed
    f(_H(_APPROVE_LOCK=None, _APPROVE_SIDS=sids, time=time), "z", True)
    with pytest.raises(AttributeError):
        f(_H(), "s", True)


def test_ast_rename(monkeypatch):
    f = _core("_ast_rename")
    calls = []
    fake = types.ModuleType("gama_ast")

    def rename_symbol(target, old, new, dry_run=True):
        calls.append((target, old, new, dry_run))
        return {"ok": True}

    fake.rename_symbol = rename_symbol
    monkeypatch.setitem(sys.modules, "gama_ast", fake)
    h = _H()
    assert f(h, {"target": "a.py", "old": "x", "new": "y"}) == {"ok": True}
    assert calls[-1] == ("a.py", "x", "y", True)
    f(h, {"target": "a.py", "old": "x", "new": "y", "apply": 1})
    assert calls[-1][3] is False
    f(h, None)
    assert calls[-1] == ("", "", "", True)
    fake.rename_symbol = _boom
    r = f(h, {})
    assert r["ok"] is False and r["err"].startswith("ast_rename: boom")
    monkeypatch.setitem(sys.modules, "gama_ast", None)  # import fails
    r = f(h, {})
    assert r["ok"] is False and "ast_rename" in r["err"]


def test_bench_net_forced(monkeypatch):
    f = _core("_bench_net_forced")
    cv = contextvars.ContextVar("sid", default="")
    h = _H(_CUR_SID_V=cv, os=os)
    monkeypatch.delenv("GAMA_BENCH_NET", raising=False)
    assert f(h, "swe-abc") is True
    assert f(h, "swebench-abc") is True
    assert f(h, "other") is False
    assert f(h, "") is False
    cv.set("swe-x")
    assert f(h) is True
    cv.set("nope")
    assert f(h) is False
    for v in ("0", "false", "OFF", " no "):
        monkeypatch.setenv("GAMA_BENCH_NET", v)
        assert f(h, "swe-abc") is False
    monkeypatch.setenv("GAMA_BENCH_NET", "1")
    assert f(h, "swe-abc") is True
    with pytest.raises(AttributeError):
        f(_H(os=os))
    with pytest.raises(AttributeError):
        f(_H(_CUR_SID_V=cv))


def test_bench_sid_has():
    f = _core("_bench_sid_has")
    h = _H(_BENCH_SIDS={"a", ""}, _BENCH_SIDS_LOCK=threading.Lock())
    assert f(h, "a") is True
    assert f(h, "b") is False
    assert f(h, None) is True  # None -> "" which is in set
    assert f(_H(_BENCH_SIDS=set(), _BENCH_SIDS_LOCK=threading.Lock()), "a") is False
    assert f(_H(_BENCH_SIDS=set(), _BENCH_SIDS_LOCK=None), "a") is False  # swallowed
    with pytest.raises(AttributeError):
        f(_H(), "a")
    with pytest.raises(AttributeError):
        f(_H(_BENCH_SIDS=set()), "a")


def test_busy_try_acquire():
    f = _core("_busy_try_acquire")
    h = _H(BUSY=[0], MAX_BUSY=2, _BUSY_ACT=[0.0], _BUSY_LOCK=threading.Lock(), time=time)
    assert f(h) == (True, 0)
    assert f(h) == (True, 1)
    assert h.BUSY[0] == 2
    assert f(h) == (False, 2)
    assert h.BUSY[0] == 2
    assert h._BUSY_ACT[0] > 0
    h0 = _H(BUSY=[0], MAX_BUSY=0, _BUSY_ACT=[0.0], _BUSY_LOCK=threading.Lock(), time=time)
    assert f(h0) == (False, 0)
    with pytest.raises(AttributeError):
        f(_H())
    with pytest.raises(AttributeError):
        f(_H(BUSY=[0], MAX_BUSY=1, _BUSY_ACT=[0.0], time=time))


def test_canon_node_name():
    f = _core("_canon_node_name")
    h = _H(NODE_ALIASES={"workstation": ["ws", "rnt"], "server": ["srv"]})
    assert f(h, "workstation") == "workstation"
    assert f(h, "  RNT ") == "workstation"
    assert f(h, "SRV") == "server"
    assert f(h, "unknown") == "unknown"
    assert f(h, "") == ""
    assert f(h, None) == ""
    assert f(_H(NODE_ALIASES={}), "X") == "x"
    with pytest.raises(AttributeError):
        f(_H(), "x")
    with pytest.raises(AttributeError):
        f(_H(), "")  # attr read eagerly, before empty check


def test_chat_sql_data_signal():
    f = _core("_chat_sql_data_signal")
    h = _H(_SQL_DATA_WORDS=re.compile(r"promet|cijen"), _SQL_SCOPE_WORDS=re.compile(r"koliko|\d{4}"),
           _folda=lambda s: s.replace("ć", "c"))
    assert f(h, "Koliko je promet") is True
    assert f(h, "promet 2024") is True
    assert f(h, "promet samo") is False
    assert f(h, "koliko je sati") is False
    assert f(h, "") is False
    assert f(h, None) is False
    assert f(_H(_SQL_DATA_WORDS=re.compile("x"), _SQL_SCOPE_WORDS=re.compile("x"), _folda=_boom), "x") is False
    with pytest.raises(AttributeError):
        f(_H(), "x")
    with pytest.raises(AttributeError):
        f(_H(_SQL_DATA_WORDS=re.compile("x")), "x")


def test_clear_cur_sid():
    f = _core("_clear_cur_sid")
    cv = contextvars.ContextVar("s", default="")
    cv.set("abc")
    cur = _H(v="abc")
    f(_H(_CUR_SID=cur, _CUR_SID_V=cv))
    assert cur.v is None and cv.get() == ""
    f(_H(_CUR_SID=object(), _CUR_SID_V=cv))  # setattr failure swallowed
    f(_H(_CUR_SID=cur, _CUR_SID_V=None))  # .set failure swallowed
    with pytest.raises(AttributeError):
        f(_H())
    with pytest.raises(AttributeError):
        f(_H(_CUR_SID=cur))


def test_ct_index_save():
    f = _core("_ct_index_save")
    written = []
    idx = {"items": [], "dirty": True, "last_save": 0}
    h = _H(_CT_IDX=idx, _CT_INDEX_LOCK=threading.Lock(),
           _ct_index_write=lambda it: written.append(it) or True, time=time)
    src = [{"a": 1}, {"b": 2}]
    assert f(h, src) is True
    assert written == [src] and idx["items"] == src and idx["items"] is not src
    assert idx["dirty"] is False and idx["last_save"] > 0
    idx2 = {"items": [], "dirty": True, "last_save": 0}
    h2 = _H(_CT_IDX=idx2, _CT_INDEX_LOCK=threading.Lock(), _ct_index_write=lambda it: False, time=time)
    assert f(h2, ()) is False
    assert idx2["dirty"] is True and idx2["last_save"] == 0 and idx2["items"] == []
    with pytest.raises(TypeError):
        f(h, None)
    with pytest.raises(AttributeError):
        f(_H(), [])


def test_ct_max_bytes(monkeypatch):
    f = _core("_ct_max_bytes")
    h = _H(os=os)
    monkeypatch.delenv("GAMA_CHANGES_MAX_MB", raising=False)
    assert f(h) == 8 * 1024 * 1024
    monkeypatch.setenv("GAMA_CHANGES_MAX_MB", "1")
    assert f(h) == 1024 * 1024
    monkeypatch.setenv("GAMA_CHANGES_MAX_MB", "0.5")
    assert f(h) == 512 * 1024
    for bad in ("0", "-3", "abc"):
        monkeypatch.setenv("GAMA_CHANGES_MAX_MB", bad)
        assert f(h) == 8 * 1024 * 1024
    with pytest.raises(AttributeError):
        f(_H())


def test_ct_read_manifest(tmp_path):
    f = _core("_ct_read_manifest")
    for name, body in (("abc123", '{"k": 1}'), ("lst", "[1]"), ("bad", "{")):
        (tmp_path / name).mkdir()
        (tmp_path / name / "manifest.json").write_text(body, encoding="utf-8")
    h = _H(_CT_ID_RE=re.compile(r"^[a-z0-9]+$"), _ct_base=lambda: str(tmp_path), json=json, os=os)
    assert f(h, "abc123") == {"k": 1}
    assert f(h, "lst") is None
    assert f(h, "bad") is None
    assert f(h, "nodir") is None
    assert f(h, "../etc") is None
    assert f(h, "") is None
    assert f(h, None) is None
    with pytest.raises(AttributeError):
        f(_H(), "abc123")
    with pytest.raises(AttributeError):
        f(_H(_CT_ID_RE=re.compile(".*"), _ct_base=lambda: "x", json=json), "abc")


def test_ctx_tail():
    f = _core("_ctx_tail")
    h = _H()
    hist = [{"content": "a"}, {"content": "b"}, {"content": ""}, {"role": "x"}, "junk", {"content": "c"}]
    assert f(h, hist) == "c\nb\na"
    assert f(h, hist, n=2) == "c"
    assert f(h, [{"content": "x%d" % i} for i in range(10)], n=3) == "x9\nx8\nx7"
    assert f(h, [{"content": "abcdef"}], limit=3) == "def"
    assert f(h, None) == ""
    assert f(h, []) == ""
    assert f(h, 5) == ""
    assert f(h, [{"content": 12}]) == "12"
    assert f(None, [{"content": "ok"}]) == "ok"


def test_dec_note_fail(monkeypatch):
    f = _core("_dec_note_fail")
    logs = []
    brk = {"fails": 0, "until": 0.0}
    h = _H(_DEC_BREAK=brk, log=lambda m, lv="info": logs.append((m, lv)), os=os, time=time)
    monkeypatch.delenv("GAMA_DECIDE_COOLDOWN", raising=False)
    f(h, "first")
    assert brk["fails"] == 1 and brk["until"] == 0.0 and logs == []
    t0 = time.time()
    f(h, "x" * 100)
    assert brk["fails"] == 2
    assert t0 + 590 < brk["until"] < t0 + 620
    assert len(logs) == 1 and logs[0][1] == "warn" and "DECIDE_BREAKER_V1" in logs[0][0]
    assert ("x" * 60) in logs[0][0] and ("x" * 61) not in logs[0][0]
    monkeypatch.setenv("GAMA_DECIDE_COOLDOWN", "5")
    t0 = time.time()
    f(h)
    assert brk["fails"] == 3 and t0 + 4 < brk["until"] < t0 + 7
    monkeypatch.setenv("GAMA_DECIDE_COOLDOWN", "zzz")
    f(h, "r")  # bad cooldown swallowed, fails still counted
    assert brk["fails"] == 4
    b2 = {"fails": None}
    f(_H(_DEC_BREAK=b2, log=_boom, os=os, time=time), "r")
    assert b2["fails"] == 1
    with pytest.raises(AttributeError):
        f(_H(), "r")


def test_default_tool_cwd(tmp_path):
    f = _core("_default_tool_cwd")
    (tmp_path / "workspace").mkdir()
    h = _H(_GAMA_REPOS_DIR=str(tmp_path), _cwd_effective=lambda: "/eff", _external_profile=lambda: False, os=os)
    assert f(h) == str(tmp_path / "workspace")
    h._external_profile = lambda: True
    assert f(h) == "/eff"
    h._external_profile = lambda: False
    h._GAMA_REPOS_DIR = str(tmp_path / "nope")
    assert f(h) == "/eff"
    h._external_profile = _boom
    assert f(h) == "/eff"
    with pytest.raises(AttributeError):
        f(_H())
    with pytest.raises(AttributeError):
        f(_H(_GAMA_REPOS_DIR="x", _cwd_effective=lambda: "y", _external_profile=lambda: False))


def test_demojibake():
    f = _core("_demojibake")
    h = _H(_MOJI_FIX={"â€™": "'", "Ã©": "é"})
    assert f(h, "itâ€™s cafÃ©") == "it's café"
    assert f(h, "clean") == "clean"
    assert f(h, "") == ""
    assert f(h, None) == ""
    assert f(h, 42) == "42"
    assert f(_H(_MOJI_FIX={}), "abc") == "abc"
    bad = _H(_MOJI_FIX=None)  # .items() fails -> original returned
    assert f(bad, "orig") == "orig"
    assert f(bad, None) is None
    with pytest.raises(AttributeError):
        f(_H(), "x")


def test_emit_stop_event():
    f = _core("_emit_stop_event")
    ev = []
    h = _H(emit_event=ev.append, time=time)
    f(h)
    assert ev[-1]["type"] == "gama_stop" and isinstance(ev[-1]["ts"], int) and "sid" not in ev[-1]
    f(h, "  s1 ")
    assert ev[-1]["sid"] == "s1"
    f(h, "   ")
    assert "sid" not in ev[-1]
    f(_H(emit_event=_boom, time=time), "s")  # swallowed
    with pytest.raises(AttributeError):
        f(_H(time=time))
    with pytest.raises(AttributeError):
        f(_H(emit_event=ev.append))


def test_fc_checks_for_paths():
    f = _core("_fc_checks_for_paths")
    calls = []
    h = _H(_fc_check_write=lambda sid, p: calls.append((sid, p)) or {"p": p})
    r = f(h, ["a", "", None, "a", "b"], sid="S")
    assert r == {"a": {"p": "a"}, "b": {"p": "b"}}
    assert calls == [("S", "a"), ("S", "b")]
    assert f(h, None) == {}
    assert f(h, []) == {}
    calls.clear()
    f(h, [Path("x")])
    assert calls == [(None, "x")]
    with pytest.raises(RuntimeError):
        f(_H(_fc_check_write=_boom), ["a"])
    assert f(_H(_fc_check_write=_boom), []) == {}
    with pytest.raises(AttributeError):
        f(_H(), [])


def test_fleet_mod(tmp_path):
    f = _core("_fleet_mod")
    (tmp_path / "gama_fleet.py").write_text("MARK = 'fleet'\n", encoding="utf-8")
    logs = []
    fl = [None]
    h = _H(WORKDIR=str(tmp_path), _FL=fl, log=lambda m, lv="info": logs.append((m, lv)), os=os)
    m = f(h)
    assert m.MARK == "fleet" and fl[0] is m and logs == []
    assert f(h) is m  # cached
    assert f(_H(WORKDIR="/x", _FL=[False], log=_boom, os=os)) is False  # cached failure
    lg = []
    fl2 = [None]
    h2 = _H(WORKDIR=str(tmp_path / "none"), _FL=fl2, log=lambda m, lv="info": lg.append((m, lv)), os=os)
    assert f(h2) is False and fl2[0] is False
    assert lg and lg[0][1] == "error" and "gama_fleet" in lg[0][0]
    (tmp_path / "gama_fleet.py").write_text("raise RuntimeError('x')\n", encoding="utf-8")
    assert f(_H(WORKDIR=str(tmp_path), _FL=[None], log=lambda *a: None, os=os)) is False
    with pytest.raises(AttributeError):
        f(_H())
    with pytest.raises(AttributeError):
        f(_H(WORKDIR="x", _FL=[None], log=print))


def test_free_api(tmp_path):
    f = _core("_free_api")
    (tmp_path / "gama_free_api.py").write_text("MARK = 'free'\n", encoding="utf-8")
    fr = [None]
    h = _H(WORKDIR=str(tmp_path), _FREE=fr, log=lambda *a: None, os=os)
    m = f(h)
    assert m.MARK == "free" and fr[0] is m
    assert f(h) is m
    lg = []
    fr2 = [None]
    h2 = _H(WORKDIR=str(tmp_path / "none"), _FREE=fr2, log=lambda m, lv="info": lg.append((m, lv)), os=os)
    assert f(h2) is False and fr2[0] is False
    assert lg[0][1] == "error" and "free_api" in lg[0][0]
    assert f(_H(WORKDIR="/x", _FREE=[False], log=_boom, os=os)) is False
    with pytest.raises(AttributeError):
        f(_H())
    with pytest.raises(AttributeError):
        f(_H(WORKDIR="x", _FREE=[None], os=os))


def test_git_push(monkeypatch):
    f = _core("_git_push")
    calls = []
    fake = types.ModuleType("gama_git_native")

    def push(**kw):
        calls.append(kw)
        return {"ok": True}

    fake.push = push
    monkeypatch.setitem(sys.modules, "gama_git_native", fake)
    h = _H()
    assert f(h, {"repo": "/r", "branch": "b", "set_upstream": 1, "confirm": True}) == {"ok": True}
    assert calls[-1] == {"repo": "/r", "remote": "origin", "branch": "b", "set_upstream": True, "confirm": True}
    f(h, None)
    assert calls[-1] == {"repo": None, "remote": "origin", "branch": None, "set_upstream": False, "confirm": False}
    f(h, {"remote": "up"})
    assert calls[-1]["remote"] == "up" and calls[-1]["confirm"] is False
    fake.push = _boom
    r = f(h, {})
    assert r["ok"] is False and r["err"].startswith("git_push: boom")
    monkeypatch.setitem(sys.modules, "gama_git_native", None)
    r = f(h, {})
    assert r["ok"] is False and "git_push" in r["err"]


def test_hook_env(monkeypatch):
    f = _core("_hook_env")
    monkeypatch.setenv("MY_SECRET_X", "s")
    monkeypatch.setenv("SAFE_VAR", "v")
    h = _H(_HOOK_ENV_SENS=re.compile(r"(?i)secret|token"), os=os)
    e = f(h)
    assert "MY_SECRET_X" not in e and e["SAFE_VAR"] == "v"
    assert e["GAMA_HOOK"] == "1" and e["GAMA_HOOK_SID"] == "" and e["GAMA_HOOK_TOOL"] == ""
    assert e["GAMA_HOOK_CWD"] == os.getcwd()
    e = f(h, sid="s" * 200, tool="bash")
    assert e["GAMA_HOOK_SID"] == "s" * 120 and e["GAMA_HOOK_TOOL"] == "bash"
    e = f(_H(_HOOK_ENV_SENS=_H(search=_boom), os=os))  # regex failure -> minimal env
    assert "SAFE_VAR" not in e and "PATH" in e and e["GAMA_HOOK"] == "1"
    with pytest.raises(AttributeError):
        f(_H(os=os))
    with pytest.raises(AttributeError):
        f(_H(_HOOK_ENV_SENS=re.compile("x")))


def test_intent_llm_call(monkeypatch):
    f = _core("_intent_llm_call")
    seen = []

    def chat(msgs, tools=None, timeout=None):
        seen.append((msgs, tools, timeout))
        return {"message": {"content": "INTENT"}}

    monkeypatch.delenv("GAMA_INTENT_LLM_S", raising=False)
    h = _H(llm_chat=chat, os=os)
    assert f(h, "p") == "INTENT"
    assert seen[-1] == ([{"role": "user", "content": "p"}], None, 20.0)
    f(h, None)
    assert seen[-1][0][0]["content"] == ""
    monkeypatch.setenv("GAMA_INTENT_LLM_S", "3.5")
    f(h, "p")
    assert seen[-1][2] == 3.5
    monkeypatch.setenv("GAMA_INTENT_LLM_S", "")
    f(h, "p")
    assert seen[-1][2] == 20.0
    assert f(_H(llm_chat=lambda *a, **k: None, os=os), "p") == ""
    assert f(_H(llm_chat=lambda *a, **k: {"message": None}, os=os), "p") == ""
    assert f(_H(llm_chat=lambda *a, **k: {"message": {"content": None}}, os=os), "p") == ""
    assert f(_H(llm_chat=_boom, os=os), "p") == ""
    with pytest.raises(AttributeError):
        f(_H(), "p")
    with pytest.raises(AttributeError):
        f(_H(llm_chat=chat), "p")


def test_is_local_target():
    f = _core("_is_local_target")
    h = _H(IS_SELF_localnode=False, _LOCAL_SELF_ALIASES={"local", "self"}, _SELF_HOSTNAME="host-gw")
    assert f(h, "local") is True
    assert f(h, "SELF") is True
    assert f(h, "Host-GW") is True
    assert f(h, "other") is False
    assert f(h, "localnode") is False
    assert f(h, "") is False
    assert f(h, None) is False
    h.IS_SELF_localnode = True
    assert f(h, "localnode") is True and f(h, "localnodeu") is True
    assert f(h, "x") is False
    h2 = _H(IS_SELF_localnode=False, _LOCAL_SELF_ALIASES=set(), _SELF_HOSTNAME="")
    assert f(h2, "") is False
    with pytest.raises(AttributeError):
        f(_H(), "x")
    with pytest.raises(AttributeError):
        f(_H(IS_SELF_localnode=False, _LOCAL_SELF_ALIASES=set()), "x")


def test_last_file_for():
    f = _core("_last_file_for")
    lf = _H(_by_sid={"a": "/f/a"}, _g="/f/global")
    h = _H(_LAST_FILE=lf)
    assert f(h, "a") == "/f/a"
    assert f(h, "b") is None  # strict per-sid, no global fallback
    assert f(h, "") == "/f/global"
    assert f(h, None) == "/f/global"
    assert f(_H(_LAST_FILE=object()), "a") is None  # swallowed
    with pytest.raises(AttributeError):
        f(_H(), "a")


def test_lsp_abs(tmp_path):
    f = _core("_lsp_abs")
    h = _H(WORKDIR=str(tmp_path), os=os)
    assert f(h, "a/b.py") == os.path.realpath(str(tmp_path / "a" / "b.py"))
    assert f(h, "  a.py ") == os.path.realpath(str(tmp_path / "a.py"))
    assert f(h, str(tmp_path / "x.py")) == os.path.realpath(str(tmp_path / "x.py"))
    assert f(h, "") == ""
    assert f(h, None) == ""
    assert f(h, "   ") == ""
    (tmp_path / "real").mkdir()
    try:
        os.symlink(str(tmp_path / "real"), str(tmp_path / "lnk"))
    except OSError:
        pass
    else:
        assert f(h, "lnk") == os.path.realpath(str(tmp_path / "real"))
    assert f(_H(WORKDIR=None, os=os), "rel") == ""  # join fails -> swallowed
    assert f(_H(WORKDIR=None, os=os), "/abs") == os.path.realpath("/abs")
    with pytest.raises(AttributeError):
        f(_H(os=os), "a")
    with pytest.raises(AttributeError):
        f(_H(WORKDIR="/"), "a")


def test_lsp_ret_path(tmp_path):
    f = _core("_lsp_ret_path")
    proj = os.path.realpath(str(tmp_path))
    h = _H(_LSP_PROJ=proj, _lsp_outside=lambda a: not a.startswith(proj), os=os)
    assert f(h, os.path.join(proj, "src", "m.py")) == os.path.join("src", "m.py")
    assert f(h, "/etc/hosts") == os.path.realpath("/etc/hosts")
    assert f(h, "") == os.path.realpath("")
    assert f(h, None) == os.path.realpath("")
    h2 = _H(_LSP_PROJ=proj, _lsp_outside=lambda a: False, os=_H(path=_H(realpath=_boom)))
    assert f(h2, "abc") == "abc"
    assert f(h2, None) == ""
    with pytest.raises(AttributeError):
        f(_H(), "a")
    with pytest.raises(AttributeError):
        f(_H(_LSP_PROJ=proj, _lsp_outside=lambda a: False), "a")


def test_lsp_servers():
    f = _core("_lsp_servers")
    mgr = _H(servers=lambda: {"py": "pyright"}, VERSION="v9")
    assert f(_H(_lsp_mgr=lambda: mgr), {}) == {"ok": True, "servers": {"py": "pyright"}, "via": "v9"}
    mgr2 = _H(servers=lambda: [])
    assert f(_H(_lsp_mgr=lambda: mgr2), None) == {"ok": True, "servers": [], "via": ""}
    r = f(_H(_lsp_mgr=lambda: None), {})
    assert r["ok"] is False and "not available" in r["err"]
    r = f(_H(_lsp_mgr=lambda: _H(servers=_boom)), {})
    assert r["ok"] is False and r["err"] == "lsp_servers: boom"
    with pytest.raises(AttributeError):
        f(_H(), {})
    with pytest.raises(RuntimeError):
        f(_H(_lsp_mgr=_boom), {})  # mgr lookup is outside try
