"""Batch 139 group A: wrapper forwarding (static AST) and package behavior with fakes.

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
import types
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_TREE = ast.parse((ROOT / "gama_harness.py").read_text(encoding="utf-8"))
NODEF = inspect.Parameter.empty

SPEC = {
    "_wa_guard": ("gama_core.integrations.wa_guard", [("number", NODEF), ("sender", None)]),
    "_workdir_directive_root": ("gama_core.tools.workdir_directive_root", []),
    "brain_ask": ("gama_core.memory.brain_ask", [("q", NODEF), ("source", "auto")]),
    "motor_ask": ("gama_core.llm.motor_ask", [("q", NODEF)]),
    "os_search": ("gama_core.tools.os_search", [("q", NODEF), ("k", 5)]),
    "_calc_ctx_set": ("gama_core.runtime.calc_ctx_set", [("sid", NODEF), ("base", NODEF), ("rate", 0.0)]),
    "_cancel_sid_io": ("gama_core.runtime.cancel_sid_io", [("sid", NODEF)]),
    "_cascade_mod": ("gama_core.integrations.cascade_mod", []),
    "_cc_self_calls": ("gama_core.validation.cc_self_calls", [("node", NODEF), ("name", NODEF)]),
    "_conv_mem_clean": ("gama_core.memory.conv_mem_clean", [("t", NODEF), ("n", 2000)]),
    "_conv_mem_line": ("gama_core.memory.conv_mem_line", [("it", NODEF)]),
    "_ct_index_write": ("gama_core.storage.ct_index_write", [("items", NODEF)]),
    "_db_from_text": ("gama_core.business.db_from_text", [("t", NODEF)]),
    "_dev_bin": ("gama_core.tools.dev_bin", [("cwd", NODEF), ("name", NODEF)]),
    "_eph_can_access_sub": ("gama_core.sessions.eph_can_access_sub", [("sid", NODEF), ("token", NODEF)]),
    "_esc_limits": ("gama_core.runtime.esc_limits", []),
    "_extract_b64": ("gama_core.media.extract_b64", [("res", NODEF)]),
    "_eyes_bytes": ("gama_core.media.eyes_bytes", [("node", NODEF), ("ttl", None)]),
    "_git_pr": ("gama_core.tools.git_pr", [("args", NODEF)]),
    "_hist_store_utext": ("gama_core.sessions.hist_store_utext", [("sid", NODEF), ("text", NODEF)]),
    "_hook_expand_env": ("gama_core.hooks.hook_expand_env", [("s", NODEF)]),
    "_idem_load": ("gama_core.storage.idem_load", [("sid", NODEF)]),
    "_intent_get": ("gama_core.agent.intent_get", [("sid", None)]),
    "_intent_needs_repo": ("gama_core.agent.intent_needs_repo", [("text", None), ("sid", None)]),
    "_is_followup": ("gama_core.text.is_followup", [("text", NODEF), ("hist", NODEF)]),
    "_lean_prompt_block": ("gama_core.agent.lean_prompt_block", []),
    "_model_health": ("gama_core.llm.model_health", []),
    "_nt3_ask_status": ("gama_core.tools.nt3_ask_status", [("rec", NODEF), ("now", None)]),
    "_nt4_mcp_state": ("gama_core.tools.nt4_mcp_state", [("mgr", NODEF)]),
    "_nt4_unwrap": ("gama_core.tools.nt4_unwrap", [("r", NODEF)]),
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

def _wa_num(x):
    return re.sub(r"\D", "", str(x or ""))


def test_wa_guard():
    f = _core("_wa_guard")
    h = _H(CONFIG={}, _wa_num=_wa_num)
    assert f(h, "+387 61-111-222") == (True, "38761111222")
    assert f(h, "abc") == (False, "neispravan broj")
    assert f(h, "") == (False, "neispravan broj")
    h.CONFIG = {"wa_owner": "387600", "wa_allow": ["38761111222"]}
    assert f(h, "38761111222", sender="387600") == (True, "38761111222")
    ok, msg = f(h, "38761111222", sender="999")
    assert not ok and "owner-gate" in msg
    ok, msg = f(h, "38762000000", sender="387600")
    assert not ok and "wa_allow" in msg and "38762000000" in msg
    assert f(h, "38761111222")[0] is True  # sender None skips owner gate
    with pytest.raises(AttributeError):
        f(_H(), "1")
    with pytest.raises(AttributeError):
        f(_H(CONFIG={}), "1")


def test_workdir_directive_root(tmp_path):
    f = _core("_workdir_directive_root")
    txt = "Radi isključivo u direktoriju `%s` molim" % tmp_path
    h = _H(_cur_user=lambda: txt, _re=re, os=os)
    assert f(h) == (os.path.realpath(str(tmp_path)), txt)
    rel = "radi ISKLJUCIVO u direktoriju `rel/dir`"
    r = f(_H(_cur_user=lambda: rel, _re=re, os=os))
    assert r[1] == rel and r[0] == os.path.realpath("rel/dir")  # realpath absolutizes
    assert f(_H(_cur_user=lambda: "nista", _re=re, os=os)) == ("", "nista")
    assert f(_H(_cur_user=lambda: None, _re=re, os=os)) == ("", "")
    assert f(_H(_cur_user=_boom, _re=re, os=os)) == ("", "")
    with pytest.raises(AttributeError):
        f(_H(_cur_user=lambda: ""))


def test_workdir_directive_root_tilde():
    f = _core("_workdir_directive_root")
    h = _H(_cur_user=lambda: "radi isključivo u direktoriju `~`", _re=re, os=os)
    assert f(h)[0] == os.path.realpath(os.path.expanduser("~"))


def test_brain_ask():
    f = _core("brain_ask")
    calls = []

    def gw(q):
        calls.append(("gw", q))
        return {"ok": True, "answer": "gw-ans"}

    def motor(q):
        calls.append(("motor", q))
        return {"ok": True, "answer": "motor-ans"}

    h = _H(_re=re, gw_llm=gw, motor_ask=motor)
    assert f(h, "") == {"ok": False, "err": "no questions"}
    assert f(h, None) == {"ok": False, "err": "no questions"}
    assert f(h, "what is sky")["answer"] == "gw-ans"
    assert f(h, "koliko je kupaca")["answer"] == "motor-ans"  # db question
    assert f(h, "item 12345")["answer"] == "motor-ans"  # digits -> db
    assert f(h, "koliko je kupaca", source="gateway")["answer"] == "gw-ans"
    h.gw_llm = lambda q: {"ok": False}
    assert f(h, "hello")["answer"] == "motor-ans"  # gateway fallback
    h.gw_llm = lambda q: {"ok": True, "answer": ""}
    assert f(h, "hello")["answer"] == "motor-ans"
    calls.clear()
    h.gw_llm = gw
    assert f(h, "hello", source="motor")["answer"] == "motor-ans"
    assert calls == [("motor", "hello")]
    with pytest.raises(AttributeError):
        f(_H(_re=re, gw_llm=gw), "x")


class _Resp:
    def __init__(self, data, fail=False):
        self.data, self.fail = data, fail

    def raise_for_status(self):
        if self.fail:
            raise RuntimeError("500")

    def json(self):
        return self.data


def test_motor_ask(monkeypatch):
    f = _core("motor_ask")
    monkeypatch.delenv("GAMA_HC_TOKEN", raising=False)
    seen = {}

    def post(url, json=None, headers=None, timeout=None):
        seen.update(url=url, json=json, headers=headers, timeout=timeout)
        return _Resp({"answer": "A"})

    h = _H(CONFIG={"hc_tok": "cfgtok"}, os=os, requests=types.SimpleNamespace(post=post))
    assert f(h, "q1") == {"ok": True, "answer": "A", "via": "motor"}
    assert seen["url"] == "http://127.0.0.1:7200/ask"
    assert seen["headers"] == {"X-Token": "cfgtok"} and seen["timeout"] == 20
    assert seen["json"] == {"q": "q1", "model": "agent", "tok": "cfgtok"}
    monkeypatch.setenv("GAMA_HC_TOKEN", "envtok")
    h.CONFIG["motor_ask"] = "http://example.invalid/x"
    f(h, "q2")
    assert seen["url"] == "http://example.invalid/x" and seen["headers"]["X-Token"] == "envtok"
    h.requests = None
    assert f(h, "q") == {"ok": False, "err": "requests is not installed"}
    h.requests = types.SimpleNamespace(post=lambda *a, **k: _Resp({}, fail=True))
    r = f(h, "q")
    assert r["ok"] is False and r["err"].startswith("motor: ")
    h.requests = types.SimpleNamespace(post=lambda *a, **k: _Resp(None))
    assert f(h, "q")["answer"] == ""
    with pytest.raises(AttributeError):
        f(_H(CONFIG={}, os=os), "q")


def test_os_search(monkeypatch):
    f = _core("os_search")
    captured = {}
    hits = {"hits": {"hits": [
        {"_source": {"path": "a.md", "content": "x" * 900}, "_score": 1.5},
        {"_source": {}, "_score": 0.1},
    ]}}

    def post(url, json=None, timeout=None):
        captured.update(url=url, json=json, timeout=timeout)
        return _Resp(hits)

    fake = types.ModuleType("requests")
    fake.post = post
    monkeypatch.setitem(sys.modules, "requests", fake)
    r = f(_H(), "q" * 300, k=3)
    assert len(r) == 2 and r[0]["ref"] == "a.md" and r[0]["score"] == 1.5
    assert len(r[0]["text"]) == 600
    assert r[1] == {"ref": None, "score": 0.1, "text": ""}
    assert captured["json"]["size"] == 3
    assert len(captured["json"]["query"]["multi_match"]["query"]) == 200
    assert captured["timeout"] == 8
    f(_H(), "q")
    assert captured["json"]["size"] == 5
    fake.post = lambda *a, **k: _Resp(None)
    assert f(_H(), "q") == []
    fake.post = _boom
    assert f(_H(), "q") == []  # swallowed, no network


def test_calc_ctx_set():
    f = _core("_calc_ctx_set")
    h = _H(_CALC_CTX={}, time=types.SimpleNamespace(time=lambda: 7.0))
    f(h, "s1", "100.5")
    assert h._CALC_CTX["s1"] == {"base": 100.5, "rate": 0.0, "ts": 7.0}
    f(h, "s1", 1, rate=None)
    assert h._CALC_CTX["s1"]["rate"] == 0.0
    f(h, "s2", 2, rate="0.17")
    assert h._CALC_CTX["s2"]["rate"] == 0.17
    f(h, "", 5)
    f(h, None, 5)
    assert "" not in h._CALC_CTX
    f(h, "bad", "notnum")  # swallowed
    assert "bad" not in h._CALC_CTX
    h2 = _H(_CALC_CTX={"k%d" % i: {} for i in range(500)}, time=h.time)
    f(h2, "new", 1)
    assert len(h2._CALC_CTX) == 401 and "k0" not in h2._CALC_CTX and "new" in h2._CALC_CTX
    with pytest.raises(AttributeError):
        f(_H(_CALC_CTX={}), "s", 1)


def test_cancel_sid_io():
    f = _core("_cancel_sid_io")
    log = []
    h = _H(_active_resp_close=lambda s: log.append(("c", s)),
           _kill_active_pgids=lambda s: log.append(("k", s)))
    f(h, "sid")
    f(h, None)
    assert log == [("c", "sid"), ("k", "sid"), ("c", ""), ("k", "")]
    h2 = _H(_active_resp_close=_boom, _kill_active_pgids=lambda s: log.append("k2"))
    f(h2, "x")
    assert log[-1] == "k2"
    h3 = _H(_active_resp_close=lambda s: 1, _kill_active_pgids=_boom)
    assert f(h3, "x") is None
    with pytest.raises(AttributeError):
        f(_H(_active_resp_close=lambda s: 1), "s")


def test_cascade_mod(monkeypatch):
    f = _core("_cascade_mod")
    h = _H(_VC_MOD={"tried": True, "mod": "cached"})
    assert f(h) == "cached"
    fake = types.ModuleType("gama_verify_cascade")
    monkeypatch.setitem(sys.modules, "gama_verify_cascade", fake)
    h = _H(_VC_MOD={"tried": False, "mod": None})
    assert f(h) is fake and h._VC_MOD["tried"] is True
    monkeypatch.setitem(sys.modules, "gama_verify_cascade", None)  # ImportError
    h = _H(_VC_MOD={"tried": False, "mod": "old"})
    assert f(h) is None and h._VC_MOD["tried"] is True
    assert f(h) is None
    with pytest.raises(AttributeError):
        f(_H())


def test_cc_self_calls():
    f = _core("_cc_self_calls")
    tree = ast.parse("def g():\n    foo(1)\n    self.bar()\n")
    assert f(None, tree, "foo") is True
    assert f(None, tree, "bar") is True
    assert f(None, tree, "baz") is False
    assert f(None, ast.parse("x = foo"), "foo") is False  # reference, not call
    assert f(None, ast.parse("pass"), "foo") is False
    assert f(None, ast.parse("a.foo.bar()"), "foo") is False
    assert f(_H(), ast.parse("foo()"), "foo") is True  # harness unused


def test_conv_mem_clean():
    f = _core("_conv_mem_clean")
    h = _H(_re=re, _secret_scrub=lambda s: s.replace("SECRET", "***"))
    assert f(h, "  a \n\t b   SECRET  ") == "a b ***"
    assert f(h, None) == ""
    assert f(h, "x" * 10, n=4) == "xxxx"
    assert len(f(h, "y" * 5000)) == 2000
    assert f(h, "abc", n=0) == ""
    h2 = _H(_re=re, _secret_scrub=_boom)
    assert f(h2, " raw  text ") == "raw text"
    h3 = _H(_re=types.SimpleNamespace(sub=_boom), _secret_scrub=lambda s: s)
    assert f(h3, " keep  x ") == " keep  x "  # sub failed -> unchanged (no strip)
    with pytest.raises(AttributeError):
        f(_H(_re=re), "x")


def test_conv_mem_line():
    f = _core("_conv_mem_line")
    import time as _t
    h = _H(time=_t)
    it = {"ts": 0, "u": "U" * 300, "a": "A" * 400, "sid": "abcdefghijkl", "topic": "T" * 100}
    s = f(h, it)
    assert s.startswith("- [") and " · sid abcdefgh · " + "T" * 70 + "]" in s
    assert "K: " + "U" * 180 + " | A: " + "A" * 260 in s
    assert "U" * 181 not in s and "A" * 261 not in s
    s2 = f(h, {"ts": 1700000000, "u": "q", "a": "a"})
    assert s2.endswith("K: q | A: a") and "·" in s2
    assert _t.strftime("%Y-%m-%d %H:%M", _t.localtime(1700000000)) in s2
    assert "T" not in s2.split("]")[0]
    s3 = f(h, {"ts": "bad"})
    assert s3 == "- [ · sid ] K:  | A: " or s3.startswith("- [")
    with pytest.raises(AttributeError):
        f(_H(), {})


def test_ct_index_write(tmp_path):
    f = _core("_ct_index_write")
    idx = tmp_path / "index.json"
    called = []
    h = _H(CHANGES_INDEX=str(idx), _ct_base=lambda: called.append(1), json=json, os=os, threading=threading)
    assert f(h, [{"a": "č"}]) is True
    assert json.loads(idx.read_text(encoding="utf-8")) == [{"a": "č"}]
    assert "č" in idx.read_text(encoding="utf-8")  # ensure_ascii False
    assert called == [1]
    assert [p.name for p in tmp_path.iterdir()] == ["index.json"]  # tmp replaced
    assert f(h, []) is True and json.loads(idx.read_text()) == []
    assert f(h, [object()]) is False  # not serializable
    h.CHANGES_INDEX = str(tmp_path / "nodir" / "i.json")
    assert f(h, []) is False
    h.CHANGES_INDEX = str(idx)
    h._ct_base = _boom
    assert f(h, []) is False
    with pytest.raises(AttributeError):
        f(_H(CHANGES_INDEX="x"), [])


@pytest.mark.parametrize("t,exp", [
    ("pokazi appdb2 kupce", "appdb2"), ("APPDB3", "appdb3"), ("iz appdb4", "appdb4"),
    ("appdb", "appdb"), ("nista", "appdb"), ("", "appdb"), (None, "appdb"),
    ("appdb2 i appdb3", "appdb2"), ("appdb4 appdb3", "appdb3"),
])
def test_db_from_text(t, exp):
    assert _core("_db_from_text")(_H(), t) == exp


def test_dev_bin(tmp_path):
    f = _core("_dev_bin")
    h = _H(_dev_have=lambda n: False, os=os)
    assert f(h, str(tmp_path), "tsc") == []
    h._dev_have = lambda n: n == "npx"
    assert f(h, str(tmp_path), "tsc") == ["npx", "--no-install", "tsc"]
    h._dev_have = lambda n: n in ("tsc", "npx")
    assert f(h, str(tmp_path), "tsc") == ["tsc"]
    b = tmp_path / "node_modules" / ".bin"
    b.mkdir(parents=True)
    p = b / "tsc"
    p.write_text("#!/bin/sh\n")
    p.chmod(0o644)
    assert f(h, str(tmp_path), "tsc") == ["tsc"]  # not executable
    p.chmod(0o755)
    if os.access(str(p), os.X_OK):
        assert f(h, str(tmp_path), "tsc") == [str(p)]
    with pytest.raises(AttributeError):
        f(_H(os=os), str(tmp_path), "x")


def test_eph_can_access_sub():
    f = _core("_eph_can_access_sub")
    h = _H(_eph_token=lambda t: {"sid": "parent"} if t == "ok" else None,
           _sub_parent_of=lambda sid: "parent" if sid == "child" else "")
    assert f(h, "child", "ok") is True
    assert f(h, "other", "ok") is False
    assert f(h, "child", "bad") is False
    h._eph_token = lambda t: {"sid": ""}
    assert f(h, "x", "t") is False  # empty parent sid never matches
    h._eph_token = lambda t: {}
    assert f(h, "x", "t") is False
    h._eph_token = _boom
    assert f(h, "child", "ok") is False
    h._eph_token = lambda t: "notdict"
    assert f(h, "child", "ok") is False  # .get raises -> False
    with pytest.raises(AttributeError):
        f(_H(_eph_token=lambda t: None), "a", "b")


def test_esc_limits(monkeypatch):
    f = _core("_esc_limits")
    h = _H(os=os)
    monkeypatch.delenv("GAMA_OPENCODE_MAX_CALLS", raising=False)
    monkeypatch.delenv("GAMA_OPENCODE_MAX_USD", raising=False)
    assert f(h) == (1, 0.02)
    monkeypatch.setenv("GAMA_OPENCODE_MAX_CALLS", "3.9")
    monkeypatch.setenv("GAMA_OPENCODE_MAX_USD", "0.5")
    assert f(h) == (3, 0.5)
    monkeypatch.setenv("GAMA_OPENCODE_MAX_CALLS", "-4")
    monkeypatch.setenv("GAMA_OPENCODE_MAX_USD", "-1")
    assert f(h) == (1, 0.0)
    monkeypatch.setenv("GAMA_OPENCODE_MAX_CALLS", "junk")
    monkeypatch.setenv("GAMA_OPENCODE_MAX_USD", "junk")
    assert f(h) == (1, 0.02)
    monkeypatch.setenv("GAMA_OPENCODE_MAX_CALLS", "")
    monkeypatch.setenv("GAMA_OPENCODE_MAX_USD", "")
    assert f(h) == (1, 0.02)
    with pytest.raises(AttributeError):
        f(_H())


def test_extract_b64():
    f = _core("_extract_b64")
    big = "A" * 40
    assert f(None, {"png_b64": big}) == big
    assert f(None, {"b64": "short"}) == ""
    assert f(None, {"image": "data:image/png;base64," + big}) == big
    assert f(None, {"image": "data:" + "x" * 40}) == ""  # data: without comma
    assert f(None, {"b64": "short", "data": big}) == big
    assert f(None, {"png_b64": 123, "jpg_b64": big}) == big
    assert f(None, {"b64": "B" * 32}) == ""  # needs > 32
    assert f(None, {"b64": "B" * 33}) == "B" * 33
    assert f(None, {}) == ""
    assert f(None, None) == ""
    assert f(None, "string") == ""
    assert f(None, [big]) == ""


def test_eyes_bytes():
    f = _core("_eyes_bytes")
    now = [1000.0]
    h = _H(EYES_LATEST={"cam": {"ts": 990.0, "jpg": b"J"}, "old": {"ts": 0, "jpg": b"O"},
                        "?": {"ts": 999.0, "jpg": b"Q"}},
           EYES_LOCK=threading.Lock(), EYES_TTL=30.0,
           time=types.SimpleNamespace(time=lambda: now[0]))
    assert f(h, "cam") == b"J"
    assert f(h, " CAM ") == b"J"
    assert f(h, "old") is None
    assert f(h, "nonexistent") is None
    assert f(h, "cam", ttl=5) is None
    assert f(h, "cam", ttl="20") == b"J"
    assert f(h, None) == b"Q"
    assert f(h, "") == b"Q"
    now[0] = 1021.0
    assert f(h, "cam") is None  # 31s > 30
    with pytest.raises(AttributeError):
        f(_H(EYES_LATEST={}, EYES_LOCK=threading.Lock()), "n")


def test_git_pr(monkeypatch):
    f = _core("_git_pr")
    fake = types.ModuleType("gama_git_native")
    got = {}

    def pr(**kw):
        got.update(kw)
        return {"ok": True}

    fake.pr = pr
    monkeypatch.setitem(sys.modules, "gama_git_native", fake)
    assert f(None, {"repo": "/r", "title": "T", "confirm": 1}) == {"ok": True}
    assert got == {"repo": "/r", "title": "T", "body": "", "base": None,
                   "head": None, "draft": False, "confirm": True}
    f(None, {"body": "B", "draft": "yes", "base": "main", "head": "feat"})
    assert got["body"] == "B" and got["draft"] is True and got["confirm"] is False
    f(None, None)
    assert got["repo"] is None and got["body"] == ""
    fake.pr = _boom
    r = f(None, {})
    assert r["ok"] is False and r["err"].startswith("git_pr: ")
    monkeypatch.setitem(sys.modules, "gama_git_native", None)
    r = f(None, {})
    assert r["ok"] is False and r["err"].startswith("git_pr: ")


def test_hist_store_utext():
    f = _core("_hist_store_utext")
    cv = contextvars.ContextVar("c", default=None)
    h = _H(_CHAT_HIST_CTX=cv)
    assert f(h, "s", "full text") == "full text"
    assert f(h, "s", None) == ""
    cv.set(("s", "user msg"))
    assert f(h, "s", "full text + PRILOZI") == "user msg"
    assert f(h, "other", "full") == "full"
    cv.set(("s", "   "))
    assert f(h, "s", "full") == "full"
    cv.set(("s", None))
    assert f(h, "s", "full") == "full"
    cv.set(("s",))  # malformed -> IndexError swallowed
    assert f(h, "s", "full") == "full"
    cv.set((5, "m"))
    assert f(h, "5", "x") == "m"
    with pytest.raises(AttributeError):
        f(_H(), "s", "t")


def test_hook_expand_env(monkeypatch):
    f = _core("_hook_expand_env")
    monkeypatch.setenv("MY_VAR", "val")
    monkeypatch.setenv("MY_TOKEN", "sekret")
    monkeypatch.delenv("NOPE_X", raising=False)
    sens = re.compile(r"(?i)token|secret|key|pass")
    h = _H(_HOOK_ENV_SENS=sens, _re=re, os=os)
    assert f(h, "a ${MY_VAR} b") == "a val b"
    assert f(h, "${MY_TOKEN}") == ""
    assert f(h, "x${NOPE_X}y") == "xy"
    assert f(h, "${1BAD} $PLAIN ${}") == "${1BAD} $PLAIN ${}"
    assert f(h, "${MY_VAR}${MY_VAR}") == "valval"
    assert f(h, 42) == "42"
    h2 = _H(_HOOK_ENV_SENS=sens, _re=types.SimpleNamespace(sub=_boom), os=os)
    assert f(h2, "raw ${MY_VAR}") == "raw ${MY_VAR}"
    with pytest.raises(AttributeError):
        f(_H(_re=re, os=os), "s")


def test_idem_load(tmp_path):
    f = _core("_idem_load")
    good = tmp_path / "g.json"
    good.write_text('{"a": 1}', encoding="utf-8")
    lst = tmp_path / "l.json"
    lst.write_text("[1]")
    bad = tmp_path / "b.json"
    bad.write_text("{oops")
    link = tmp_path / "link.json"
    link.symlink_to(good)
    paths = {"good": str(good), "list": str(lst), "bad": str(bad), "link": str(link),
             "missing": str(tmp_path / "none.json"), "none": None, "dir": str(tmp_path)}
    h = _H(_idem_path=lambda sid: paths.get(sid), json=json, os=os)
    assert f(h, "good") == {"a": 1}
    assert f(h, "list") == {}
    assert f(h, "bad") == {}
    assert f(h, "link") == {}  # symlink refused
    assert f(h, "missing") == {}
    assert f(h, "none") == {}
    assert f(h, "dir") == {}
    assert f(h, "unknown") == {}
    with pytest.raises(AttributeError):
        f(_H(_idem_path=lambda s: None, json=json), "s")


def test_intent_get():
    f = _core("_intent_get")
    tls = threading.local()
    h = _H(_INTENT_BY_SID={"s1": {"p": 1}, "x" * 80: {"long": True}}, _INTENT_TLS=tls)
    assert f(h) is None
    assert f(h, "s1") == {"p": 1}
    assert f(h, "nope") is None
    assert f(h, "x" * 120) == {"long": True}  # sid truncated to 80
    tls.plan = {"tls": 1}
    assert f(h, "s1") == {"tls": 1}
    assert f(h) == {"tls": 1}
    tls.plan = {}
    assert f(h, "s1") == {"p": 1}
    h2 = _H(_INTENT_BY_SID=None, _INTENT_TLS=threading.local())
    assert f(h2, "s") is None  # AttributeError swallowed inside try
    with pytest.raises(AttributeError):
        f(_H(_INTENT_BY_SID={}))


def test_intent_needs_repo():
    f = _core("_intent_needs_repo")

    def mk(desktop=False, plan=None, got=None):
        return _H(_intent_get=lambda sid: got, _intent_plan=lambda text=None, sid=None: plan,
                  _product_desktop=lambda: desktop, _re=re)

    assert f(mk(desktop=True), text="popravi bug u main.py") is True
    assert f(mk(desktop=True, plan={"needs_repo": False}), text="hello there") is False
    assert f(mk(desktop=True, plan={"needs_repo": False}), text="fix login") is True
    assert f(mk(desktop=True, plan={"needs_repo": False}), text=None) is False
    assert f(mk(plan={"needs_repo": False}), text="fix login") is False  # not desktop
    assert f(mk(plan={"needs_repo": True})) is True
    assert f(mk()) is True  # no plan -> True
    assert f(mk(plan=None, got={"needs_repo": False})) is False  # falls back to _intent_get
    assert f(mk(plan={})) is True  # empty plan falsy -> True
    assert f(mk(plan={"x": 1})) is False  # plan w/o key
    h = mk()
    h._intent_plan = _boom
    assert f(h, text="x") is True
    with pytest.raises(AttributeError):
        f(_H(_intent_get=1, _intent_plan=1, _product_desktop=1))


def test_is_followup():
    f = _core("_is_followup")
    h = _H(_FOLLOW_RE=re.compile(r"(?i)^\s*(a |i |nastavi)"))
    assert f(h, "nastavi", ["h"]) is True
    assert f(h, "nastavi", []) is False
    assert f(h, "nastavi", None) is False
    assert f(h, "hello", ["h"]) is False
    assert f(h, "nastavi" + " x" * 80, ["h"]) is False  # >120 chars
    assert f(h, "nastavi" + "x" * 113, ["h"]) is True  # exactly 120
    assert f(h, "nastavi" + "x" * 114, ["h"]) is False  # 121
    assert f(h, None, ["h"]) is False
    assert f(_H(_FOLLOW_RE=types.SimpleNamespace(search=_boom)), "x", ["h"]) is False
    with pytest.raises(AttributeError):
        f(_H(), "x", ["h"])


def test_lean_prompt_block():
    s = _core("_lean_prompt_block")(_H())
    assert s.startswith("\n\nSMALL_MODEL_LEAN_V1")
    for i in range(1, 7):
        assert "%d) " % i in s
    assert "tool_search" in s and "fs_read" in s
    assert _core("_lean_prompt_block")(None) == s


def test_model_health():
    f = _core("_model_health")
    h = _H(MODEL_ALIASES={"a": "b"}, _model_canonical=lambda: "canon",
           _model_state=lambda: {"actual": "other", "calls": "4", "ts": 123.7})
    r = f(h)
    assert r == {"model": "canon", "model_actual": "other", "model_alias": True,
                 "model_alias_map": {"a": "b"}, "model_calls": 4, "model_ts": 123}
    assert r["model_alias_map"] is not h.MODEL_ALIASES  # copy
    h._model_state = lambda: {}
    r = f(h)
    assert r["model_actual"] == "canon" and r["model_alias"] is False
    assert r["model_calls"] == 0 and r["model_ts"] is None
    h._model_state = lambda: {"actual": "canon", "ts": 0}
    r = f(h)
    assert r["model_alias"] is False and r["model_ts"] is None
    h._model_canonical = lambda: ""
    h._model_state = lambda: {}
    assert f(h)["model_alias"] is False
    with pytest.raises(AttributeError):
        f(_H(MODEL_ALIASES={}, _model_canonical=lambda: "c"))
    h._model_state = lambda: {"calls": "bad"}
    with pytest.raises(ValueError):
        f(h)


def test_nt3_ask_status():
    f = _core("_nt3_ask_status")
    h = _H(time=types.SimpleNamespace(time=lambda: 1000.0))
    assert f(h, {"status": "answered"}) == "answered"
    assert f(h, {"status": "answered", "ts": 0}, now=10 ** 9) == "answered"
    assert f(h, {"status": "pending", "ts": 900}) == "pending"
    assert f(h, {"status": "pending", "ts": 600}) == "expired"  # 400 > 300
    assert f(h, {"ts": 600}) == "expired"  # default pending
    assert f(h, {"ts": 600, "timeout_s": 1000}) == "pending"
    assert f(h, {"ts": 990, "timeout_s": 5}, now=1000) == "expired"
    assert f(h, {"ts": 990, "timeout_s": 10}, now=1000) == "pending"  # boundary: not >
    assert f(h, {"ts": "bad"}) == "pending"  # swallowed
    assert f(h, None) == "pending"
    assert f(h, {}, now=5) == "pending"
    with pytest.raises(AttributeError):
        f(_H(), {})


def test_nt4_mcp_state():
    f = _core("_nt4_mcp_state")

    class Mgr:
        def status(self):
            return {"b": {"alive": 1, "tools": "3"}, "a": {"alive": 0}, "c": None}

    h = _H(_mcp_is_mgr=lambda m: True)
    assert f(h, Mgr()) == [{"name": "a", "alive": False, "tools": 0},
                           {"name": "b", "alive": True, "tools": 3},
                           {"name": "c", "alive": False, "tools": 0}]
    assert f(_H(_mcp_is_mgr=lambda m: False), Mgr()) == []
    assert f(h, object()) == []  # status missing -> swallowed
    assert f(h, types.SimpleNamespace(status=_boom)) == []
    assert f(h, types.SimpleNamespace(status=lambda: None)) == []
    with pytest.raises(AttributeError):
        f(_H(), Mgr())


def test_nt4_unwrap():
    f = _core("_nt4_unwrap")
    assert f(None, {"out": {"x": 1}, "node": "n"}) == {"x": 1}
    assert f(None, {"out": {"x": 1}, "via": "v", "err": "E"}) == {"x": 1, "err": "E"}
    assert f(None, {"out": {"err": "inner"}, "node": "n", "err": "E"}) == {"err": "inner"}
    assert f(None, {"out": "txt", "node": "n", "ok": 1}) == {"ok": True, "out": "txt", "err": None}
    assert f(None, {"out": "txt", "via": "v", "err": "e"}) == {"ok": False, "out": "txt", "err": "e"}
    assert f(None, {"out": None, "node": "n"}) == {"out": None, "node": "n"}
    assert f(None, {"out": "t"}) == {"out": "t"}  # no node/via
    assert f(None, {"ok": True}) == {"ok": True}
    assert f(None, "str") == {"ok": False, "err": "str"}
    assert f(None, None) == {"ok": False, "err": "None"}
    assert len(f(None, "e" * 500)["err"]) == 200
    src = {"out": {"x": 1}, "node": "n"}
    f(None, src)
    assert src["out"] == {"x": 1}
    o = {"k": 1}
    assert f(None, {"out": o, "node": "n"}) is not o
