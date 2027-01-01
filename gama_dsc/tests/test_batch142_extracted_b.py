"""Batch 142 group B: extracted functions -> gama_core packages (fake harness, no network/DB/mail)."""
import ast
import hashlib
import importlib
import inspect
import json as _json
import os
import re
import sys
import threading
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = ROOT / "gama_harness.py"

SPECS = [
    ("_exec_ro_one", "gama_core.tools.exec_ro_one"),
    ("_fh", "gama_core.tools.fh"),
    ("_fmtnum", "gama_core.text.fmtnum"),
    ("_fsundo_paths", "gama_core.storage.fsundo_paths"),
    ("_gamacode_web_url", "gama_core.integrations.gamacode_web_url"),
    ("_gate_fail", "gama_core.validation.gate_fail"),
    ("_glossary_for", "gama_core.business.glossary_for"),
    ("_hc_drop", "gama_core.integrations.hc_drop"),
    ("_hk_args_blob", "gama_core.hooks.hk_args_blob"),
    ("_idem_path", "gama_core.storage.idem_path"),
    ("_last_cust_set", "gama_core.business.last_cust_set"),
    ("_line_scope", "gama_core.validation.line_scope"),
    ("_lsp_outside", "gama_core.tools.lsp_outside"),
    ("_mach_in", "gama_core.integrations.mach_in"),
    ("_mcp_remove", "gama_core.mcp.mcp_remove"),
    ("_mcp_unknown", "gama_core.mcp.mcp_unknown"),
    ("_mm_vision_ok", "gama_core.llm.mm_vision_ok"),
    ("_model_denied", "gama_core.llm.model_denied"),
    ("_model_fallback_target", "gama_core.llm.model_fallback_target"),
    ("_model_health_state", "gama_core.llm.model_health_state"),
    ("_native_first", "gama_core.tools.native_first"),
    ("_no_progress_hash", "gama_core.validation.no_progress_hash"),
    ("_nt3_code_preexec", "gama_core.tools.nt3_code_preexec"),
    ("_nt3_sched_loop", "gama_core.runtime.nt3_sched_loop"),
    ("_nt6_read_json", "gama_core.tools.nt6_read_json"),
    ("_nt_out_dir", "gama_core.runtime.nt_out_dir"),
    ("_pilot_delegate", "gama_core.agent.pilot_delegate"),
    ("_prov_dk", "gama_core.llm.prov_dk"),
    ("_prov_key_hash", "gama_core.llm.prov_key_hash"),
    ("_recall_tokens", "gama_core.memory.recall_tokens"),
]

# expected package-function params after `harness` (name -> [(param, default or NODEF)])
NODEF = object()
PARAMS = {
    "_exec_ro_one": [("name", NODEF), ("args", NODEF)],
    "_fh": [("path", NODEF)],
    "_fmtnum": [("v", NODEF)],
    "_fsundo_paths": [("args", NODEF)],
    "_gamacode_web_url": [],
    "_gate_fail": [("o", NODEF), ("name", NODEF), ("rank", None), ("detail", "")],
    "_glossary_for": [("text", NODEF)],
    "_hc_drop": [("host", NODEF), ("port", NODEF)],
    "_hk_args_blob": [("args", NODEF), ("limit", 2000)],
    "_idem_path": [("sid", NODEF)],
    "_last_cust_set": [("sid", NODEF), ("cust", NODEF)],
    "_line_scope": [("line", NODEF)],
    "_lsp_outside": [("a", NODEF)],
    "_mach_in": [("txt", NODEF)],
    "_mcp_remove": [("args", NODEF)],
    "_mcp_unknown": [("res", NODEF)],
    "_mm_vision_ok": [("model", NODEF)],
    "_model_denied": [("m", NODEF)],
    "_model_fallback_target": [],
    "_model_health_state": [("mid", NODEF)],
    "_native_first": [("name", NODEF), ("args", NODEF)],
    "_no_progress_hash": [("name", NODEF), ("args", NODEF), ("result", NODEF)],
    "_nt3_code_preexec": [("cpu_s", NODEF)],
    "_nt3_sched_loop": [],
    "_nt6_read_json": [("path", NODEF), ("default", NODEF)],
    "_nt_out_dir": [],
    "_pilot_delegate": [("name", NODEF), ("args", NODEF)],
    "_prov_dk": [("p", NODEF), ("model", None)],
    "_prov_key_hash": [("p", NODEF)],
    "_recall_tokens": [("text", NODEF)],
}

