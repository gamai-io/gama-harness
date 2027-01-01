"""Batch 143 group A: wrapper forwarding (static AST) and package behavior with fakes.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import hashlib
import inspect
import os
import re
import sys
import threading
import types
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
HARNESS_TREE = ast.parse(HARNESS_SRC)
NODEF = inspect.Parameter.empty

SPEC = {
    "_recipe_run": ("gama_core.agent.recipe_run", [("args", NODEF)]),
    "_region_str": ("gama_core.text.region_str", [("region", NODEF)]),
    "_require_sandbox_enabled": ("gama_core.security.require_sandbox_enabled", []),
    "_review_diff": ("gama_core.validation.review_diff", [("args", NODEF)]),
    "_review_is_code_path": ("gama_core.validation.review_is_code_path", [("p", NODEF)]),
    "_rg2_mode": ("gama_core.tools.rg2_mode", []),
    "_sc_candidate": ("gama_core.sessions.sc_candidate", [("name", NODEF), ("text", NODEF)]),
    "_sess_owner_ok": ("gama_core.sessions.sess_owner_ok", [("sid", NODEF), ("token", NODEF)]),
    "_sister_kind": ("gama_core.agent.sister_kind", [("text", NODEF)]),
    "_slash_model_set": ("gama_core.sessions.slash_model_set", [("sid", NODEF), ("model", NODEF)]),
    "_sql_intent": ("gama_core.business.sql_intent", [("text", NODEF)]),
    "_stable_sys_code": ("gama_core.validation.stable_sys_code", [("s", NODEF)]),
    "_stop_file_legacy": ("gama_core.runtime.stop_file_legacy", [("sid", None)]),
    "_subagent_spend_snapshot": ("gama_core.runtime.subagent_spend_snapshot", []),
    "_tool_mode_norm": ("gama_core.tools.tool_mode_norm", [("v", NODEF)]),
    "_update_sha256_file": ("gama_core.runtime.update_sha256_file", [("path", NODEF)]),
    "_update_version_tuple": ("gama_core.runtime.update_version_tuple", [("v", NODEF)]),
    "free_api_list": ("gama_core.runtime.free_api_list", [("cat", None)]),
    "make_doc": ("gama_core.tools.make_doc", [("kind", "docx"), ("title", None), ("paras", None),
                                              ("cols", None), ("rows", None), ("spec", None), ("table", None)]),
    "make_pdf": ("gama_core.tools.make_pdf", [("title", None), ("paras", None), ("docx_path", None),
                                              ("cols", None), ("rows", None), ("table", None)]),
    "media_image": ("gama_core.media.media_image", [("prompt", NODEF)]),
    "_af_ruff": ("gama_core.tools.af_ruff", []),
    "_agent_first": ("gama_core.agent.agent_first", []),
    "_artifacts_for": ("gama_core.runtime.artifacts_for", [("sid", NODEF)]),
    "_bind_host": ("gama_core.runtime.bind_host", []),
    "_brain_url": ("gama_core.memory.brain_url", []),
    "_chat_budget_left": ("gama_core.llm.chat_budget_left", [("t0", NODEF), ("cap_s", NODEF)]),
    "_claude_limit_hit": ("gama_core.validation.claude_limit_hit", [("text", NODEF)]),
    "_clear_gw_cache": ("gama_core.runtime.clear_gw_cache", []),
    "_conv_mem_tokens": ("gama_core.memory.conv_mem_tokens", [("text", NODEF)]),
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

def _fake_mod(monkeypatch, name, **attrs):
    m = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(m, k, v)
    monkeypatch.setitem(sys.modules, name, m)
    return m


def test_recipe_run(monkeypatch):
    f = _core("_recipe_run")
    _fake_mod(monkeypatch, "gama_recipes", tool_recipe=lambda a: {"ok": True, "a": a})
    assert f(_H(), {"x": 1}) == {"ok": True, "a": {"x": 1}}
    assert f(_H(), None) == {"ok": True, "a": {}}
    def _raise_long(a):
        raise RuntimeError("x" * 500)
    _fake_mod(monkeypatch, "gama_recipes", tool_recipe=_raise_long)
    r = f(_H(), {})
    assert r["ok"] is False and r["err"].startswith("recipe_run: ")
    assert len(r["err"]) == len("recipe_run: ") + 200


def test_region_str():
    f = _core("_region_str")
    assert f(_H(), (1, 2, 3, 4)) == " 1 2 3 4"
    assert f(_H(), [1.9, 2, 3, 4]) == " 1 2 3 4"
    assert f(_H(), None) == ""
    assert f(_H(), (1, 2, 3)) == ""
    assert f(_H(), ("a", 2, 3, 4)) == ""
    assert f(_H(), 5) == ""


def test_require_sandbox_enabled():
    f = _core("_require_sandbox_enabled")
    for v in ("1", "true", " ON ", "Yes"):
        assert f(_H(os=_H(environ={"GAMA_REQUIRE_SANDBOX": v}))) is True
    for v in ("", "0", "no", "off"):
        assert f(_H(os=_H(environ={"GAMA_REQUIRE_SANDBOX": v}))) is False
    assert f(_H(os=_H(environ={}))) is False
    assert f(_H(os=_H(environ=None))) is False  # swallowed
    with pytest.raises(AttributeError):
        f(_H())


def test_review_diff(monkeypatch):
    f = _core("_review_diff")
    calls = []
    _fake_mod(monkeypatch, "gama_coding", review_diff=lambda r, b: calls.append((r, b)) or {"ok": True})
    assert f(_H(), {"repo": "/r", "base": "main"}) == {"ok": True}
    assert f(_H(), None) == {"ok": True}
    assert calls == [("/r", "main"), ("", "HEAD~1")]
    _fake_mod(monkeypatch, "gama_coding", review_diff=_boom)
    assert f(_H(), {}) == {"ok": False, "err": "review_diff: boom"}


def test_review_is_code_path(tmp_path):
    f = _core("_review_is_code_path")
    h = _H(_REVIEW_CODE_EXT=(".py", ".js"), os=os)
    assert f(h, str(tmp_path)) is True
    assert f(h, "a/B.PY") is True
    assert f(h, "x.js") is True
    assert f(h, "x.txt") is False
    assert f(h, "") is False
    assert f(_H(_REVIEW_CODE_EXT=(".py",), os=_H(path=_H(isdir=_boom))), "a.py") is False
    with pytest.raises(AttributeError):
        f(_H(os=os), "a")
    with pytest.raises(AttributeError):
        f(_H(_REVIEW_CODE_EXT=()), "a")


def test_rg2_mode():
    f = _core("_rg2_mode")

    def g(v):
        return f(_H(os=_H(environ={"GAMA_REVIEW_PIPELINE": v} if v is not None else {})))

    assert g(None) == "warn"
    assert g("") == "warn"
    assert g("garbage") == "warn"
    for v in ("0", "false", "No", "OFF", "none", " disabled "):
        assert g(v) == "off"
    for v in ("enforce", "STRICT", "block", "1", "true", "on", "yes"):
        assert g(v) == "enforce"
    with pytest.raises(AttributeError):
        f(_H())


def test_sc_candidate():
    f = _core("_sc_candidate")
    cand, logs = {}, []
    h = _H(_SC_CANDIDATES=cand, _SC_LOCK=threading.Lock(), log=logs.append)
    f(h, "a", "hello")
    f(h, "a", None)
    f(h, "b", "x" * 500)
    assert cand == {"a": 2, "b": 1}
    assert logs[0] == "STRUCTURED_SHORTCIRCUIT_V1 candidate=a text=hello"
    assert logs[1].endswith("text=")
    assert len(logs[2]) == len("STRUCTURED_SHORTCIRCUIT_V1 candidate=b text=") + 120
    f(_H(_SC_CANDIDATES=cand, _SC_LOCK=object(), log=logs.append), "a", "t")  # swallowed
    assert cand["a"] == 2
    with pytest.raises(AttributeError):
        f(_H(), "a", "t")


def test_sess_owner_ok():
    f = _core("_sess_owner_ok")
    owners = {"s1": {"h": "HASH"}, "s2": {"h": ""}, "s3": "notdict"}

    def mk(th):
        return _H(SESS_OWNERS=owners, SESS_OWNERS_LOCK=threading.Lock(),
                  _hmac_eq=lambda a, b: a == b, _sid_owner_hash=lambda t, s: th)

    assert f(mk("HASH"), "s1", "tok") is True
    assert f(mk("OTHER"), "s1", "tok") is False
    assert f(mk(""), "s1", "tok") is False
    assert f(mk("HASH"), "s2", "tok") is None
    assert f(mk("HASH"), "s3", "tok") is None
    assert f(mk("HASH"), "unknown", "tok") is None
    with pytest.raises(AttributeError):
        f(_H(), "s1", "t")


def test_sister_kind():
    f = _core("_sister_kind")
    h = _H(_SISTER_KIND_RE=[("one", re.compile("aaa")), ("two", re.compile("b+"))])
    assert f(h, "xx aaa bb") == "one"
    assert f(h, "bbb") == "two"
    assert f(h, "zzz") == ""
    assert f(h, None) == ""
    with pytest.raises(AttributeError):
        f(_H(), "x")


def test_slash_model_set():
    f = _core("_slash_model_set")
    d = {}
    h = _H(_SLASH_MODELS=d, _SLASH_MODELS_LOCK=threading.Lock())
    f(h, "s", "m1")
    assert d == {"s": "m1"}
    f(h, None, 5)
    assert d == {"s": "m1", "": "5"}
    f(h, "s", "")
    assert d == {"": "5"}
    f(h, "absent", None)
    assert d == {"": "5"}
    with pytest.raises(AttributeError):
        f(_H(), "s", "m")


def test_sql_intent():
    f = _core("_sql_intent")
    h = _H(_re=re)
    for t in ("run SQL now", "SELECT 1", "daj upit", "baza podataka", "appdb2", "query it"):
        assert f(h, t) is True, t
    for t in ("hello world", "", None, "selection", "mysqlx"):
        assert f(h, t) is False, t
    with pytest.raises(AttributeError):
        f(_H(), "sql")


def test_stable_sys_code():
    f = _core("_stable_sys_code")
    h = _H(_SYS_VOLATILE_RE=re.compile(r"sid=\S+"))
    assert f(h, "a sid=123 b") == "a  b"
    assert f(h, "sid=1") == "sid=1"  # stripped-empty falls back to original
    assert f(h, None) == ""
    assert f(h, "plain") == "plain"
    assert f(_H(_SYS_VOLATILE_RE=None), "zz") == "zz"  # exception -> original
    with pytest.raises(AttributeError):
        f(_H(), "x")


def test_stop_file_legacy():
    f = _core("_stop_file_legacy")
    h = _H(WORKDIR="/w", _re=re, os=os, _stop_file=lambda sid: "/w/stop_NEW.txt")
    assert f(h) is None
    assert f(h, "") is None
    assert f(h, "a b/c") == "/w/stop_a_b_c.txt"
    assert f(h, "x" * 200) == "/w/stop_%s.txt" % ("x" * 80)
    h2 = _H(WORKDIR="/w", _re=re, os=os, _stop_file=lambda sid: "/w/stop_abc.txt")
    assert f(h2, "abc") is None  # same as current -> None
    with pytest.raises(AttributeError):  # attrs read eagerly, even when sid is falsy
        f(_H())


def test_subagent_spend_snapshot():
    f = _core("_subagent_spend_snapshot")
    src = {"prompt_tokens": 200, "completion_tokens": 50, "cache_hit_tokens": 50}
    h = _H(_SUBAGENT_SPEND=src, _SUBAGENT_SPEND_LOCK=threading.Lock())
    r = f(h)
    assert r["tokens"] == 250 and r["cache_hit_rate"] == 0.25
    assert "tokens" not in src  # copy
    assert f(_H(_SUBAGENT_SPEND={}, _SUBAGENT_SPEND_LOCK=threading.Lock())) == {"tokens": 0, "cache_hit_rate": 0.0}
    r = f(_H(_SUBAGENT_SPEND={"prompt_tokens": 3, "cache_hit_tokens": 1}, _SUBAGENT_SPEND_LOCK=threading.Lock()))
    assert r["cache_hit_rate"] == 0.3333
    with pytest.raises(AttributeError):
        f(_H())


def test_tool_mode_norm():
    f = _core("_tool_mode_norm")
    h = _H(_TOOL_MODE_ALIASES={"short": "lean", "computer_use": "cua", "": "auto"},
           _TOOL_MODE_PUBLIC={"lean": 1, "code": 1}, _TOOL_MODE_HIDDEN={"cua": 1})
    assert f(h, " Short ") == "lean"
    assert f(h, "computer-use") == "cua"
    assert f(h, "computer use") == "cua"
    assert f(h, None) == "auto"
    assert f(h, "code") == "code"
    assert f(h, "cua") == "cua"
    assert f(h, "nonsense") == ""
    with pytest.raises(AttributeError):
        f(_H(), "x")


def test_update_sha256_file(tmp_path):
    f = _core("_update_sha256_file")
    p = tmp_path / "f.bin"
    data = os.urandom(300 * 1024 + 7)
    p.write_bytes(data)
    assert f(_H(), str(p)) == hashlib.sha256(data).hexdigest()
    p.write_bytes(b"")
    assert f(_H(), str(p)) == hashlib.sha256(b"").hexdigest()
    with pytest.raises(FileNotFoundError):
        f(_H(), str(tmp_path / "missing"))


def test_update_version_tuple():
    f = _core("_update_version_tuple")
    h = _H(_re=re)
    assert f(h, "v1.2.3") == (1, 2, 3)
    assert f(h, "V10.0.5.7.9") == (10, 0, 5, 7)
    assert f(h, "1.2") == (1, 2)
    assert f(h, "abc") == (0,)
    assert f(h, None) == (0,)
    assert f(h, "") == (0,)
    assert f(_H(_re=None), "1.2") == (0,)
    with pytest.raises(AttributeError):
        f(_H(), "1")


def test_free_api_list():
    f = _core("free_api_list")
    cat = {"a": ("x", 1), "b": ("x", 2), "c": ("y", 3)}
    h = _H(_free_api=lambda: _H(CATALOG=cat))
    assert f(h) == {"ok": True, "ukupno": 3, "po_kategoriji": {"x": 2, "y": 1}}
    assert f(h, "x") == {"ok": True, "kategorija": "x", "api": ["a", "b"]}
    assert f(h, "zz") == {"ok": True, "kategorija": "zz", "api": []}
    assert f(_H(_free_api=lambda: None)) == {"ok": False, "err": "gama_free_api nedostupan"}
    with pytest.raises(AttributeError):
        f(_H())


def test_make_doc(monkeypatch):
    f = _core("make_doc")
    got = {}

    def md(kind, title, paras, cols, rows, spec, table, **kw):
        got.update(args=(kind, title, paras, cols, rows, spec, table), kw=kw)
        kw["on_docx"]("sid1", "/p.docx")
        return "RES"

    _fake_mod(monkeypatch, "gama_tools")
    _fake_mod(monkeypatch, "gama_tools.doc", make_doc=md)
    store = {}
    h = _H(WORKDIR="/wd", _LAST_DOCX_SID=store, _cur_sid_now=lambda: "S", _u8_deep=lambda x: x,
           time=_H(time=lambda: 5.0))
    assert f(h) == "RES"
    assert got["args"] == ("docx", None, None, None, None, None, None)
    assert got["kw"]["workdir"] == "/wd" and got["kw"]["cur_sid"] is h._cur_sid_now
    assert store == {"sid1": (5.0, "/p.docx")}
    f(h, "xlsx", "T", ["p"], ["c"], [[1]], {"s": 1}, {"t": 1})
    assert got["args"] == ("xlsx", "T", ["p"], ["c"], [[1]], {"s": 1}, {"t": 1})
    with pytest.raises(AttributeError):
        f(_H())


def test_make_pdf(monkeypatch):
    f = _core("make_pdf")
    got = {}

    def mp(title, paras, docx_path, cols, rows, table, **kw):
        got.update(args=(title, paras, docx_path, cols, rows, table), kw=kw)
        kw["set_last_file"]("/out.pdf")
        got["last"] = kw["get_last_docx"]()
        return "PDF"

    _fake_mod(monkeypatch, "gama_tools")
    _fake_mod(monkeypatch, "gama_tools.doc", make_pdf=mp)
    last_file = [None]
    h = _H(WORKDIR="/wd", _LAST_DOCX_SID={"S": "d.docx"}, _LAST_FILE=last_file,
           _cur_sid_now=lambda: "S", _fs_ok=lambda p: True, requests="REQ")
    assert f(h) == "PDF"
    assert got["args"] == (None,) * 6
    assert got["kw"]["requests"] == "REQ" and got["kw"]["workdir"] == "/wd"
    assert last_file[0] == "/out.pdf" and got["last"] == "d.docx"
    f(h, "T", ["p"], "x.docx", ["c"], [[1]], {"t": 1})
    assert got["args"] == ("T", ["p"], "x.docx", ["c"], [[1]], {"t": 1})
    with pytest.raises(AttributeError):
        f(_H(WORKDIR="/"))


def test_media_image():
    f = _core("media_image")
    log = []

    def mk(multi, post):
        return _H(_cur_multi=lambda: multi,
                  _local_img=lambda p: log.append(("local", p)) or "LOCAL",
                  _media_post=lambda *a: log.append(("post", a)) or post)

    assert f(mk(True, {"ok": True}), "p") == "LOCAL"
    assert log == [("local", "p")]
    log.clear()
    assert f(mk(False, {"ok": True, "u": 1}), 5) == {"ok": True, "u": 1}
    assert log == [("post", ("/textimg", {"text": "5"}, "png"))]
    assert f(mk(False, {"ok": False}), "p") == "LOCAL"
    assert f(mk(False, None), "p") == "LOCAL"
    assert f(mk(False, "str"), "p") == "LOCAL"
    with pytest.raises(AttributeError):
        f(_H(), "p")


def test_af_ruff(monkeypatch):
    f = _core("_af_ruff")
    import shutil
    monkeypatch.setattr(shutil, "which", lambda n: "/which/ruff")
    assert f(_H(os=_H(path=_H(exists=lambda p: False)))) == "/which/ruff"
    assert f(_H(os=_H(path=_H(exists=lambda p: p == "workspace/.local/bin/ruff")))) == "workspace/.local/bin/ruff"
    assert f(_H(os=_H(path=_H(exists=lambda p: True)))) == "/usr/local/bin/ruff"
    monkeypatch.setattr(shutil, "which", lambda n: None)
    assert f(_H(os=_H(path=_H(exists=lambda p: False)))) is None
    with pytest.raises(AttributeError):
        f(_H())


def test_agent_first():
    f = _core("_agent_first")

    def g(env):
        return f(_H(os=_H(environ=env)))

    assert g({}) is True
    for v in ("1", "TRUE", " on ", "yes"):
        assert g({"GAMA_AGENT_FIRST": v}) is True
    for v in ("0", "", "off", "no"):
        assert g({"GAMA_AGENT_FIRST": v}) is False
    assert g(None) is True  # exception -> True
    with pytest.raises(AttributeError):
        f(_H())


def test_artifacts_for():
    f = _core("_artifacts_for")
    store = {"s": ["a", "b"]}
    h = _H(_SESS_ARTIFACTS=store, _SESS_ARTIFACTS_LOCK=threading.Lock())
    r = f(h, "s")
    assert r == ["a", "b"] and r is not store["s"]
    assert f(h, "none") == []
    assert f(h, None) == []
    assert f(_H(_SESS_ARTIFACTS=store, _SESS_ARTIFACTS_LOCK=object()), "s") == []
    with pytest.raises(AttributeError):
        f(_H(), "s")


def test_bind_host():
    f = _core("_bind_host")

    def g(env):
        return f(_H(os=_H(environ=env)))

    assert g({}) == "127.0.0.1"
    assert g({"GAMA_HOST": " 0.0.0.0 "}) == "0.0.0.0"
    assert g({"HARNESS_HOST": "h"}) == "h"
    assert g({"GAMA_HOST": "a", "HARNESS_HOST": "b"}) == "a"
    assert g({"GAMA_HOST": "  "}) == "127.0.0.1"
    with pytest.raises(AttributeError):
        f(_H())


def test_brain_url():
    f = _core("_brain_url")

    def g(env):
        return f(_H(os=_H(environ=env)))

    assert g({}) == "http://127.0.0.1:8065"
    assert g({"GAMA_BRAIN_URL": "http://x:1/"}) == "http://x:1"
    assert g({"GAMA_BRAIN_URL": ""}) == "http://127.0.0.1:8065"
    assert g(None) == "http://127.0.0.1:8065"
    with pytest.raises(AttributeError):
        f(_H())


def test_chat_budget_left():
    f = _core("_chat_budget_left")
    h = _H(time=_H(time=lambda: 100.0))
    assert f(h, 90, 30) == 20.0
    assert f(h, 100, 0) == 0.0
    assert f(h, 0, 50) == -50.0  # overrun is negative
    assert f(h, "90", "30") == 20.0
    assert f(h, None, 30) == 0.0
    assert f(h, 0, "x") == 0.0
    with pytest.raises(AttributeError):
        f(_H(), 0, 1)


def test_claude_limit_hit():
    f = _core("_claude_limit_hit")
    h = _H(_CLAUDE_LIMIT_RE=re.compile(r"session limit", re.I))
    assert f(h, "You hit the Session Limit") is True
    assert f(h, "fine") is False
    assert f(h, None) is False
    assert f(_H(_CLAUDE_LIMIT_RE=None), "x") is False
    with pytest.raises(AttributeError):
        f(_H(), "x")


def test_claude_limit_hit_real_regex():
    m = re.search(r"^_CLAUDE_LIMIT_RE = _re\.compile\(\n(.*?_re\.I)\)", HARNESS_SRC, re.S | re.M)
    assert m
    rx = eval("_re.compile(" + m.group(1) + ")", {"_re": re})
    f = _core("_claude_limit_hit")
    h = _H(_CLAUDE_LIMIT_RE=rx)
    assert f(h, "Claude usage limit reached") is True
    assert f(h, "Your credit balance is too low") is True
    assert f(h, "normal answer") is False


def test_clear_gw_cache():
    f = _core("_clear_gw_cache")
    n = []
    f(_H(_mcp_bridge=_H(cache_clear=lambda: n.append(1))))
    assert n == [1]
    f(_H(_mcp_bridge=None))
    f(_H(_mcp_bridge=_H(cache_clear=_boom)))  # swallowed
    f(_H(_mcp_bridge=object()))  # swallowed
    with pytest.raises(AttributeError):
        f(_H())


def test_conv_mem_tokens():
    f = _core("_conv_mem_tokens")
    h = _H(_CONV_MEM_STOP=frozenset(("the", "and")), _re=re)
    assert f(h, "The cat AND dog, ok!") == ["cat", "dog"]
    assert f(h, "Čačak šuma") == ["čačak", "šuma"]
    assert f(h, "ab a") == []
    assert f(h, "") == []
    assert f(h, None) == []
    assert f(_H(_CONV_MEM_STOP=None, _re=re), "abc") == []  # swallowed
    with pytest.raises(AttributeError):
        f(_H(), "x")
