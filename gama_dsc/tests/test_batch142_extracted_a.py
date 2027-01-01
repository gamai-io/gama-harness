"""Batch 142 group A: wrapper forwarding (static AST) and package behavior with fakes.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import hashlib
import inspect
import json
import os
import re
import sys
import threading
import types
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_TREE = ast.parse((ROOT / "gama_harness.py").read_text(encoding="utf-8"))
NODEF = inspect.Parameter.empty

SPEC = {
    "_traj_target_key": ("gama_core.runtime.traj_target_key", [("t", NODEF)]),
    "_turn_reason_clear": ("gama_core.sessions.turn_reason_clear", [("sid", NODEF)]),
    "_ui_reset": ("gama_core.runtime.ui_reset", [("sid", None)]),
    "_undo_persist_load": ("gama_core.storage.undo_persist_load", [("sid", NODEF)]),
    "_voice_token": ("gama_core.media.voice_token", []),
    "gama_call": ("gama_core.tools.gama_call", [("tool", NODEF), ("args", NODEF)]),
    "is_machine_goal": ("gama_core.agent.is_machine_goal", [("goal", NODEF)]),
    "pool_ask": ("gama_core.llm.pool_ask", [("text", NODEF), ("group", "mx"), ("timeout", 90)]),
    "start_stream_pump": ("gama_core.runtime.start_stream_pump", []),
    "try_fast_diag": ("gama_core.fastpath.try_fast_diag", [("text", NODEF)]),
    "_active_resp_clear": ("gama_core.runtime.active_resp_clear", [("sid", NODEF), ("r", None)]),
    "_active_resp_set": ("gama_core.runtime.active_resp_set", [("sid", NODEF), ("r", NODEF)]),
    "_ambig_action_clarify": ("gama_core.agent.ambig_action_clarify", [("text", NODEF)]),
    "_approval_strip_args": ("gama_core.storage.approval_strip_args", [("a", NODEF)]),
    "_approvals_hash": ("gama_core.storage.approvals_hash", [("tool", NODEF), ("args", NODEF)]),
    "_artikal_say": ("gama_core.business.artikal_say", [("rows", NODEF), ("terms", None), ("naslov", "Cijena")]),
    "_can_write_tools": ("gama_core.tools.can_write_tools", []),
    "_cata_floor": ("gama_core.business.cata_floor", []),
    "_cc_mode": ("gama_core.validation.cc_mode", []),
    "_code_single_wanted": ("gama_core.agent.code_single_wanted", [("text", NODEF)]),
    "_conv_mem_key": ("gama_core.memory.conv_mem_key", [("sid", NODEF), ("u", NODEF)]),
    "_ct_base": ("gama_core.storage.ct_base", []),
    "_ct_index_read_disk": ("gama_core.storage.ct_index_read_disk", []),
    "_ct_owner_for": ("gama_core.storage.ct_owner_for", [("sid", NODEF)]),
    "_ct_shell_begin": ("gama_core.storage.ct_shell_begin", [("cmd", NODEF), ("cwd", None)]),
    "_dead": ("gama_core.text.dead", [("tag", NODEF), ("ttl", 900)]),
    "_dec_available": ("gama_core.agent.dec_available", []),
    "_deferred_enabled": ("gama_core.agent.deferred_enabled", []),
    "_ev_green": ("gama_core.runtime.ev_green", [("sid", NODEF)]),
    "_evlog_path": ("gama_core.runtime.evlog_path", [("sid", NODEF)]),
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

def test_traj_target_key():
    f = _core("_traj_target_key")
    h = _H(json=json)
    assert f(h, {"tool": "fs", "args": {"path": " /a "}}) == "fs|path|/a"
    assert f(h, {"name": "sh", "args": {"cmd": "ls", "cwd": "/x"}}) == "sh|cmd|ls"
    assert f(h, {"tool": "t", "args": {"target": "  "}}) == "t|" + json.dumps({"target": "  "}, sort_keys=True)
    assert f(h, {"tool": "t", "args": {"b": 1, "a": 2}}) == 't|{"a": 2, "b": 1}'
    assert f(h, {"tool": "t", "args": "str"}) == "t|{}"
    assert f(h, {}) == "|{}"
    assert len(f(h, {"tool": "t", "args": {"z": "x" * 500}})) == 2 + 300
    with pytest.raises(AttributeError):
        f(_H(), {})


def test_turn_reason_clear():
    f = _core("_turn_reason_clear")
    a, b = {"s1": 1, " s2": 2}, {"s1": [1], "s2": [2]}
    h = _H(_TURN_REASON=a, _TURN_REASON_CHUNKS=b, _TURN_REASON_LOCK=threading.Lock())
    f(h, " s1 ")
    assert a == {" s2": 2} and b == {"s2": [2]}
    f(h, None)
    f(h, "nope")
    assert b == {"s2": [2]}
    f(_H(_TURN_REASON=a, _TURN_REASON_CHUNKS=b, _TURN_REASON_LOCK=object()), "s2")  # swallowed
    assert b == {"s2": [2]}
    with pytest.raises(AttributeError):
        f(_H(), "x")


def test_ui_reset():
    f = _core("_ui_reset")
    st = {}
    h = _H(_UI_EVT_LOCK=threading.Lock(), _UI_EVT_STATE=st,
           _ui_state=lambda sid: ("SID-%s" % sid, None), time=_H(time=lambda: 42.0))
    f(h)
    assert st == {"SID-None": {"phase": "", "tools": False, "last_status": 0.0, "t0": 42.0, "step": 0, "max_steps": 0}}
    f(h, sid="q")
    assert "SID-q" in st
    f(_H(_UI_EVT_LOCK=threading.Lock(), _UI_EVT_STATE=st, _ui_state=_boom, time=_H(time=lambda: 1)), "z")
    assert "SID-z" not in st
    with pytest.raises(AttributeError):
        f(_H())


def test_undo_persist_load(tmp_path):
    f = _core("_undo_persist_load")
    p = tmp_path / "u.json"
    h = _H(_undo_file=lambda sid: str(p), json=json, os=os)
    assert f(h, "s") == []
    p.write_text('[{"a": 1}]', encoding="utf-8")
    assert f(h, "s") == [{"a": 1}]
    p.write_text("null", encoding="utf-8")
    assert f(h, "s") == []
    p.write_text("{not json", encoding="utf-8")
    assert f(h, "s") == []
    assert f(_H(_undo_file=_boom, json=json, os=os), "s") == []
    with pytest.raises(AttributeError):
        f(_H(json=json, os=os), "s")
    with pytest.raises(AttributeError):
        f(_H(_undo_file=lambda s: "x", json=json), "s")


def test_voice_token(tmp_path, monkeypatch):
    import builtins
    f = _core("_voice_token")
    assert f(_H(os=_H(path=_H(isfile=lambda p: False)))) == ""
    tok = tmp_path / "tok"
    tok.write_text("  abc123\n", encoding="utf-8")
    seen = []

    def isfile(p):
        seen.append(p)
        return p == "/etc/gamacode-voice/token"

    real_open = builtins.open

    def fake_open(p, *a, **k):
        return real_open(str(tok), *a, **k) if p == "/etc/gamacode-voice/token" else real_open(p, *a, **k)

    monkeypatch.setattr(builtins, "open", fake_open)
    assert f(_H(os=_H(path=_H(isfile=isfile)))) == "abc123"
    monkeypatch.undo()
    assert seen == ["~/.gamacode/voice/token", "/etc/gamacode-voice/token"]
    assert f(_H(os=_H(path=_H(isfile=_boom)))) == ""  # swallowed
    with pytest.raises(AttributeError):
        f(_H())


def test_gama_call():
    f = _core("gama_call")
    calls = []
    h = _H(_tool_index=lambda: {"shell": 1, "gama": 1, "list_tools": 1, "help": 1},
           exec_tool=lambda t, a: calls.append((t, a)) or {"ok": True})
    assert f(h, "shell", {"x": 1}) == {"ok": True}
    assert f(h, "shell", None) == {"ok": True}
    assert calls == [("shell", {"x": 1}), ("shell", {})]
    assert f(h, "nope", {}) == {"ok": False, "err": "unknown tool: nope (use list_tools)"}
    for t in ("gama", "list_tools", "help"):
        assert f(h, t, {}) == {"ok": False, "err": "recursion is not allowed"}
    assert len(calls) == 2
    with pytest.raises(AttributeError):
        f(_H(), "a", {})
    with pytest.raises(AttributeError):
        f(_H(_tool_index=lambda: {}), "a", {})
    with pytest.raises(RuntimeError):
        f(_H(_tool_index=lambda: {"a": 1}, exec_tool=_boom), "a", {})


def test_is_machine_goal():
    f = _core("is_machine_goal")
    h = _H(node_hits=lambda g: g == "HIT")
    assert f(h, "HIT") is True
    assert f(h, "Otvori notepad") is True
    assert f(h, "napravi screenshot") is True
    assert f(h, "UGASI to") is True
    assert f(h, "koliko je sati") is False
    assert f(h, "") is False
    assert f(h, None) is False
    with pytest.raises(AttributeError):
        f(_H(), "x")


def test_pool_ask():
    import base64
    f = _core("pool_ask")
    got = {}

    def fs(node, cmd, timeout=None):
        got.update(node=node, cmd=cmd, timeout=timeout)
        return {"ok": True, "out": " hello \n"}

    r = f(_H(fleet_shell=fs), "pitanje")
    assert r == {"ok": True, "answer": "hello", "node": "vast", "pool": "mx", "err": ""}
    assert got["node"] == "vast" and got["timeout"] == 90
    assert base64.b64encode(b"pitanje").decode() in got["cmd"]
    assert got["cmd"].endswith(" mx")
    r = f(_H(fleet_shell=fs), "q", group="zz", timeout=5)
    assert r["pool"] == "zz" and got["timeout"] == 5 and got["cmd"].endswith(" zz")
    assert f(_H(fleet_shell=fs), "q", group="")["pool"] == "mx"
    r = f(_H(fleet_shell=lambda *a, **k: {"ok": True, "out": "POOL_ERR x"}), "q")
    assert r["ok"] is False and r["err"] == ""
    r = f(_H(fleet_shell=lambda *a, **k: {"ok": False, "out": "", "err": "e" * 500}), "q")
    assert r["ok"] is False and r["answer"] == "" and len(r["err"]) == 200
    assert f(_H(fleet_shell=lambda *a, **k: {"ok": True, "out": ""}), None)["ok"] is False
    with pytest.raises(AttributeError):
        f(_H(), "q")
    with pytest.raises(RuntimeError):
        f(_H(fleet_shell=_boom), "q")


def test_start_stream_pump():
    f = _core("start_stream_pump")
    started = []

    class Thr:
        def __init__(self, target=None, daemon=None):
            self.t, self.d = target, daemon

        def start(self):
            started.append((self.t, self.d))

    pump = [False]
    ev = lambda: None
    h = _H(_OC_BASE="http://x", _OC_PUMP=pump, _oc_event_pump=ev, threading=_H(Thread=Thr))
    f(h)
    assert pump == [True] and started == [(ev, True)]
    f(h)  # already pumping
    assert len(started) == 1
    p2 = [False]
    f(_H(_OC_BASE="", _OC_PUMP=p2, _oc_event_pump=ev, threading=_H(Thread=Thr)))
    assert p2 == [False] and len(started) == 1
    p3 = [False]

    class BadThr:
        def __init__(self, **k):
            raise RuntimeError

    f(_H(_OC_BASE="x", _OC_PUMP=p3, _oc_event_pump=ev, threading=_H(Thread=BadThr)))
    assert p3 == [True]
    with pytest.raises(AttributeError):
        f(_H())


def test_try_fast_diag():
    f = _core("try_fast_diag")
    assert f(_H(_diag_phrase=lambda t: False), "x") is None
    r = f(_H(_diag_phrase=lambda t: True), "ne radi")
    assert r["ok"] is True and r["engine"] == "clarify" and r["fastpath"] == "diag_clarify"
    assert r["steps"] == 0 and r["trajectory"] == [] and "What exactly" in r["say"]
    with pytest.raises(AttributeError):
        f(_H(), "x")
    with pytest.raises(RuntimeError):
        f(_H(_diag_phrase=_boom), "x")


def test_active_resp_set_and_clear():
    s, c = _core("_active_resp_set"), _core("_active_resp_clear")
    d = {}
    h = _H(_ACTIVE_HTTP_LOCK=threading.Lock(), _ACTIVE_HTTP_RESP=d)
    r1, r2 = object(), object()
    s(h, 1, r1)
    assert d == {"1": r1}
    s(h, "", r2)
    s(h, None, r2)
    s(h, "2", None)
    assert d == {"1": r1}
    c(h, 1, r2)  # different response -> kept
    assert d == {"1": r1}
    c(h, 1, r1)
    assert d == {}
    s(h, "a", r1)
    c(h, "a")  # r None -> unconditional
    assert d == {}
    c(h, "missing")
    bad = _H(_ACTIVE_HTTP_LOCK=object(), _ACTIVE_HTTP_RESP=d)
    s(bad, "a", r1)
    c(bad, "a")
    assert d == {}
    for fn, args in ((s, ("a", r1)), (c, ("a",))):
        with pytest.raises(AttributeError):
            fn(_H(), *args)
        with pytest.raises(AttributeError):
            fn(_H(_ACTIVE_HTTP_LOCK=threading.Lock()), *args)


def test_ambig_action_clarify():
    f = _core("_ambig_action_clarify")
    h = _H(_AMBIG_ACTION_RE=re.compile(r"(?i)^(otvori|pokreni)\b"), _re=re)
    assert f(h, "otvori to") is True
    assert f(h, "otvori /etc/hosts") is False
    assert f(h, "pokreni ~/x.sh") is False
    assert f(h, "otvori C:\\x") is False
    assert f(h, "otvori https://a.b") is False
    assert f(h, "zdravo") is False
    assert f(h, None) is False
    with pytest.raises(AttributeError):
        f(_H(), "x")
    with pytest.raises(AttributeError):
        f(_H(_AMBIG_ACTION_RE=re.compile("x")), "x")


def test_approval_strip_args():
    f = _core("_approval_strip_args")
    h = _H(_APPROVAL_FIELD="_appr")
    src = {"a": 1, "_appr": "tok"}
    r = f(h, src)
    assert r == {"a": 1} and "_appr" in src and r is not src
    same = {"a": 1}
    assert f(h, same) is same
    assert f(h, None) is None
    assert f(h, "s") == "s"
    assert f(h, ["_appr"]) == ["_appr"]
    with pytest.raises(AttributeError):
        f(_H(), {})


def test_approvals_hash():
    f = _core("_approvals_hash")
    h = _H(hashlib=hashlib, json=json)
    exp = hashlib.sha256(json.dumps({"tool": "t", "args": {"b": 1, "a": 2}}, sort_keys=True,
                                    separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    assert f(h, "t", {"a": 2, "b": 1}) == exp
    assert f(h, "t", {"b": 1, "a": 2}) == exp
    assert f(h, "t", None) == f(h, "t", "notdict") == f(h, "t", {})
    assert f(h, None, {}) == f(h, "", {})
    assert len(f(h, "t", {})) == 64
    assert f(h, "t", {"a": 1}) != f(h, "u", {"a": 1})
    assert len(f(h, "t", {"o": object})) == 64  # default=str
    fb = _H(hashlib=hashlib, json=_H(dumps=_boom))
    assert f(fb, "t", {"a": 1}) == hashlib.sha256(("%s|%r" % ("t", {"a": 1})).encode()).hexdigest()
    with pytest.raises(AttributeError):
        f(_H(json=json), "t", {})
    with pytest.raises(AttributeError):
        f(_H(hashlib=hashlib), "t", {})


def test_artikal_say():
    f = _core("_artikal_say")
    h = _H()
    rows = [("1", "Mlijeko", 1, "1.17", "kom", 5), ("2", "Hljeb", 2.5, 3, None, "n/a")]
    r = f(h, rows)
    assert r.startswith("**Cijena**\n\n| sifra | naziv | VPC | MPC (PDV 17%) | JM | stanje |")
    assert "| 1 | Mlijeko | 1.00 | 1.17 | kom | 5 |\n" in r
    assert "| 2 | Hljeb | 2.50 | 3.00 |  | n/a |\n" in r
    r = f(h, [], terms=["a", "b"], naslov="Ponuda")
    assert r.startswith("**Ponuda: a, b**") and r.endswith("|---|---|---|---|---|---|\n")
    assert f(h, [], terms=[]).startswith("**Cijena**")
    with pytest.raises(ValueError):
        f(h, [("1", "x", "abc", 1, "", 1)])
    with pytest.raises(ValueError):
        f(h, [("1", "x")])


def test_can_write_tools():
    f = _core("_can_write_tools")
    assert f(_H(_toolset_allowed=lambda n: n == "apply_patch")) is True
    assert f(_H(_toolset_allowed=lambda n: n == "shell")) is False
    assert f(_H(_toolset_allowed=lambda n: False)) is False
    assert f(_H(_toolset_allowed=_boom)) is True  # error -> permissive
    with pytest.raises(AttributeError):
        f(_H())


def test_cata_floor():
    f = _core("_cata_floor")
    seen = []
    pol = lambda sa, env: seen.append((sa, env)) or "P"
    h = _H(_cata_floor_policy=pol, _superadmin=lambda: True, os=_H(environ={"GAMA_ALLOW_CATASTROPHIC": "yes"}))
    assert f(h) == "P" and seen == [(True, "yes")]
    f(_H(_cata_floor_policy=pol, _superadmin=_boom, os=_H(environ={})))
    assert seen[-1] == (False, "")
    with pytest.raises(AttributeError):
        f(_H())
    with pytest.raises(AttributeError):
        f(_H(_cata_floor_policy=pol, _superadmin=lambda: 1))


def test_cc_mode(monkeypatch):
    f = _core("_cc_mode")
    h = _H(os=os)
    monkeypatch.delenv("GAMA_CODE_CONSTRAINT", raising=False)
    assert f(h) == "enforce"
    for v in ("0", "false", "OFF", " no ", "none", "disabled"):
        monkeypatch.setenv("GAMA_CODE_CONSTRAINT", v)
        assert f(h) == "off"
    for v in ("warn", "Warning", "soft", "log"):
        monkeypatch.setenv("GAMA_CODE_CONSTRAINT", v)
        assert f(h) == "warn"
    for v in ("", "enforce", "garbage", "1"):
        monkeypatch.setenv("GAMA_CODE_CONSTRAINT", v)
        assert f(h) == "enforce"
    with pytest.raises(AttributeError):
        f(_H())


def test_code_single_wanted():
    f = _core("_code_single_wanted")
    h = _H(_CODE_SINGLE_RE=re.compile(r"single"), _FAST_CODE_HARD_ACT_RE=re.compile(r"deploy"))
    assert f(h, "a single file") is True
    assert f(h, "single deploy") is False
    assert f(h, "nothing") is False
    assert f(h, "  ") is False
    assert f(h, "") is False
    assert f(h, None) is False
    with pytest.raises(AttributeError):
        f(_H(), "x")
    with pytest.raises(AttributeError):
        f(_H(_CODE_SINGLE_RE=re.compile("x")), "x")


def test_conv_mem_key():
    f = _core("_conv_mem_key")
    h = _H(_re=re)
    k = f(h, "s1", "  Hello   WORLD ")
    assert k == "s1|" + hashlib.sha1(b"hello world").hexdigest()[:16]
    assert f(h, "s1", "hello world") == k
    assert f(h, None, None) == "|" + hashlib.sha1(b"").hexdigest()[:16]
    assert f(h, "s", "a") != f(h, "s", "b")
    assert f(_H(_re=_H(sub=_boom)), "s", "x" * 200) == "s|" + "x" * 80  # fallback
    with pytest.raises(AttributeError):
        f(_H(), "s", "u")


def test_ct_base(tmp_path):
    f = _core("_ct_base")
    base = str(tmp_path / "chg")
    assert f(_H(CHANGES_DIR=base, os=os)) == base
    assert os.path.isdir(os.path.join(base, "rewind"))
    assert f(_H(CHANGES_DIR=base, os=os)) == base  # idempotent
    assert f(_H(CHANGES_DIR="x", os=_H(makedirs=_boom, path=os.path))) == "x"  # swallowed
    with pytest.raises(AttributeError):
        f(_H(os=os))
    with pytest.raises(AttributeError):
        f(_H(CHANGES_DIR=base))


def test_ct_index_read_disk(tmp_path):
    f = _core("_ct_index_read_disk")
    p = tmp_path / "idx.json"
    h = _H(CHANGES_INDEX=str(p), json=json)
    assert f(h) == []
    p.write_text("[1, 2]", encoding="utf-8")
    assert f(h) == [1, 2]
    p.write_text('{"a": 1}', encoding="utf-8")
    assert f(h) == []
    p.write_text("garbage", encoding="utf-8")
    assert f(h) == []
    p.write_text("[]", encoding="utf-8")
    assert f(h) == []
    with pytest.raises(AttributeError):
        f(_H(json=json))
    with pytest.raises(AttributeError):
        f(_H(CHANGES_INDEX="x"))


def test_ct_owner_for():
    f = _core("_ct_owner_for")
    h = _H(SESS_OWNERS={"s": {"h": "alice"}, "n": {"h": None}, "": {"h": "blank"}, "1": {"h": 5}},
           SESS_OWNERS_LOCK=threading.Lock())
    assert f(h, "s") == "alice"
    assert f(h, "n") == ""
    assert f(h, "zzz") == ""
    assert f(h, None) == "blank"
    assert f(h, 1) == "5"
    assert f(_H(SESS_OWNERS={}, SESS_OWNERS_LOCK=object()), "s") == ""  # swallowed
    with pytest.raises(AttributeError):
        f(_H(), "s")
    with pytest.raises(AttributeError):
        f(_H(SESS_OWNERS={}), "s")


def test_ct_shell_begin():
    f = _core("_ct_shell_begin")
    calls = []
    h = _H(_ct_shell_targets=lambda c, cwd: ["/t"] if c else [],
           _ct_begin=lambda kind, t: calls.append((kind, t)) or "TOK")
    assert f(h, "echo > /t", "/cwd") == "TOK"
    assert calls == [("shell", ["/t"])]
    assert f(h, "") is None
    assert f(_H(_ct_shell_targets=_boom, _ct_begin=_boom), "x") is None
    assert f(_H(_ct_shell_targets=lambda c, w: ["a"], _ct_begin=_boom), "x") is None
    with pytest.raises(AttributeError):
        f(_H(), "x")
    with pytest.raises(AttributeError):
        f(_H(_ct_begin=lambda *a: 1), "x")


def test_dead():
    f = _core("_dead")
    h = _H(_DEAD={"a": 500.0, "b": 1.0}, _DEAD_LOCK=threading.Lock(), time=_H(time=lambda: 1000.0))
    assert f(h, "a") is True  # 500 < 900
    assert f(h, "a", ttl=500) is False  # boundary: not strictly less
    assert f(h, "a", ttl=501) is True
    assert f(h, "b") is False
    assert f(h, "missing") is False
    assert f(_H(_DEAD={"a": 0}, _DEAD_LOCK=object(), time=_H(time=lambda: 1)), "a") is False  # swallowed
    with pytest.raises(AttributeError):
        f(_H(), "a")
    with pytest.raises(AttributeError):
        f(_H(_DEAD={}, _DEAD_LOCK=threading.Lock()), "a")


def test_dec_available():
    f = _core("_dec_available")
    now = _H(time=lambda: 100.0)
    assert f(_H(_DEC_BREAK={}, time=now)) is True
    assert f(_H(_DEC_BREAK={"until": 101}, time=now)) is False
    assert f(_H(_DEC_BREAK={"until": 100}, time=now)) is True  # boundary
    assert f(_H(_DEC_BREAK={"until": None}, time=now)) is True
    assert f(_H(_DEC_BREAK={"until": "zz"}, time=now)) is True  # swallowed
    with pytest.raises(AttributeError):
        f(_H())
    with pytest.raises(AttributeError):
        f(_H(_DEC_BREAK={}))


def test_deferred_enabled(monkeypatch):
    f = _core("_deferred_enabled")
    mk = lambda full, nl: _H(_deferred_full_enabled=full, _no_limit=nl, os=os)
    monkeypatch.delenv("GAMA_DEFERRED_TOOLS", raising=False)
    assert f(mk(lambda: True, lambda: True)) is True
    assert f(mk(lambda: True, lambda: False)) is False
    assert f(mk(lambda: False, lambda: True)) is False
    assert f(mk(_boom, lambda: True)) is False
    for v in ("1", "TRUE", " on ", "yes"):
        monkeypatch.setenv("GAMA_DEFERRED_TOOLS", v)
        assert f(mk(_boom, _boom)) is True
    monkeypatch.setenv("GAMA_DEFERRED_TOOLS", "0")
    assert f(mk(lambda: False, lambda: False)) is False
    with pytest.raises(AttributeError):
        f(_H())
    with pytest.raises(AttributeError):
        f(_H(_deferred_full_enabled=lambda: 1, os=os))


def test_ev_green(monkeypatch):
    f = _core("_ev_green")
    ge = types.ModuleType("gama_evidence")
    ge.get = lambda sid: {"sid": sid}
    ge.has_edits = lambda b: True
    ge.green_test = lambda b: b["sid"] == "ok"
    monkeypatch.setitem(sys.modules, "gama_evidence", ge)
    h = _H()
    assert f(h, "ok") is True
    assert f(h, "no") is False
    ge.has_edits = lambda b: False
    assert f(h, "ok") is False
    ge.get = _boom
    assert f(h, "ok") is False  # swallowed
    monkeypatch.setitem(sys.modules, "gama_evidence", None)  # import failure
    assert f(h, "ok") is False


def test_evlog_path():
    f = _core("_evlog_path")
    h = _H(_EV_LOG_DIR="/logs", os=os)
    assert f(h, "abc") == "/logs/" + hashlib.sha256(b"ev|abc").hexdigest()[:32] + ".jsonl"
    assert f(h, None) == "/logs/" + hashlib.sha256(b"ev|").hexdigest()[:32] + ".jsonl"
    assert f(h, "a") != f(h, "b")
    with pytest.raises(AttributeError):
        f(_H(os=os), "a")
    with pytest.raises(AttributeError):
        f(_H(_EV_LOG_DIR="/l"), "a")