_TREE = ast.parse(HARNESS_SRC.read_text(encoding="utf-8"))
_TOP_DEFS = {n.name: n for n in _TREE.body if isinstance(n, ast.FunctionDef)}


def _core(name):
    mod = dict(SPECS)[name]
    return getattr(importlib.import_module(mod), name)


def H(**kw):
    """Fake harness namespace."""
    return types.SimpleNamespace(**kw)


# ---------------------------------------------------------------- wrappers / signature

@pytest.mark.parametrize("name,mod", SPECS)
def test_package_function_exists_and_signature(name, mod):
    m = importlib.import_module(mod)
    fn = getattr(m, name)
    assert callable(fn)
    sig = list(inspect.signature(fn).parameters.values())
    assert sig[0].name == "harness"
    rest = sig[1:]
    exp = PARAMS[name]
    assert [p.name for p in rest] == [e[0] for e in exp]
    for p, (_, d) in zip(rest, exp):
        if d is NODEF:
            assert p.default is inspect.Parameter.empty
        else:
            assert p.default == d


@pytest.mark.parametrize("name,mod", SPECS)
def test_harness_wrapper_forwards_module(name, mod):
    """Wrapper in gama_harness.py passes sys.modules[__name__] and preserves defaults (AST check)."""
    fdef = _TOP_DEFS.get(name)
    assert fdef is not None, "wrapper %s missing in harness" % name
    # import alias present
    imports = [n for n in _TREE.body if isinstance(n, ast.ImportFrom) and n.module == mod]
    assert any(a.name == name and a.asname == name + "_core" for n in imports for a in n.names)
    body = [s for s in fdef.body if not (isinstance(s, ast.Expr) and isinstance(getattr(s, "value", None), ast.Constant))]
    assert len(body) == 1 and isinstance(body[0], ast.Return)
    call = body[0].value
    assert isinstance(call, ast.Call) and call.func.id == name + "_core"
    assert ast.unparse(call.args[0]) == "sys.modules[__name__]"
    # wrapper defaults match package defaults
    wdefs = {a.arg: ast.literal_eval(d) for a, d in zip(fdef.args.args[len(fdef.args.args) - len(fdef.args.defaults):], fdef.args.defaults)}
    exp = {k: d for k, d in PARAMS[name] if d is not NODEF}
    assert wdefs == exp
    assert [a.arg for a in fdef.args.args] == [k for k, _ in PARAMS[name]]


# ---------------------------------------------------------------- _exec_ro_one

def _ro_h(selfheal, mutating=()):
    calls = []

    def timed(n, a, t):
        calls.append(("timed", n, a, t))
        return {"ok": True, "n": n}

    return H(_MUTATING=set(mutating), _SELFHEAL=selfheal, _exec_tool_timed=timed,
             _ro_canon=lambda n: str(n).lower(), _tool_tmo=lambda n, a: 7), calls


def test_exec_ro_one_no_selfheal():
    h, calls = _ro_h(None)
    assert _core("_exec_ro_one")(h, "read", {"a": 1}) == {"ok": True, "n": "read"}
    assert calls == [("timed", "read", {"a": 1}, 7)]


def test_exec_ro_one_selfheal_used_with_exec_fn():
    class SH:
        def run_tool(self, n, a, exec_fn):
            return {"healed": exec_fn(n, a)}

    h, calls = _ro_h(SH())
    assert _core("_exec_ro_one")(h, "read", {}) == {"healed": {"ok": True, "n": "read"}}
    assert calls[0][3] == 7


