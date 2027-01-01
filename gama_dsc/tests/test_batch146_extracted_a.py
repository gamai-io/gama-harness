"""Batch 146 group A: wrapper forwarding (static AST) + package behavior with fake harnesses.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import collections
import contextlib
import hashlib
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
HARNESS_SRC = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
HARNESS_TREE = ast.parse(HARNESS_SRC)
STATE_SRC = (ROOT / "gama_core" / "runtime" / "harness_state.py").read_text(encoding="utf-8")
STATE_TREE = ast.parse(STATE_SRC)
NODEF = inspect.Parameter.empty

# name -> (module, alias, globals, params[(name, default)], varargs, varkw)
SPEC = {
    "_gamacode_early_bootstrap": ("gama_core.runtime.gamacode_early_bootstrap", "_gamacode_early_bootstrap_core", [], [], None, None),
    "load_mcp_tools": ("gama_core.tools.load_mcp_tools", "load_mcp_tools_core", ["MCP_NAMES", "MCP_TOOLS"], [("force", False)], None, None),
    "try_fast_codegen": ("gama_core.fastpath.try_fast_codegen", "try_fast_codegen_core", ["_CODEGEN_CALLS"], [("text", NODEF)], None, None),
    "_external_defs": ("gama_core.tools.external_defs", "_external_defs_core", ["_EXT_DEFS_CACHE"], [], None, None),
    "_slash_search_dirs": ("gama_core.tools.slash_search_dirs", "_slash_search_dirs_core", [], [("cwd", None)], None, None),
    "_semcache_bounded": ("gama_core.llm.semcache_bounded", "_semcache_bounded_core", [], [("fn", NODEF)], "a", "kw"),
    "_apply_fastpath_core_gate_core": ("gama_core.fastpath.apply_fastpath_core_gate_core", "_apply_fastpath_core_gate_core_core", [], [], None, None),
    "_risk_shadow_v2": ("gama_core.validation.risk_shadow_v2", "_risk_shadow_v2_core", ["_RISK_SHADOW_T1_RE", "_RISK_SHADOW_T2_RE"], [("text", NODEF), ("sid", "")], None, None),
    "_hk_active": ("gama_core.hooks.hk_active", "_hk_active_core", ["_HK_EV"], [("event", NODEF)], None, None),
    "_resume_sid_lock": ("gama_core.sessions.resume_sid_lock", "_resume_sid_lock_core", [], [("sid", NODEF)], None, None),
    "_rewind_sid_lock": ("gama_core.storage.rewind_sid_lock", "_rewind_sid_lock_core", [], [("sid", NODEF)], None, None),
    "_lsp_warmup": ("gama_core.tools.lsp_warmup", "_lsp_warmup_core", [], [], None, None),
    "_ext_defs_refresh": ("gama_core.tools.ext_defs_refresh", "_ext_defs_refresh_core", ["_EXT_DEFS_CACHE"], [], None, None),
    "_apply_fastpath_core_gate": ("gama_core.fastpath.apply_fastpath_core_gate", "_apply_fastpath_core_gate_wrapped", [], [], None, None),
    "_lsp_call": ("gama_core.tools.lsp_call", "_lsp_call_core", [], [("fn", NODEF), ("timeout", NODEF)], "a", "kw"),
    "_busy_watchdog": ("gama_core.runtime.busy_watchdog", "_busy_watchdog_core", [], [], None, None),
    "_schema_params": ("gama_core.tools.schema_params", "_schema_params_core", ["_SCHEMA_MAP"], [("name", NODEF)], None, None),
    "_global_fact_get": ("gama_core.memory.global_fact_get", "_global_fact_get_core", ["_GLOBAL_FACTS"], [], None, None),
    "_provider_apply_active": ("gama_core.llm.provider_apply_active", "_provider_apply_active_core", ["PROVIDERS"], [("provs", NODEF)], None, None),
    "_audit": ("gama_core.runtime.audit", "_audit_core", ["_AUDIT_PREV"], [("name", NODEF), ("args", NODEF), ("ok", NODEF)], None, None),
    "_calc_tool": ("gama_core.tools.calc_tool", "_calc_tool_core", [], [("args", NODEF)], None, None),
}
NAMES = sorted(SPEC)
assert len(NAMES) == 21


def _wrapper(name):
    c = [n for n in HARNESS_TREE.body if isinstance(n, ast.FunctionDef) and n.name == name]
    assert c, name
    return c[-1]


def _mod(name):
    return import_module(SPEC[name][0])


def _fn(name):
    return getattr(_mod(name), name)


def _ns(**kw):
    return types.SimpleNamespace(**kw)


def _fake_os(environ=None, **extra):
    d = dict(path=os.path, environ=dict(environ or {}), getcwd=os.getcwd, chmod=os.chmod,
             makedirs=os.makedirs, remove=os.remove, replace=os.replace)
    d.update(extra)
    return types.SimpleNamespace(**d)


# ----------------------------------------------------------------- wrappers / signatures


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_ast_forwarding(name):
    mod, alias, _g, params, va, kw = SPEC[name]
    fn = _wrapper(name)
    a = fn.args
    assert [x.arg for x in a.args] == [p[0] for p in params]
    assert (a.vararg.arg if a.vararg else None) == va
    assert (a.kwarg.arg if a.kwarg else None) == kw
    assert not a.kwonlyargs
    dflt = [ast.literal_eval(d) for d in a.defaults]
    expect = [p[1] for p in params if p[1] is not NODEF]
    assert dflt == expect
    assert not fn.decorator_list  # wrappers are plain (even for contextmanagers)
    body = [s for s in fn.body if not (isinstance(s, ast.Expr) and isinstance(getattr(s, "value", None), ast.Constant))]
    assert len(body) == 1 and isinstance(body[0], ast.Return)
    req = [p[0] for p in params if p[1] is NODEF]
    opt = [p[0] for p in params if p[1] is not NODEF]
    variants = []
    for opt_kw in (False, True):
        args = ["sys.modules[__name__]"] + req
        args += [("%s=%s" % (n, n) if opt_kw else n) for n in opt]
        if va:
            args.append("*" + va)
        if kw:
            args.append("**" + kw)
        variants.append(ast.unparse(ast.parse("%s(%s)" % (alias, ", ".join(args))).body[0].value))
    assert ast.unparse(body[0].value) in variants


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_import_alias_present(name):
    mod, alias, *_ = SPEC[name]
    found = False
    for n in ast.walk(HARNESS_TREE):
        if isinstance(n, ast.ImportFrom) and n.module == mod:
            for al in n.names:
                if al.name == name and al.asname == alias:
                    found = True
    assert found, (mod, name, alias)


@pytest.mark.parametrize("name", NAMES)
def test_harness_globals_exist(name):
    assigned = set()
    for tree in (HARNESS_TREE, STATE_TREE):
        for n in ast.walk(tree):
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    for x in ast.walk(t):
                        if isinstance(x, ast.Name):
                            assigned.add(x.id)
            elif isinstance(n, (ast.AnnAssign, ast.AugAssign)) and isinstance(n.target, ast.Name):
                assigned.add(n.target.id)
    for g in SPEC[name][2]:
        assert g in assigned, g


@pytest.mark.parametrize("name", NAMES)
def test_package_signature_and_no_global_stmt(name):
    mod, alias, _g, params, va, kw = SPEC[name]
    f = _fn(name)
    sig = inspect.signature(f)
    ps = list(sig.parameters.values())
    assert ps[0].name == "harness"
    rest = ps[1:]
    names = [p.name for p in rest if p.kind == p.POSITIONAL_OR_KEYWORD]
    assert names == [p[0] for p in params]
    for p in rest:
        if p.kind == p.POSITIONAL_OR_KEYWORD:
            want = dict(params)[p.name]
            assert p.default is want or p.default == want
    assert any(p.kind == p.VAR_POSITIONAL and p.name == va for p in rest) == bool(va)
    assert any(p.kind == p.VAR_KEYWORD and p.name == kw for p in rest) == bool(kw)
    tree = ast.parse(Path(inspect.getsourcefile(_mod(name))).read_text(encoding="utf-8"))
    assert not any(isinstance(n, ast.Global) for n in ast.walk(tree))
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "globals":
            pytest.fail("globals() call left in package")


@pytest.mark.parametrize("name", ["_resume_sid_lock", "_rewind_sid_lock"])
def test_contextmanager_decorator_kept_in_package(name):
    f = _fn(name)
    assert hasattr(f, "__wrapped__")
    assert inspect.isgeneratorfunction(f.__wrapped__)


@pytest.mark.parametrize("name", NAMES)
def test_py_compile_package_module(name):
    import py_compile
    py_compile.compile(inspect.getsourcefile(_mod(name)), doraise=True)


# ----------------------------------------------------------------- _gamacode_early_bootstrap


def _boot_h(tmp_path, frozen=False, environ=None):
    sysns = _ns(frozen=frozen, executable=str(tmp_path / "app.exe"), path=[])
    if not frozen:
        del sysns.frozen
    return _ns(os=_fake_os(environ), sys=sysns, __file__=str(tmp_path / "sub" / "gama_harness.py"))


def test_boot_not_frozen_loads_env_no_override(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "config.env").write_text(
        "# c\nA1=x\nB1 = \"q\"\nC1='z'\nEXIST=new\nbadline\n=novar\n\n", encoding="utf-8")
    h = _boot_h(tmp_path, environ={"EXIST": "old"})
    base = _fn("_gamacode_early_bootstrap")(h)
    assert base == str(tmp_path / "sub")
    e = h.os.environ
    assert e["A1"] == "x" and e["B1"] == "q" and e["C1"] == "z"
    assert e["EXIST"] == "old"
    assert e["GAMA_HARNESS_ENVFILE"] == str(tmp_path / "sub" / "config.env")
    assert h.sys.path == []


def test_boot_prefers_gamacode_env_and_dotenv_fallback(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / ".env").write_text("DOT=1\n", encoding="utf-8")
    h = _boot_h(tmp_path)
    _fn("_gamacode_early_bootstrap")(h)
    assert h.os.environ["DOT"] == "1"
    custom = tmp_path / "custom.env"
    custom.write_text("CUS=2\n", encoding="utf-8")
    h2 = _boot_h(tmp_path, environ={"GAMACODE_ENV": str(custom)})
    _fn("_gamacode_early_bootstrap")(h2)
    assert h2.os.environ["CUS"] == "2" and "DOT" not in h2.os.environ


def test_boot_not_frozen_no_env_creates_nothing(tmp_path):
    (tmp_path / "sub").mkdir()
    h = _boot_h(tmp_path)
    _fn("_gamacode_early_bootstrap")(h)
    assert not (tmp_path / "sub" / "config.env").exists()
    assert "GAMA_HARNESS_ENVFILE" not in h.os.environ


def test_boot_frozen_creates_config_and_syspath(tmp_path):
    h = _boot_h(tmp_path, frozen=True)
    base = _fn("_gamacode_early_bootstrap")(h)
    assert base == str(tmp_path)
    cfg = tmp_path / "config.env"
    txt = cfg.read_text(encoding="utf-8")
    assert "HARNESS_PORT=7125" in txt and "GAMA_HARNESS_TOKEN=" in txt
    assert (cfg.stat().st_mode & 0o777) == 0o600
    assert h.os.environ["GAMA_HARNESS_PORT"] == "7125"
    assert len(h.os.environ["GAMA_HARNESS_TOKEN"]) >= 32
    assert h.sys.path[0] == str(tmp_path)
    # second run: no duplicate sys.path insertion
    _fn("_gamacode_early_bootstrap")(h)
    assert h.sys.path.count(str(tmp_path)) == 1


def test_boot_bad_harness_file_falls_back_to_cwd(tmp_path):
    h = _boot_h(tmp_path)
    h.__dict__["__file__"] = None  # abspath(None) raises -> cwd
    assert _fn("_gamacode_early_bootstrap")(h) == os.getcwd()


# ----------------------------------------------------------------- load_mcp_tools


class _Resp:
    def __init__(self, data):
        self._d = data

    def json(self):
        return self._d


def _mcp_h(tmp_path, get=None, url="http://x", cache=None, **kw):
    logs = []
    calls = []

    def _get(u, headers=None, timeout=None):
        calls.append((u, headers, timeout))
        return get(u, headers, timeout)

    h = _ns(CONFIG={"hc_tok": "cfgtok"}, MCP_URL=url, _MCP_BACKOFF_S=60, _MCP_CACHE_F=str(tmp_path / "mcp.json"),
            _MCP_LAST_FAIL=[0], _MCP_LOADED=[False], _mcp_cache_read=lambda: cache, json=json,
            log=lambda *a, **k: logs.append(a), os=_fake_os(), requests=_ns(get=_get),
            time=_ns(time=time.time, sleep=lambda s: None), MCP_TOOLS=[], MCP_NAMES=set())
    h.__dict__.update(kw)
    h.logs, h.calls = logs, calls
    return h


def test_load_mcp_already_loaded_and_no_url(tmp_path):
    f = _fn("load_mcp_tools")
    h = _mcp_h(tmp_path, url="", get=lambda *a: 1 / 0)
    h._MCP_LOADED[0] = True
    h.MCP_TOOLS = [1]
    assert f(h) == [1] and h.calls == []
    h2 = _mcp_h(tmp_path, url="", get=lambda *a: 1 / 0)
    assert f(h2) == [] and h2._MCP_LOADED[0] is True


def test_load_mcp_success_writes_cache(tmp_path):
    data = {"tools": [{"name": "t1", "description": "d" * 400, "inputSchema": {"type": "object", "properties": {"a": {}}}},
                      {"description": "noname"}, {"name": "t2"}]}
    h = _mcp_h(tmp_path, get=lambda u, hd, t: _Resp(data))
    res = _fn("load_mcp_tools")(h)
    assert [x["function"]["name"] for x in res] == ["t1", "t2"]
    assert len(res[0]["function"]["description"]) == 300
    assert res[1]["function"]["parameters"] == {"type": "object", "properties": {}}
    assert h.MCP_NAMES == {"t1", "t2"} and h._MCP_LOADED[0] is True
    assert json.loads(Path(h._MCP_CACHE_F).read_text()) == res
    assert h.calls[0][0] == "http://x/tools" and h.calls[0][1] == {"X-Token": "cfgtok"}
    # loaded -> no re-fetch unless force
    n = len(h.calls)
    _fn("load_mcp_tools")(h)
    assert len(h.calls) == n
    _fn("load_mcp_tools")(h, True)
    assert len(h.calls) == n + 1


def test_load_mcp_env_token_and_empty_tools_not_locked(tmp_path):
    h = _mcp_h(tmp_path, get=lambda u, hd, t: _Resp({"tools": []}))
    h.os.environ["GAMA_HC_TOKEN"] = "envtok"
    assert _fn("load_mcp_tools")(h) == []
    assert h.calls[0][1] == {"X-Token": "envtok"}
    assert h._MCP_LOADED[0] is False
    assert any(len(a) > 1 and a[1] == "error" for a in h.logs)


def test_load_mcp_failure_uses_cache_and_backoff(tmp_path):
    def boom(*a):
        raise OSError("down")

    cache = [{"type": "function", "function": {"name": "cached"}}]
    h = _mcp_h(tmp_path, get=boom, cache=cache)
    res = _fn("load_mcp_tools")(h)
    assert len(h.calls) == 3  # 3 attempts
    assert res == cache and h.MCP_NAMES == {"cached"}
    assert h._MCP_LAST_FAIL[0] > 0
    # within backoff: no new calls
    h.MCP_TOOLS = []
    h.MCP_NAMES = set()
    _fn("load_mcp_tools")(h)
    assert len(h.calls) == 3 and h.MCP_NAMES == {"cached"}
    # force bypasses backoff
    _fn("load_mcp_tools")(h, force=True)
    assert len(h.calls) == 6


def test_load_mcp_failure_no_cache_returns_empty(tmp_path):
    h = _mcp_h(tmp_path, get=lambda *a: (_ for _ in ()).throw(OSError("x")), cache=None)
    assert _fn("load_mcp_tools")(h) == []


# ----------------------------------------------------------------- try_fast_codegen

GOOD_CODE = "def add(a, b):\n    return a + b\n\nif __name__ == '__main__':\n    assert add(1, 2) == 3\n    print('ok')\n"


def _cg_h(reply=GOOD_CODE, should=True, calls=0, environ=None, llm=None):
    seen = []

    def _llm(msgs, tools=None, timeout=None, temperature=None):
        seen.append((msgs, tools, timeout, temperature))
        return llm(msgs) if llm else {"message": {"content": reply}}

    h = _ns(_TL_FAST=threading.local(), _codegen_should=lambda t: should, _re=re, llm_chat=_llm,
            os=_fake_os(environ), time=time, _CODEGEN_CALLS=calls)
    h.seen = seen
    return h


def test_codegen_env_disabled_and_gates():
    f = _fn("try_fast_codegen")
    for v in ("0", "off", "no", "false"):
        h = _cg_h(environ={"GAMA_FAST_CODEGEN": v})
        assert f(h, "napisi funkciju") is None and h.seen == []
    h = _cg_h(should=False)
    assert f(h, "x") is None and h.seen == [] and h._CODEGEN_CALLS == 0
    h = _cg_h(calls=41)
    assert f(h, "x") is None and h.seen == []
    h = _cg_h()
    h._TL_FAST.off = True
    assert f(h, "x") is None and h.seen == []


def test_codegen_short_or_no_def_returns_none_but_counts():
    f = _fn("try_fast_codegen")
    h = _cg_h(reply="def f(): pass")
    assert f(h, "x") is None and h._CODEGEN_CALLS == 1
    h = _cg_h(reply="print('hello world') " * 5)
    assert f(h, "x") is None
    h = _cg_h(llm=lambda m: 1 / 0)
    assert f(h, "x") is None


def test_codegen_success_and_failure_selftest():
    f = _fn("try_fast_codegen")
    h = _cg_h(reply="```python\n" + GOOD_CODE + "```")
    r = f(h, " napisi add ")
    try:
        assert r["ok"] is True and r["engine"] == "codegen" and r["steps"] == 1
        assert "Self-test: rc=0" in r["say"] and "ok" in r["say"]
        assert h._CODEGEN_CALLS == 1
        assert h.seen[0][0][1]["content"] == "napisi add" and h.seen[0][1] is None and h.seen[0][3] == 0.0
        assert r["trajectory"][0]["args"]["file"] == r["file"]
    finally:
        with contextlib.suppress(OSError):
            os.remove(r["file"])
    bad = "def boom():\n    raise ValueError('x')\n\nif __name__ == '__main__':\n    boom()\n"
    r2 = f(_cg_h(reply=bad), "x")
    try:
        assert r2["ok"] is False and "Self-test: rc=1" in r2["say"] and "Greska" in r2["say"]
    finally:
        with contextlib.suppress(OSError):
            os.remove(r2["file"])


# ----------------------------------------------------------------- _external_defs / _ext_defs_refresh


class _MM:
    def __init__(self, defs, servers=True):
        self._defs = defs
        self.servers = {"s": 1} if servers else {}

    def defs(self):
        return self._defs


def _d(n):
    return {"type": "function", "function": {"name": n}}


def _ext_h(tmp_path, mm=None, ext=False, cache=None, tools=(), mcp_names=(), loads=None):
    h = _ns(MCP_NAMES=set(mcp_names), TOOLS=list(tools), WORKDIR=str(tmp_path), _ext_defs_refresh=lambda: None,
            _external_profile=lambda: ext, _mcp_mgr=lambda: mm, json=json, load_mcp_tools=lambda: loads.append(1) if loads is not None else None,
            os=os, threading=threading, time=time, _EXT_DEFS_CACHE=cache or [])
    return h


def test_external_defs_external_profile_empty(tmp_path):
    h = _ext_h(tmp_path, ext=True, cache=[_d("z")])
    assert _fn("_external_defs")(h) == []


def test_external_defs_memory_cache_returned(tmp_path):
    c = [_d("z")]
    h = _ext_h(tmp_path, cache=c)
    assert _fn("_external_defs")(h) is c


def test_external_defs_builds_filters_and_persists(tmp_path):
    loads = []
    mm = _MM([_d("a"), _d("known"), _d("b"), {"function": {}}])
    h = _ext_h(tmp_path, mm=mm, tools=[_d("known")], mcp_names={"m"}, loads=loads)
    out = _fn("_external_defs")(h)
    assert [x["function"]["name"] for x in out] == ["a", "b"]
    assert h._EXT_DEFS_CACHE == out and loads == [1]
    assert json.loads((tmp_path / "_ext_defs_cache.json").read_text()) == out
    assert not (tmp_path / "_ext_defs_cache.json.tmp").exists()


def test_external_defs_no_mgr_returns_empty_no_cache(tmp_path):
    h = _ext_h(tmp_path, mm=None)
    assert _fn("_external_defs")(h) == []
    assert h._EXT_DEFS_CACHE == []


def test_external_defs_fresh_disk_cache_triggers_refresh(tmp_path):
    big = [_d("n%d" % i) for i in range(60)]
    (tmp_path / "_ext_defs_cache.json").write_text(json.dumps(big))
    ev = threading.Event()
    h = _ext_h(tmp_path)
    h._ext_defs_refresh = ev.set
    out = _fn("_external_defs")(h)
    assert out == big and h._EXT_DEFS_CACHE == big
    assert ev.wait(2)


def test_external_defs_small_disk_cache_ignored(tmp_path):
    (tmp_path / "_ext_defs_cache.json").write_text(json.dumps([_d("x")] * 5))
    h = _ext_h(tmp_path, mm=None)
    assert _fn("_external_defs")(h) == []


def test_ext_defs_refresh_threshold_and_write(tmp_path):
    f = _fn("_ext_defs_refresh")
    big = [_d("n%d" % i) for i in range(51)] + [_d("known")]
    h = _ext_h(tmp_path, mm=_MM(big), tools=[_d("known")])
    f(h)
    assert len(h._EXT_DEFS_CACHE) == 51
    assert len(json.loads((tmp_path / "_ext_defs_cache.json").read_text())) == 51
    # boundary: exactly 50 -> untouched
    h2 = _ext_h(tmp_path / "..", mm=_MM([_d("k%d" % i) for i in range(50)]))
    h2.WORKDIR = str(tmp_path / "other")
    os.makedirs(h2.WORKDIR)
    f(h2)
    assert h2._EXT_DEFS_CACHE == [] and not os.path.exists(os.path.join(h2.WORKDIR, "_ext_defs_cache.json"))


def test_ext_defs_refresh_no_mgr_and_errors(tmp_path):
    f = _fn("_ext_defs_refresh")
    h = _ext_h(tmp_path, mm=None)
    assert f(h) is None
    h2 = _ext_h(tmp_path, mm=_MM([_d("n%d" % i) for i in range(60)]))
    h2.WORKDIR = str(tmp_path / "missing_dir")  # write fails -> swallowed
    assert f(h2) is None


def test_ext_defs_refresh_empty_defs_wait_bounded(tmp_path):
    t = [1000.0]

    def now():
        t[0] += 10
        return t[0]

    h = _ext_h(tmp_path, mm=_MM([]))
    h.time = _ns(time=now, sleep=lambda s: None)
    _fn("_ext_defs_refresh")(h)
    assert h._EXT_DEFS_CACHE == []


# ----------------------------------------------------------------- _slash_search_dirs


def test_slash_search_dirs_order_dedupe(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".gamacode" / "commands").mkdir(parents=True)
    (home / ".claude" / "commands").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    cwd = tmp_path / "cwd"
    (cwd / ".gama" / "commands").mkdir(parents=True)
    wd = tmp_path / "wd"
    (wd / ".claude" / "commands").mkdir(parents=True)
    inst = tmp_path / "inst"
    inst.mkdir()
    h = _ns(WORKDIR=str(wd), _SLASH_DIR=str(inst), _cwd_effective=lambda: str(cwd), os=os)
    out = _fn("_slash_search_dirs")(h)
    R = os.path.realpath
    assert out == [("project", R(cwd / ".gama" / "commands")), ("project", R(wd / ".claude" / "commands")),
                   ("user", R(home / ".gamacode" / "commands")), ("user", R(home / ".claude" / "commands")),
                   ("install", R(inst))]
    # same cwd as workdir -> deduped
    h.WORKDIR = str(cwd)
    assert len(_fn("_slash_search_dirs")(h)) == 5 - 1


def test_slash_search_dirs_missing_and_no_cwd_fn(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "nohome"))
    h = _ns(WORKDIR=str(tmp_path / "nowd"), _SLASH_DIR=str(tmp_path / "missing"), _cwd_effective=lambda: None, os=os)
    assert _fn("_slash_search_dirs")(h) == []
    h2 = _ns(WORKDIR=str(tmp_path), _SLASH_DIR=str(tmp_path), _cwd_effective="notcallable", os=os)
    assert _fn("_slash_search_dirs")(h2, cwd="ignored") == [("install", os.path.realpath(tmp_path))]
    h3 = _ns(WORKDIR=None, _SLASH_DIR=str(tmp_path), _cwd_effective=lambda: 1 / 0, os=os)
    assert _fn("_slash_search_dirs")(h3) == [("install", os.path.realpath(tmp_path))]


# ----------------------------------------------------------------- _semcache_bounded


def _sc_h(environ=None):
    logs = []
    return _ns(log=lambda *a, **k: logs.append(a), os=_fake_os(environ), threading=threading, logs=logs)


def test_semcache_fast_result_and_args():
    h = _sc_h({"GAMA_SEMCACHE_CALL_TIMEOUT": "2"})
    assert _fn("_semcache_bounded")(h, lambda a, b=0: (a, b), 1, b=2) == (1, 2)
    assert h.logs == []


def test_semcache_timeout_returns_none_logs():
    h = _sc_h({"GAMA_SEMCACHE_CALL_TIMEOUT": "0.05"})

    def slow():
        time.sleep(0.4)
        return 1

    assert _fn("_semcache_bounded")(h, slow) is None
    assert h.logs and "SEMCACHE_BOUNDED_V1" in h.logs[0][0] and "slow" in h.logs[0][0]


def test_semcache_exception_returns_none_logs_warn():
    h = _sc_h({"GAMA_SEMCACHE_CALL_TIMEOUT": "2"})

    def bad():
        raise RuntimeError("boom")

    assert _fn("_semcache_bounded")(h, bad) is None
    assert "boom" in h.logs[0][0] and h.logs[0][1] == "warn"


def test_semcache_bad_timeout_env_defaults():
    h = _sc_h({"GAMA_SEMCACHE_CALL_TIMEOUT": "abc"})
    assert _fn("_semcache_bounded")(h, lambda: 7) == 7
    assert _fn("_semcache_bounded")(_sc_h(), lambda: 8) == 8  # default 0.4s


# ----------------------------------------------------------------- fastpath gates


def _gate_h(ext=False, environ=None, core=("try_fast_a",)):
    logs = []
    h = _ns(_FASTPATH_CORE=set(core), _external_profile=lambda: ext, log=lambda *a, **k: logs.append(a),
            os=_fake_os(environ), try_fast_a=lambda: "a", try_fast_b=lambda x=1: "b",
            try_fast_c_core=lambda: "c", try_fast_notcallable=5, other=lambda: "o", logs=logs)
    return h


def test_gate_core_disables_non_core():
    h = _gate_h()
    _fn("_apply_fastpath_core_gate_core")(h)
    assert h.try_fast_a() == "a"
    assert h.try_fast_b(3, k=1) is None
    assert h.try_fast_c_core() == "c" and h.other() == "o" and h.try_fast_notcallable == 5
    assert h._FASTPATH_DISABLED == ["try_fast_b"]
    assert "ugaseno 1" in h.logs[0][0]


def test_gate_core_env_off_is_noop():
    for v in ("0", "false", "off", "no"):
        h = _gate_h(environ={"GAMA_FASTPATH_CORE_ONLY": v})
        _fn("_apply_fastpath_core_gate_core")(h)
        assert h.try_fast_b() == "b" and not hasattr(h, "_FASTPATH_DISABLED")


def test_gate_core_external_profile_disables_all_and_ignores_env():
    h = _gate_h(ext=True, environ={"GAMA_FASTPATH_CORE_ONLY": "0"})
    _fn("_apply_fastpath_core_gate_core")(h)
    assert h.try_fast_a() is None and h.try_fast_b() is None
    assert h._FASTPATH_DISABLED == ["try_fast_a", "try_fast_b"]
    assert h.logs == []  # no log in external profile


def test_gate_core_profile_exception_treated_internal():
    h = _gate_h()
    h._external_profile = lambda: 1 / 0
    _fn("_apply_fastpath_core_gate_core")(h)
    assert h.try_fast_b() is None


def _gate_outer_h(ext, lean=("l",)):
    calls = []
    return _ns(_FASTPATH_LEAN=set(lean), _FASTPATH_CORE={"core"}, _apply_fastpath_core_gate_core=lambda: calls.append(1),
               _external_profile=lambda: ext, calls=calls)


def test_gate_outer_external(monkeypatch):
    h = _gate_outer_h(True)
    _fn("_apply_fastpath_core_gate")(h)
    assert h._FASTPATH_CORE == set() and h._FASTPATH_LEAN == set() and h.calls == [1]


def test_gate_outer_lean_profile(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_p1", _ns(fastpath_profile=lambda: "lean"))
    h = _gate_outer_h(False)
    _fn("_apply_fastpath_core_gate")(h)
    assert h._FASTPATH_CORE == {"l"} and h.calls == [1]


def test_gate_outer_core_and_import_failure(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_p1", _ns(fastpath_profile=lambda: "core"))
    h = _gate_outer_h(False)
    _fn("_apply_fastpath_core_gate")(h)
    assert h._FASTPATH_CORE == {"core"} and h.calls == [1]
    monkeypatch.setitem(sys.modules, "gama_p1", None)  # import raises
    h2 = _gate_outer_h(False)
    _fn("_apply_fastpath_core_gate")(h2)
    assert h2._FASTPATH_CORE == {"core"} and h2.calls == [1]
    h3 = _gate_outer_h(False)
    h3._external_profile = lambda: 1 / 0
    _fn("_apply_fastpath_core_gate")(h3)
    assert h3.calls == [1]


def test_gate_external_exception_uses_updated_lean(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_p1", _ns(fastpath_profile=lambda: "lean"))
    h = _gate_outer_h(True, lean=("stale",))
    def core():
        h.calls.append(1)
        raise RuntimeError("core boom")
    h._apply_fastpath_core_gate_core = core
    with pytest.raises(RuntimeError):
        _fn("_apply_fastpath_core_gate")(h)
    assert h._FASTPATH_CORE == set() and h._FASTPATH_LEAN == set() and h.calls == [1, 1]


# ----------------------------------------------------------------- _risk_shadow_v2


def _risk_h(environ=None):
    return _ns(CONFIG={"model": "m1"}, _RISK_SHADOW_T1=[r"rm\s+-rf"], _RISK_SHADOW_T2=[r"password"], hashlib=hashlib,
               json=json, os=_fake_os(environ, makedirs=os.makedirs), re=re, time=time,
               _RISK_SHADOW_T1_RE=None, _RISK_SHADOW_T2_RE=None)


def test_risk_shadow_levels_and_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    f = _fn("_risk_shadow_v2")
    h = _risk_h()
    assert f(h, "hello world") is None
    assert len(h._RISK_SHADOW_T1_RE) == 1 and h._RISK_SHADOW_T2_RE[0].flags & re.I
    r1 = f(h, "please RM -RF /", "s" * 100)
    assert r1["risk"] == 0.9 and r1["would_block"] is True and r1["t1"] == 1 and len(r1["sid"]) == 64
    assert r1["model"] == "m1" and r1["sha16"] == hashlib.sha256(b"please RM -RF /").hexdigest()[:16]
    r2 = f(h, "my Password is", None)
    assert r2["risk"] == 0.7 and r2["would_block"] is False and r2["sid"] == ""
    lines = (tmp_path / "workspace/out/risk_shadow.jsonl").read_text().splitlines()
    assert len(lines) == 2 and json.loads(lines[0])["risk"] == 0.9


def test_risk_shadow_env_flags(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    f = _fn("_risk_shadow_v2")
    for v in ("0", "false", "no", "off"):
        assert f(_risk_h({"GAMA_RISK_SHADOW": v}), "rm -rf /") is None
    assert not (tmp_path / "workspace").exists()
    r = f(_risk_h({"GAMA_RISK_SHADOW_ALL": "1"}), "benign", "x")
    assert r["risk"] == 0.0 and r["would_block"] is False
    assert f(_risk_h(), None) is None


def test_risk_shadow_bad_regex_returns_none(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    h = _risk_h()
    h._RISK_SHADOW_T1 = ["("]
    assert _fn("_risk_shadow_v2")(h, "x") is None


# ----------------------------------------------------------------- _hk_active


class _HKmod:
    def __init__(self, hooks):
        self.hooks, self.n = hooks, 0

    def load_hooks(self):
        self.n += 1
        if isinstance(self.hooks, Exception):
            raise self.hooks
        return self.hooks


def _hk_h(hk, ev=(), ts=0.0):
    return _ns(_HK=hk, _HK_LOCK=threading.Lock(), _HK_REFRESH_TS=[ts], time=time, _HK_EV=set(ev))


def test_hk_active_none_module_false():
    assert _fn("_hk_active")(_hk_h(None), "x") is False


def test_hk_active_cached_event_true_without_load():
    hk = _HKmod({})
    h = _hk_h(hk, ev={"pre"})
    assert _fn("_hk_active")(h, "pre") is True and hk.n == 0


def test_hk_active_refresh_and_bound():
    hk = _HKmod({"pre": [1], "post": [], "x": None})
    h = _hk_h(hk)
    f = _fn("_hk_active")
    assert f(h, "pre") is True and h._HK_EV == {"pre"} and hk.n == 1
    assert f(h, "post") is False and hk.n == 1  # refresh bounded to once per 5s
    h._HK_REFRESH_TS[0] = time.time() - 6
    hk.hooks = {"post": [1]}
    assert f(h, "post") is True and hk.n == 2 and h._HK_EV == {"post"}


def test_hk_active_load_error_and_none_hooks():
    h = _hk_h(_HKmod(RuntimeError("x")))
    assert _fn("_hk_active")(h, "pre") is False
    h2 = _hk_h(_HKmod(None))
    assert _fn("_hk_active")(h2, "pre") is False and h2._HK_EV == set()


# ----------------------------------------------------------------- sid locks


def _lock_h(prefix, mx=2):
    return _ns(**{"_%s_LOCK" % prefix: threading.Lock(), "_%s_LOCKS" % prefix: collections.OrderedDict(),
                  "_%s_LOCKS_MAX" % prefix: mx}, threading=threading)


@pytest.mark.parametrize("name,prefix,trunc", [("_resume_sid_lock", "RESUME", 80), ("_rewind_sid_lock", "REWIND", None)])
def test_sid_lock_keys_and_counts(name, prefix, trunc):
    f = _fn(name)
    h = _lock_h(prefix, mx=10)
    locks = getattr(h, "_%s_LOCKS" % prefix)
    with f(h, None):
        assert "default" in locks and locks["default"][1] == 1
    assert locks["default"][1] == 0
    with f(h, ""):
        pass
    long = "s" * 200
    with f(h, long):
        pass
    key = "s" * trunc if trunc else long
    assert key in locks and locks[key][1] == 0
    with f(h, 12345):
        pass
    assert "12345" in locks


@pytest.mark.parametrize("name,prefix", [("_resume_sid_lock", "RESUME"), ("_rewind_sid_lock", "REWIND")])
def test_sid_lock_eviction_and_exception(name, prefix):
    f = _fn(name)
    h = _lock_h(prefix, mx=1)
    locks = getattr(h, "_%s_LOCKS" % prefix)
    with f(h, "a"):
        with f(h, "b"):
            assert len(locks) == 2  # both in use: not evicted
    with f(h, "c"):
        assert list(locks) == ["c"]
    with pytest.raises(ValueError):
        with f(h, "c"):
            raise ValueError("x")
    assert locks["c"][1] == 0
    with f(h, "c"):  # lock released after exception
        pass


@pytest.mark.parametrize("name,prefix", [("_resume_sid_lock", "RESUME"), ("_rewind_sid_lock", "REWIND")])
def test_sid_lock_mutual_exclusion_same_sid(name, prefix):
    f = _fn(name)
    h = _lock_h(prefix, mx=8)
    inside, maxin, guard = [0], [0], threading.Lock()

    def worker():
        with f(h, "same"):
            with guard:
                inside[0] += 1
                maxin[0] = max(maxin[0], inside[0])
            time.sleep(0.02)
            with guard:
                inside[0] -= 1

    ts = [threading.Thread(target=worker) for _ in range(4)]
    [t.start() for t in ts]
    [t.join(5) for t in ts]
    assert maxin[0] == 1


# ----------------------------------------------------------------- _lsp_warmup


def _warm_h(tmp_path, ext=False, environ=None, exec_tool=None):
    calls = []

    def _exec(name, args):
        calls.append((name, dict(args), os.path.exists(args["file"])))
        if exec_tool:
            raise exec_tool

    env = {"GAMA_LSP_WARMUP_DELAY": "0"}
    env.update(environ or {})
    return _ns(WORKDIR=str(tmp_path), _ORIG_EXEC_TOOL=_exec, _external_profile=lambda: ext, log=lambda *a, **k: None,
               os=_fake_os(env), calls=calls)


def test_lsp_warmup_runs_and_cleans(tmp_path):
    h = _warm_h(tmp_path)
    assert _fn("_lsp_warmup")(h) is None
    assert h.calls == [("lsp_diagnostics", {"file": str(tmp_path / "_lsp_warm" / "warm.py"), "timeout": 40}, True)]
    assert not (tmp_path / "_lsp_warm" / "warm.py").exists()


def test_lsp_warmup_external_skipped_unless_enabled(tmp_path):
    h = _warm_h(tmp_path, ext=True)
    _fn("_lsp_warmup")(h)
    assert h.calls == [] and not (tmp_path / "_lsp_warm").exists()
    for v in ("1", "true", "on", "yes", "ON"):
        h2 = _warm_h(tmp_path, ext=True, environ={"GAMA_LSP_SERENA_WARM": v})
        _fn("_lsp_warmup")(h2)
        assert len(h2.calls) == 1


def test_lsp_warmup_tool_error_swallowed(tmp_path):
    h = _warm_h(tmp_path, exec_tool=RuntimeError("no lsp"))
    assert _fn("_lsp_warmup")(h) is None and len(h.calls) == 1


# ----------------------------------------------------------------- _lsp_call


def test_lsp_call_results_and_forwarding():
    f = _fn("_lsp_call")
    assert f(None, lambda a, b=0: a + b, 2, 1, b=4) == (5, None)
    assert f(None, lambda: None, 1) == (None, None)


def test_lsp_call_timeout_and_error():
    f = _fn("_lsp_call")
    res, err = f(None, lambda: time.sleep(0.3), 0.05)
    assert res is None and err == "timeout 0s"
    res, err = f(None, lambda: (_ for _ in ()).throw(ValueError("bad" + "x" * 500)), 2)
    assert res is None and err.startswith("ValueError: bad") and len(err) == len("ValueError: ") + 400


# ----------------------------------------------------------------- _busy_watchdog


class _Stop(BaseException):
    pass


def _run_wd(h, monkeypatch, iterations):
    n = [0]

    def sl(s):
        n[0] += 1
        assert s == 10
        if n[0] > iterations:
            raise _Stop()

    monkeypatch.setattr(time, "sleep", sl)
    with pytest.raises(_Stop):
        _fn("_busy_watchdog")(h)
    return n[0]


def _wd_h(busy=0, since=0, act=0, once=None):
    cnt = [0]

    def _once():
        cnt[0] += 1
        if once:
            raise once

    return _ns(BUSY=[busy], _BUSY_ACT=[act], _BUSY_LOCK=threading.Lock(), _BUSY_SINCE=[since],
               _sid_lock_watchdog_once=_once, cnt=cnt)


def test_busy_watchdog_idle_resets_since(monkeypatch):
    h = _wd_h(busy=0, since=5)
    _run_wd(h, monkeypatch, 2)
    assert h._BUSY_SINCE[0] == 0 and h.cnt[0] == 2


def test_busy_watchdog_sets_since_when_busy(monkeypatch):
    h = _wd_h(busy=2)
    _run_wd(h, monkeypatch, 1)
    assert h.BUSY[0] == 2 and h._BUSY_SINCE[0] > 0


def test_busy_watchdog_resets_after_inactivity(monkeypatch, capsys):
    h = _wd_h(busy=3, since=time.time() - 1000, act=0)
    _run_wd(h, monkeypatch, 1)
    assert h.BUSY[0] == 0 and h._BUSY_SINCE[0] == 0
    assert "BUSY_WATCHDOG_V2" in capsys.readouterr().out


def test_busy_watchdog_recent_activity_no_reset(monkeypatch):
    h = _wd_h(busy=3, since=time.time() - 1000, act=time.time() - 5)
    _run_wd(h, monkeypatch, 1)
    assert h.BUSY[0] == 3
    h2 = _wd_h(busy=3, since=time.time() - 100, act=0)  # below 900s boundary
    _run_wd(h2, monkeypatch, 1)
    assert h2.BUSY[0] == 3


def test_busy_watchdog_survives_callback_error(monkeypatch):
    h = _wd_h(busy=0, once=RuntimeError("x"))
    assert _run_wd(h, monkeypatch, 3) == 4 and h.cnt[0] == 3


# ----------------------------------------------------------------- _schema_params


def test_schema_params_lookup_and_cache():
    f = _fn("_schema_params")
    tools = [{"function": {"name": "a", "parameters": {"p": 1}}}, {"function": {"name": "b"}}, {"function": {}}, {"x": 1}, None]
    h = _ns(TOOLS=tools, _SCHEMA_MAP=None)
    assert f(h, "a") == {"p": 1}
    assert f(h, "b") == {}
    assert f(h, "zz") is None and f(h, None) is None and f(h, "") is None
    assert h._SCHEMA_MAP == {"a": {"p": 1}, "b": {}}
    tools.append({"function": {"name": "late", "parameters": {"q": 1}}})
    assert f(h, "late") is None  # cached map retained


def test_schema_params_empty_and_prefilled():
    h = _ns(TOOLS=None, _SCHEMA_MAP=None)
    assert _fn("_schema_params")(h, "a") is None and h._SCHEMA_MAP == {}
    h2 = _ns(TOOLS=[], _SCHEMA_MAP={"k": {"v": 1}})
    assert _fn("_schema_params")(h2, "k") == {"v": 1}
    h3 = _ns(TOOLS=[], _SCHEMA_MAP=5)  # broken map -> error swallowed
    assert _fn("_schema_params")(h3, "k") is None


# ----------------------------------------------------------------- _global_fact_get


def _gf_h(tmp_path, facts=None, write=None):
    p = tmp_path / "facts.json"
    if write is not None:
        p.write_text(write, encoding="utf-8")
    return _ns(_GLOBAL_FACTS_F=str(p), _GLOBAL_FACTS_LOCK=threading.Lock(), json=json, os=os, _GLOBAL_FACTS=facts or [])


def _gs(monkeypatch, facts_ret=None, exc=None):
    calls = []

    def migrate(path, scope):
        calls.append((path, scope))

    def facts(sid, include_global=False, history=True):
        if exc:
            raise exc
        calls.append(("facts", sid, include_global, history))
        return facts_ret

    monkeypatch.setitem(sys.modules, "gama_session", _ns(migrate_json=migrate, facts=facts))
    return calls


def test_global_fact_get_from_session(tmp_path, monkeypatch):
    calls = _gs(monkeypatch, facts_ret=("a", "b"))
    h = _gf_h(tmp_path)
    assert _fn("_global_fact_get")(h) == ["a", "b"]
    assert calls[0] == (h._GLOBAL_FACTS_F, "global") and calls[1] == ("facts", "", True, False)


def test_global_fact_get_file_fallback_last_300(tmp_path, monkeypatch):
    _gs(monkeypatch, facts_ret=[])
    h = _gf_h(tmp_path, write=json.dumps(list(range(400))))
    r = _fn("_global_fact_get")(h)
    assert r == list(range(100, 400)) and h._GLOBAL_FACTS == list(range(400))


def test_global_fact_get_memory_when_no_file_and_errors(tmp_path, monkeypatch):
    _gs(monkeypatch, exc=RuntimeError("x"))
    h = _gf_h(tmp_path, facts=["m1", "m2"])
    assert _fn("_global_fact_get")(h) == ["m1", "m2"]
    monkeypatch.setitem(sys.modules, "gama_session", None)  # ImportError
    assert _fn("_global_fact_get")(h) == ["m1", "m2"]
    h2 = _gf_h(tmp_path, write="{not json")
    assert _fn("_global_fact_get")(h2) == []


# ----------------------------------------------------------------- _provider_apply_active


def test_provider_apply_active_sets_config_and_clears_cache():
    cache = {"x": 1}
    h = _ns(CONFIG={"model": "old", "llm_base": "ob", "llm_key": "ok", "model_canonical": "c"}, _MODELS_RICH_CACHE=cache,
            _resolve_provider_key=lambda k: "resolved:%s" % k, PROVIDERS=None)
    provs = (p for p in [{"model": "m", "base": "b", "key": "K"}, {"model": "m2"}])
    plist = list(provs)
    _fn("_provider_apply_active")(h, plist)
    assert h.PROVIDERS == plist and h.PROVIDERS is not plist
    assert h.CONFIG == {"model": "m", "llm_base": "b", "llm_key": "resolved:K"}
    assert cache == {}


def test_provider_apply_active_partial_and_empty():
    h = _ns(CONFIG={"model": "old", "llm_base": "ob"}, _MODELS_RICH_CACHE={"a": 1}, _resolve_provider_key=lambda k: str(k),
            PROVIDERS=None)
    _fn("_provider_apply_active")(h, [{"key": None}])
    assert h.CONFIG["model"] == "old" and h.CONFIG["llm_base"] == "ob" and h.CONFIG["llm_key"] == "None"
    h2 = _ns(CONFIG={"model": "old"}, _MODELS_RICH_CACHE={"a": 1}, _resolve_provider_key=lambda k: k, PROVIDERS=[1])
    _fn("_provider_apply_active")(h2, [])
    assert h2.PROVIDERS == [] and h2.CONFIG == {"model": "old"} and h2._MODELS_RICH_CACHE == {}


# ----------------------------------------------------------------- _audit


def _audit_h(last=None, drain_exc=None):
    logs, q, drains = [], [], [0]

    def drain():
        drains[0] += 1
        if drain_exc:
            raise drain_exc

    h = _ns(_AUDIT_LOCK=threading.Lock(), _AUDIT_Q=q, _audit_drain=drain, _audit_last_hash=lambda: last, hashlib=hashlib,
            json=json, log=lambda *a, **k: logs.append(a), time=time, _AUDIT_PREV=None, logs=logs, drains=drains)
    return h


def test_audit_hash_chain():
    h = _audit_h(last="abc")
    f = _fn("_audit")
    f(h, "tool1", {"a": 1}, 1)
    f(h, "tool2", "x" * 500, 0)
    r1, r2 = [json.loads(x) for x in h._AUDIT_Q]
    assert r1["prev"] == "abc" and r2["prev"] == r1["hash"] and h._AUDIT_PREV == r2["hash"]
    assert r1["ok"] is True and r2["ok"] is False and len(r2["args"]) == 300
    for r in (r1, r2):
        body = {k: v for k, v in r.items() if k != "hash"}
        assert r["hash"] == hashlib.sha256((r["prev"] + json.dumps(body, ensure_ascii=False, sort_keys=True)).encode()).hexdigest()
    assert h.drains[0] == 2 and h._AUDIT_Q[0].endswith("\n")


def test_audit_genesis_and_error_logged():
    h = _audit_h(last=None)
    _fn("_audit")(h, "t", {}, True)
    assert json.loads(h._AUDIT_Q[0])["prev"] == "0" * 64
    h2 = _audit_h(last="p", drain_exc=RuntimeError("drainfail"))
    _fn("_audit")(h2, "t", {}, True)
    assert h2.logs[0][1] == "error" and "drainfail" in h2.logs[0][0]
    h3 = _audit_h()
    h3._audit_last_hash = lambda: 1 / 0
    _fn("_audit")(h3, "t", {}, True)
    assert h3._AUDIT_Q == [] and h3.logs


# ----------------------------------------------------------------- _calc_tool


def _calc_h(fn=None):
    return _ns(_calc_safe=fn or (lambda e: {"2+2": 4.0, "1/3": 1 / 3, "big": 1e15, "int": 5, "neg": -2.50, "tiny": 1e-12}[e]))


def test_calc_tool_formatting():
    f = _fn("_calc_tool")
    r = f(_calc_h(), {"expr": " 2+2 "})
    assert r == {"ok": True, "say": "4", "value": 4.0, "expr": "2+2", "tool": "calc"}
    assert f(_calc_h(), {"expression": "1/3"})["say"] == "0.3333333333"
    assert f(_calc_h(), {"text": "big"})["say"] == "1000000000000000"
    assert f(_calc_h(), {"expr": "int"})["say"] == "5"
    assert f(_calc_h(), {"expr": "neg"})["say"] == "-2.5"
    assert f(_calc_h(), {"expr": "tiny"})["say"] == "0"


def test_calc_tool_errors():
    f = _fn("_calc_tool")
    for a in ({}, None, "2+2", [], {"expr": "  "}, {"expr": None}):
        r = f(_calc_h(), a)
        assert r["ok"] is False and r["tool"] == "calc" and "provide expr" in r["err"]
    r = f(_calc_h(), {"expr": "zzz"})
    assert r["ok"] is False and r["err"].startswith("calc: ")
    r = f(_calc_h(lambda e: 1 / 0), {"expr": "x"})
    assert "division by zero" in r["err"]
    r = f(_calc_h(lambda e: (_ for _ in ()).throw(ValueError("e" * 500))), {"expr": "x"})
    assert len(r["err"]) == len("calc: ") + 120