def test_exec_ro_one_selfheal_exception_falls_back():
    class SH:
        def run_tool(self, n, a, exec_fn):
            raise RuntimeError("x")

    h, calls = _ro_h(SH())
    assert _core("_exec_ro_one")(h, "read", {})["ok"] is True
    assert len(calls) == 1


def test_exec_ro_one_mutating_skips_selfheal():
    class SH:
        def run_tool(self, *a, **k):
            raise AssertionError("should not be called")

    h, calls = _ro_h(SH(), mutating=("write",))
    assert _core("_exec_ro_one")(h, "write", {})["ok"] is True
    h2, _ = _ro_h(SH(), mutating=("write",))
    assert _core("_exec_ro_one")(h2, "WRITE", {})["ok"] is True  # canon lowercases


def test_exec_ro_one_bad_harness():
    with pytest.raises(AttributeError):
        _core("_exec_ro_one")(H(), "x", {})


# ---------------------------------------------------------------- _fh

def test_fh(tmp_path):
    p = tmp_path / "f.bin"
    p.write_bytes(b"hello")
    assert _core("_fh")(H(), str(p)) == hashlib.sha256(b"hello").hexdigest()
    p.write_bytes(b"")
    assert _core("_fh")(None, str(p)) == hashlib.sha256(b"").hexdigest()
    assert _core("_fh")(H(), str(tmp_path / "nope")) == ""
    assert _core("_fh")(H(), str(tmp_path)) == ""
    assert _core("_fh")(H(), None) == ""


# ---------------------------------------------------------------- _fmtnum

@pytest.mark.parametrize("v,exp", [
    (3.0, "3"), (-2.0, "-2"), (0.5, "0.5"), (1.2345678, "1.234568"), (10, "10"),
    ("2.50", "2.5"), (0.0000001, "0"), (1e20, "100000000000000000000"),
    (float("inf"), "inf"), ("abc", "abc"), (None, "None"), (0, "0"),
])
def test_fmtnum(v, exp):
    assert _core("_fmtnum")(H(), v) == exp


# ---------------------------------------------------------------- _fsundo_paths

def test_fsundo_paths():
    f = _core("_fsundo_paths")
    assert f(H(), {"path": "/a", "file": "/b", "repo": "/c", "cwd": "/d", "target": "/e"}) == ["/a", "/b", "/c", "/d", "/e"]
    assert f(H(), {"path": "", "file": 5, "other": "/x", "cwd": "/d"}) == ["/d"]
    assert f(H(), None) == []
    assert f(H(), "path") == []
    assert f(H(), {}) == []


# ---------------------------------------------------------------- _gamacode_web_url

def test_gamacode_web_url(monkeypatch):
    f = _core("_gamacode_web_url")
    monkeypatch.delenv("GAMACODE_WEB_URL", raising=False)
    assert f(H(os=os)) == "http://127.0.0.1:7125/ui"
    monkeypatch.setenv("GAMACODE_WEB_URL", "  http://x/y  ")
    assert f(H(os=os)) == "http://x/y"
    monkeypatch.setenv("GAMACODE_WEB_URL", "   ")
    assert f(H(os=os)) == "http://127.0.0.1:7125/ui"
    assert "8443" not in f(H(os=os))
    with pytest.raises(AttributeError):
        f(H())


def test_gamacode_web_url_env_error():
    class BadOs:
        class environ:
            @staticmethod
            def get(k):
                raise RuntimeError

    assert _core("_gamacode_web_url")(H(os=BadOs)) == "http://127.0.0.1:7125/ui"


# ---------------------------------------------------------------- _gate_fail

def test_gate_fail_delegates_or_returns_o(monkeypatch):
    f = _core("_gate_fail")
    fake = types.ModuleType("gama_truth")
    seen = {}

    def gf(o, name, rank=None, detail=""):
        seen.update(o=o, name=name, rank=rank, detail=detail)
        return {"wrapped": o}

    fake.gate_fail = gf
    monkeypatch.setitem(sys.modules, "gama_truth", fake)
    assert f(H(), "o", "g", rank=3, detail="d") == {"wrapped": "o"}
    assert seen == {"o": "o", "name": "g", "rank": 3, "detail": "d"}
    f(H(), "o", "g")
    assert seen["rank"] is None and seen["detail"] == ""
    # raising module -> returns o unchanged
    fake.gate_fail = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x"))
    assert f(H(), "keep", "g") == "keep"
    # import failure -> o
    monkeypatch.setitem(sys.modules, "gama_truth", None)
    assert f(H(), "keep2", "g") == "keep2"


# ---------------------------------------------------------------- _glossary_for

def test_glossary_for():
    f = _core("_glossary_for")
    h = H(_TERM_GLOSSARY={"pdv": "PDV=porez", "konto": "KONTO=acct"})
    assert f(h, "Koliki je PDV?") == "\nKONTEKST POJMOVA:\nPDV=porez"
    out = f(h, "pdv i konto")
    assert out == "\nKONTEKST POJMOVA:\nPDV=porez\nKONTO=acct"
    assert f(h, "nista") == ""
    assert f(h, None) == ""
    assert f(H(_TERM_GLOSSARY=None), "pdv") == ""  # exception swallowed
    with pytest.raises(AttributeError):
        f(H(), "x")


# ---------------------------------------------------------------- _hc_drop

def test_hc_drop():
    f = _core("_hc_drop")

    class S:
        closed = False

        def close(self):
            self.closed = True

    s = S()
    pool = {("h", 1): s, ("h", 2): S()}
    f(H(_HC_POOL=pool), "h", 1)
    assert s.closed and ("h", 1) not in pool and ("h", 2) in pool
    f(H(_HC_POOL=pool), "missing", 9)  # no error

    class Bad:
        def close(self):
            raise OSError

    f(H(_HC_POOL={("a", 1): Bad()}), "a", 1)  # swallowed
    with pytest.raises(AttributeError):
        f(H(), "h", 1)


# ---------------------------------------------------------------- _hk_args_blob

def test_hk_args_blob():
    f = _core("_hk_args_blob")
    h = H(_redact_secrets=lambda s: s.replace("SECRET", "***"), json=_json)
    assert f(h, {"k": "SECRET"}) == '{"k": "***"}'
    assert f(h, [1, 2]) == "[1, 2]"
    assert f(h, "string") == "{}"
    assert f(h, None) == "{}"
    assert f(h, {"k": "č"}) == '{"k": "č"}'
    assert len(f(h, {"k": "x" * 5000})) == 2000
    r = f(h, {"k": "x" * 50}, limit=10)
    assert len(r) == 10 and r == '{"k": "xxx'
    assert f(h, {"k": object()}).startswith('{"k": "<object')
    h2 = H(_redact_secrets=lambda s: 1 / 0, json=_json)
    assert f(h2, {}) == ""
    with pytest.raises(AttributeError):
        f(H(json=_json), {})


# ---------------------------------------------------------------- _idem_path

def test_idem_path(tmp_path):
    f = _core("_idem_path")
    d = tmp_path / "idem"
    h = H(_IDEM_DIR=str(d), os=os)
    p = f(h, "sid1")
    exp = hashlib.sha256(b"idem|sid1").hexdigest()[:24]
    assert p == os.path.join(str(d), exp + ".json")
    assert d.is_dir()
    assert f(h, None) == os.path.join(str(d), hashlib.sha256(b"idem|").hexdigest()[:24] + ".json")
    assert f(h, "sid1") == p
    assert f(h, "sid2") != p
    # unwritable dir -> ""
    blocker = tmp_path / "file"
    blocker.write_text("x")
    assert f(H(_IDEM_DIR=str(blocker / "sub"), os=os), "s") == ""
    with pytest.raises(AttributeError):
        f(H(os=os), "s")


# ---------------------------------------------------------------- _last_cust_set

def test_last_cust_set():
    f = _core("_last_cust_set")
    d = {}
    h = H(_LAST_CUST=d)
    c = {"konto": "123", "name": "A"}
    f(h, "s1", c)
    assert d == {"s1": c} and d["s1"] is not c
    f(h, "s2", {"name": "no konto"})
    f(h, "s3", {"konto": ""})
    f(h, "", c)
    f(h, None, c)
    f(h, "s4", "notdict")
    assert list(d) == ["s1"]
    f(h, 5, c)
    assert "5" in d
    with pytest.raises(AttributeError):
        f(H(), "s", c)


# ---------------------------------------------------------------- _line_scope

def test_line_scope():
    f = _core("_line_scope")
    h = H(_SCOPE_TAG_RE=re.compile(r"\[scope:([^\]]+)\]"), _re=re)
    assert f(h, "x [scope:sid:abc] y") == "sid:abc"
    assert f(h, "[harness]: Q: hello") == "sid:legacy"
    assert f(h, "12:00]: GAMA zapis: foo") == "sid:legacy"
    assert f(h, "random") == "global"
    assert f(h, None) == "global"
    assert f(h, "[scope:g] [harness]: Q:") == "g"
    with pytest.raises(AttributeError):
        f(H(_re=re), "x")


# ---------------------------------------------------------------- _lsp_outside

def test_lsp_outside(tmp_path):
    f = _core("_lsp_outside")
    proj = os.path.realpath(str(tmp_path))
    h = H(_LSP_PROJ=proj, os=os)
    assert f(h, proj) is False
    assert f(h, proj + "/a/b.py") is False
    assert f(h, proj + "x/a") is True
    assert f(h, "/etc/passwd") is True
    assert f(h, "") is True
    assert f(h, None) is True
    assert f(h, proj + "/../other") is True

    class BadOs:
        sep = "/"

        class path:
            @staticmethod
            def realpath(a):
                raise ValueError

    assert f(H(_LSP_PROJ=proj, os=BadOs), "x") is True
    with pytest.raises(AttributeError):
        f(H(os=os), "x")


# ---------------------------------------------------------------- _mach_in

def test_mach_in():
    f = _core("_mach_in")
    h = H(_HC_MACHINES=["kuća", "ured", "server"])
    assert f(h, "idi na ured") == "ured"
    assert f(h, "u kuća") == "kuca"
    assert f(h, "na serveru danas") == "server"
    assert f(h, "UREDa") == "ured"
    assert f(h, "nista") is None
    assert f(h, None) is None
    assert f(h, "predured") is None
    assert f(H(_HC_MACHINES=[]), "ured") is None
    with pytest.raises(AttributeError):
        f(H(), "x")


# ---------------------------------------------------------------- _mcp_remove

def test_mcp_remove(monkeypatch):
    f = _core("_mcp_remove")
    fake = types.ModuleType("gama_mcp_native")
    got = {}

    def rm(name, path=None):
        got.update(name=name, path=path)
        return {"ok": True}

    fake.remove = rm
    monkeypatch.setitem(sys.modules, "gama_mcp_native", fake)
    assert f(H(), {"name": "n", "path": "/p"}) == {"ok": True}
    assert got == {"name": "n", "path": "/p"}
    assert f(H(), None) == {"ok": True} and got == {"name": None, "path": None}

    def boom(name, path=None):
        raise RuntimeError("bad " + "x" * 500)

    fake.remove = boom
    r = f(H(), {"name": "n"})
    assert r["ok"] is False and r["err"].startswith("mcp_remove: bad")
    assert len(r["err"]) <= len("mcp_remove: ") + 200
    monkeypatch.setitem(sys.modules, "gama_mcp_native", None)
    r = f(H(), {})
    assert r["ok"] is False and "mcp_remove" in r["err"]


# ---------------------------------------------------------------- _mcp_unknown

def test_mcp_unknown():
    f = _core("_mcp_unknown")
    h = H(_re=re)
    assert f(h, {"err": "Nepoznat alat: x"}) is True
    assert f(h, {"text": "unknown tool foo"}) is True
    assert f(h, {"say": "Unknown  tool"}) is True
    assert f(h, {"message": "nepoznat tool"}) is True
    assert f(h, {"err": "timeout"}) is False
    assert f(h, {}) is False
    assert f(h, None) is False
    assert f(h, {"other": "unknown tool"}) is False
    assert f(h, {"err": "unknown " + "x" * 30 + " tool"}) is False
    with pytest.raises(AttributeError):
        f(H(), {})


# ---------------------------------------------------------------- _mm_vision_ok

def test_mm_vision_ok(monkeypatch):
    f = _core("_mm_vision_ok")
    fake = types.ModuleType("gama_multimodal")
    fake.model_supports_vision = lambda m: m == "vis"
    monkeypatch.setitem(sys.modules, "gama_multimodal", fake)
    assert f(H(), "vis") is True
    assert f(H(), "other") is False
    fake.model_supports_vision = lambda m: 1 / 0
    assert f(H(), "vis") is False
    monkeypatch.setitem(sys.modules, "gama_multimodal", None)
    assert f(H(), "vis") is False


# ---------------------------------------------------------------- _model_denied

def test_model_denied(monkeypatch):
    f = _core("_model_denied")
    h = H(_MODEL_DENY_DEFAULT="Bad/One, other ", os=os)
    monkeypatch.delenv("GAMA_MODEL_DENY", raising=False)
    assert f(h, "bad/one") is True
    assert f(h, " OTHER ") is True
    assert f(h, "good") is False
    assert f(h, "") is False
    assert f(h, None) is False
    monkeypatch.setenv("GAMA_MODEL_DENY", "x,, y")
    assert f(h, "x") is True and f(h, "y") is True and f(h, "bad/one") is False
    monkeypatch.setenv("GAMA_MODEL_DENY", "")
    assert f(h, "bad/one") is False
    with pytest.raises(AttributeError):
        f(H(os=os), "m")


# ---------------------------------------------------------------- _model_fallback_target

def test_model_fallback_target():
    f = _core("_model_fallback_target")
    h = H(MODEL_ALIASES={"flash": "deepseek/deepseek-flash"}, _model_fallback_default=lambda: "Flash")
    assert f(h) == "deepseek/deepseek-flash"
    h = H(MODEL_ALIASES={"Exact": "mapped"}, _model_fallback_default=lambda: "Exact")
    assert f(h) == "mapped"
    h = H(MODEL_ALIASES={}, _model_fallback_default=lambda: "plain/model")
    assert f(h) == "plain/model"
    h = H(MODEL_ALIASES={"a": ""}, _model_fallback_default=lambda: "a")
    assert f(h) == "a"
    with pytest.raises(AttributeError):
        f(H(MODEL_ALIASES={}))


# ---------------------------------------------------------------- _model_health_state

def test_model_health_state():
    f = _core("_model_health_state")
    cache = {"a": {"status": "ok"}, "b": {"status": "error"}, "c": {"status": "weird"}, "d": {}, "e": {}}
    h = H(_model_health_cache_get=lambda m: cache.get(m))
    assert f(h, "a") is True
    assert f(h, "b") is False
    assert f(h, "c") is None
    assert f(h, "d") is None
    assert f(h, "missing") is None
    with pytest.raises(AttributeError):
        f(H(), "a")


# ---------------------------------------------------------------- _native_first

def test_native_first():
    f = _core("_native_first")
    h = H(_NATIVE_FIRST={"read", "grep"})
    assert f(h, "read", {}) is True
    assert f(h, "read", None) is True
    assert f(h, "write", {}) is False
    assert f(h, "read", {"via": "mcp"}) is False
    assert f(h, "read", {"via": " MCP "}) is False
    assert f(h, "read", {"via": "native"}) is True
    assert f(h, "read", "notdict") is True  # exception in via check swallowed
    with pytest.raises(AttributeError):
        f(H(), "read", {})


# ---------------------------------------------------------------- _no_progress_hash

def test_no_progress_hash():
    f = _core("_no_progress_hash")
    h = H(hashlib=hashlib, json=_json)
    a = f(h, "t", {"x": 1, "y": 2}, {"r": 1})
    assert len(a) == 32 and re.fullmatch(r"[0-9a-f]{32}", a)
    assert a == f(h, "t", {"y": 2, "x": 1}, {"r": 1})  # sort_keys
    assert a != f(h, "t", {"x": 1, "y": 2}, {"r": 2})
    assert a != f(h, "u", {"x": 1, "y": 2}, {"r": 1})
    blob = _json.dumps({"tool": "t", "args": {"x": 1}, "result": "r"}, ensure_ascii=False, sort_keys=True)
    assert f(h, "t", {"x": 1}, "r") == hashlib.sha256(blob.encode()).hexdigest()[:32]
    # unserializable keys -> fallback string blob
    bad = {(1, 2): 1, "a": 2}
    fb = f(h, "t", bad, None)
    assert fb == hashlib.sha256(("%s|%s|%s" % ("t", bad, None)).encode()).hexdigest()[:32]
    with pytest.raises(AttributeError):
        f(H(json=_json), "t", {}, {})


# ---------------------------------------------------------------- _nt3_code_preexec

def test_nt3_code_preexec(monkeypatch):
    f = _core("_nt3_code_preexec")
    fake = types.ModuleType("gama_codeexec")
    fake.code_preexec = lambda c: ("pre", c)
    monkeypatch.setitem(sys.modules, "gama_codeexec", fake)
    assert f(H(), 5) == ("pre", 5)
    fake.code_preexec = lambda c: 1 / 0
    assert f(H(), 5) is None
    monkeypatch.setitem(sys.modules, "gama_codeexec", None)
    assert f(H(), 5) is None


# ---------------------------------------------------------------- _nt3_sched_loop

class _Stop(BaseException):
    pass


def test_nt3_sched_loop_logs_and_sleeps():
    f = _core("_nt3_sched_loop")
    logs, sleeps, ticks = [], [], []

    def tick():
        ticks.append(1)
        if len(ticks) == 1:
            raise RuntimeError("E" * 300)

    def sleep(s):
        sleeps.append(s)
        if len(sleeps) >= 2:
            raise _Stop()

    h = H(_nt3_sched_tick=tick, log=lambda m, lvl="info": logs.append((m, lvl)),
          time=types.SimpleNamespace(sleep=sleep))
    with pytest.raises(_Stop):
        f(h)
    assert sleeps == [20, 20] and len(ticks) == 2
    assert len(logs) == 1 and logs[0][1] == "warning" and logs[0][0].startswith("schedule tick: E")
    assert len(logs[0][0]) == len("schedule tick: ") + 160


def test_nt3_sched_loop_bad_harness():
    with pytest.raises(AttributeError):
        _core("_nt3_sched_loop")(H())


# ---------------------------------------------------------------- _nt6_read_json

def test_nt6_read_json(tmp_path):
    f = _core("_nt6_read_json")
    h = H(json=_json)
    p = tmp_path / "a.json"
    p.write_text('{"a": 1}', encoding="utf-8")
    assert f(h, str(p), {}) == {"a": 1}
    assert f(h, str(p), []) == []  # type mismatch -> default
    p.write_text("[1,2]", encoding="utf-8")
    assert f(h, str(p), []) == [1, 2]
    p.write_text("not json", encoding="utf-8")
    assert f(h, str(p), {"d": 1}) == {"d": 1}
    assert f(h, str(tmp_path / "none"), "dflt") == "dflt"
    p.write_text('"s"', encoding="utf-8")
    assert f(h, str(p), "") == "s"
    with pytest.raises(AttributeError):
        f(H(), str(p), {})


# ---------------------------------------------------------------- _nt_out_dir

def test_nt_out_dir():
    f = _core("_nt_out_dir")
    assert f(H(os=os)) == "/tmp"
    calls = []
    fake_os = types.SimpleNamespace(makedirs=lambda d, exist_ok=False: calls.append((d, exist_ok)))
    assert f(H(os=fake_os)) == "/tmp" and calls == [("/tmp", True)]

    def boom(*a, **k):
        raise OSError

    assert f(H(os=types.SimpleNamespace(makedirs=boom))) == "/tmp"
    with pytest.raises(AttributeError):
        f(H())


# ---------------------------------------------------------------- _pilot_delegate

def test_pilot_delegate_sets_and_restores_flag():
    f = _core("_pilot_delegate")
    tl = threading.local()
    seen = []

    def disp(n, a):
        seen.append(tl.on)
        return (n, a)

    h = H(_TOOL_REGISTRY_BYPASS=tl, _lg_dispatch=disp)
    assert f(h, "t", {"a": 1}) == ("t", {"a": 1})
    assert seen == [True] and tl.on is False
    tl.on = True
    f(h, "t", {})
    assert tl.on is True  # previous value restored


def test_pilot_delegate_restores_on_exception():
    f = _core("_pilot_delegate")
    tl = threading.local()

    def disp(n, a):
        raise ValueError("x")

    with pytest.raises(ValueError):
        f(H(_TOOL_REGISTRY_BYPASS=tl, _lg_dispatch=disp), "t", {})
    assert tl.on is False
    with pytest.raises(AttributeError):
        f(H(), "t", {})


# ---------------------------------------------------------------- _prov_key_hash / _prov_dk

def test_prov_key_hash():
    f = _core("_prov_key_hash")
    h = H(_resolve_provider_key=lambda k: "resolved-" + str(k))
    exp = hashlib.sha256(b"resolved-abc").hexdigest()[:8]
    assert f(h, {"key": "abc"}) == exp
    assert len(exp) == 8
    assert f(h, None) == hashlib.sha256(b"resolved-None").hexdigest()[:8]
    h2 = H(_resolve_provider_key=lambda k: None)
    assert f(h2, {"key": "x"}) == hashlib.sha256(b"").hexdigest()[:8]
    h3 = H(_resolve_provider_key=lambda k: 1 / 0)
    assert f(h3, {"key": "x"}) == ""
    with pytest.raises(AttributeError):
        f(H(), {})


def test_prov_dk_never_contains_raw_key():
    f = _core("_prov_dk")
    h = H(_prov_key_hash=lambda p: "HASH1234")
    p = {"name": "prov", "base": "b" * 100, "model": "m" * 100, "key": "RAWKEY"}
    r = f(h, p)
    parts = r.split("|")
    assert parts[0] == "prov" and parts[1] == "b" * 40 and parts[2] == "m" * 60 and parts[3] == "HASH1234"
    assert "RAWKEY" not in r
    assert f(h, {"name": "n", "model": "pm"}, model="ov") == "n||ov|HASH1234"
    assert f(h, {"name": "n", "model": "pm"}, model="") == "n|||HASH1234"
    assert f(h, None) == "|||HASH1234"
    assert f(h, {"name": "n", "model": "pm"}) == "n||pm|HASH1234"
    with pytest.raises(AttributeError):
        f(H(), {})


# ---------------------------------------------------------------- _recall_tokens

def test_recall_tokens():
    f = _core("_recall_tokens")
    h = H(_RECALL_STOP={"stop123"}, _folda=lambda s: s.replace("č", "c"),
          _re=re, _recall_strip=lambda t: str(t))
    assert f(h, "Račun broj ab12 i racunovodstvo") == ["ab12", "racunovodstvo"]
    assert f(h, "ab no tiny xy") == []
    assert f(h, "stop123 abc-9") == ["abc-9"]  # stopword excluded
    assert f(h, "abcdef ABCDE") == ["abcdef"]  # len>=6 or digit
    assert f(h, "a12 b") == ["a12"]  # digit tokens accepted at len>=3
    h2 = H(_RECALL_STOP=set(), _folda=lambda s: 1 / 0, _re=re, _recall_strip=str)
    assert f(h2, "abcdef") == []
    with pytest.raises(AttributeError):
        f(H(), "x")
