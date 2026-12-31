# -*- coding: utf-8 -*-
"""Slice 3: gama_core.utils (jsonutil, compute, paths, route_phase, toolfix) + root shim compat."""
import importlib
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

NAMES = ["jsonutil", "compute", "paths", "route_phase", "toolfix"]


def _pkg(n):
    return importlib.import_module("gama_core.utils." + n)


def _root(n):
    return importlib.import_module("gama_" + n)


def _symbols(mod):
    return [k for k in vars(mod) if not (k.startswith("__") and k.endswith("__"))]


@pytest.mark.parametrize("name", NAMES)
def test_shim_symbols_identity(name):
    pkg, root = _pkg(name), _root(name)
    syms = _symbols(pkg)
    assert syms
    for k in syms:
        assert hasattr(root, k), "%s: missing %s" % (name, k)
        assert getattr(root, k) is getattr(pkg, k), "%s: identity differs for %s" % (name, k)


@pytest.mark.parametrize("name", NAMES)
def test_private_helpers_preserved(name):
    pkg, root = _pkg(name), _root(name)
    priv = [k for k in _symbols(pkg) if k.startswith("_")]
    for k in priv:
        assert getattr(root, k) is getattr(pkg, k)
    if name == "jsonutil":
        assert {"_json_ctrl_sanitize", "_strip_cot", "_wants_json", "_json_extract",
                "_CTRL_CHARS_RE", "_JSON_SYS"} <= set(priv)
    if name == "paths":
        assert {"_nt_in_roots", "_ct_safe_path", "_NT_ROOTS", "_FS_DENY"} <= set(priv)


@pytest.mark.parametrize("name", NAMES)
def test_package_import_does_not_import_harness(name):
    code = ("import sys; sys.path.insert(0, %r); import gama_core.utils.%s; "
            "sys.exit(1 if 'gama_harness' in sys.modules else 0)" % (ROOT, name))
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, cwd="/")
    assert r.returncode == 0, r.stderr + r.stdout


# ---------------- jsonutil ----------------
def test_json_ctrl_sanitize():
    j = _root("jsonutil")
    o = dict(a="x\x00y\x07z\tok\n", b=["\x1f1", 2, None], c=3)
    assert j._json_ctrl_sanitize(o) == dict(a="xyz\tok\n", b=["1", 2, None], c=3)
    assert j._json_ctrl_sanitize(5) == 5


def test_strip_cot():
    j = _root("jsonutil")
    s = "I need to think\nLet me check\nReal answer\nStep 1 do"
    assert j._strip_cot(s) == "Real answer"
    assert j._strip_cot("Let me see") == "Let me see"
    assert j._strip_cot("plain") == "plain"


def test_wants_json_and_strip():
    j = _root("jsonutil")
    assert j._wants_json("daj mi rezultat kao json")
    assert j._wants_json("Vrati u JSON formatu")
    assert not j._wants_json("obican tekst")
    assert not j._wants_json(None)
    out = j._strip_json_req("daj mi listu kao json")
    assert "json" not in out.lower()
    assert "listu" in out
    assert j._strip_json_req(None) == ""
    assert "JSON" in j._JSON_SYS


def test_json_extract():
    j = _root("jsonutil")
    assert j._json_extract(None) is None
    assert j._json_extract("  ") is None
    assert j._json_extract('{"a": 1}') == {"a": 1}
    assert j._json_extract('text ```json\n{"a": [1,2]}\n``` tail') == {"a": [1, 2]}
    assert j._json_extract('pre {"k": {"n": 1}} post') == {"k": {"n": 1}}
    assert j._json_extract("pre [1, 2, 3] post") == [1, 2, 3]
    assert j._json_extract("no json here") is None


# ---------------- compute ----------------
def test_safe_eval_ok():
    c = _root("compute")
    assert c.safe_eval("1+2*3") == 7
    assert c.safe_eval("(1+2)*3") == 9
    assert c.safe_eval("-2**2") == -4
    assert c.safe_eval("7 % 4") == 3
    assert c.safe_eval("1/4") == 0.25
    assert c.safe_eval("2**10") == 1024


@pytest.mark.parametrize("expr", [
    "", "   ", None, "1/0", "1+", "__import__('os')", "abs(1)", "'a'+'b'", "True",
    "2**101", "2**x", "x", "a" * 201, "1 if 1 else 2", "[1]", "1e200*1e200",
])
def test_safe_eval_errors(expr):
    c = _root("compute")
    with pytest.raises(c.ComputeError):
        c.safe_eval(expr)


def test_compute_error_is_valueerror():
    assert issubclass(_root("compute").ComputeError, ValueError)


CSV = "name,amount\na,10\nb,20.5\nc,\nd,xx\ne,4.5\n"


def test_csv_aggregate_ops():
    c = _root("compute")
    r = c.csv_aggregate(CSV, "amount")
    assert r["value"] == 35.0 and r["rows"] == 3 and r["op"] == "sum" and r["column"] == "amount"
    assert c.csv_aggregate(CSV, "amount", "max")["value"] == 20.5
    assert c.csv_aggregate(CSV, "amount", "MIN")["value"] == 4.5
    assert c.csv_aggregate(CSV, "amount", "count")["value"] == 3
    assert abs(c.csv_aggregate(CSV, "amount", "avg")["value"] - 35.0 / 3) < 1e-9
    assert c.csv_aggregate(CSV, "amount", "prosjek")["op"] == "prosjek"


def test_csv_aggregate_errors():
    c = _root("compute")
    cases = [("", "a"), ("a,b\n1,2\n", "z"), ("a,b\n1,2\n", ""), ("a,b\n1,2\n", "=a"),
             ("a,b\nx,y\n", "a"), ("a,b\n1,2\n", "a", "median"), ("a,b\n1,2\n", "a" * 81),
             ("a,b\n1,NaN\n", "b"), ("a,b\n1,Infinity\n", "b")]
    for args in cases:
        with pytest.raises(c.ComputeError):
            c.csv_aggregate(*args)
    with pytest.raises(c.ComputeError):
        c.csv_aggregate("a\n" + "1\n" * 10001, "a")


# ---------------- paths ----------------
def test_paths_in_roots(tmp_path, monkeypatch):
    p = _pkg("paths")
    root = tmp_path / "allowed"
    root.mkdir()
    monkeypatch.setattr(p, "_NT_ROOTS", (str(root),))
    inside = root / "sub" / "f.txt"
    assert p._nt_in_roots(str(inside)) == os.path.realpath(str(inside))
    assert p._nt_in_roots(str(root)) == os.path.realpath(str(root))
    assert p._nt_in_roots(str(tmp_path / "other")) is None
    assert p._nt_in_roots(str(tmp_path / "allowed_evil")) is None
    assert p._nt_in_roots(str(root / ".." / "x")) is None


def test_paths_in_roots_create(tmp_path, monkeypatch):
    p = _pkg("paths")
    root = tmp_path / "newroot"
    monkeypatch.setattr(p, "_NT_ROOTS", (str(root),))
    assert not root.exists()
    assert p._nt_in_roots(str(root / "a"), create=True) is not None
    assert root.is_dir()


def test_paths_tilde_expansion(tmp_path, monkeypatch):
    p = _pkg("paths")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(p, "_NT_ROOTS", ("~",))
    assert p._nt_in_roots("~/x") == os.path.realpath(str(tmp_path / "x"))


def test_nt_real_and_safe_path(tmp_path):
    p = _root("paths")
    assert p._nt_real(tmp_path) == os.path.realpath(str(tmp_path))
    assert p._ct_safe_path(str(tmp_path)) == os.path.realpath(str(tmp_path))
    assert p._ct_safe_path("/proc/1/environ") is None
    assert p._ct_safe_path("/sys") is None
    assert p._ct_safe_path("/dev/null") is None
    assert p._ct_safe_path("/proc") is None


def test_paths_static_defaults():
    p = _root("paths")
    assert p._FS_DENY == ("/proc", "/sys", "/dev", "/boot", "/run")
    assert "/tmp" in p._NT_ROOTS and "~" in p._NT_ROOTS
    assert len(set(p._NT_ROOTS)) == len(p._NT_ROOTS)


# ---------------- route_phase ----------------
def test_route_off(monkeypatch):
    r = _root("route_phase")
    monkeypatch.setenv("GAMA_ROUTE_PHASE", "0")
    assert r.route("PLAN") == (None, "off")


def test_route_phases(monkeypatch):
    r = _root("route_phase")
    monkeypatch.setenv("GAMA_ROUTE_PHASE", "1")
    monkeypatch.delenv("GAMA_LOCAL_EDIT", raising=False)
    assert r.route("verify") == (None, "no_llm")
    assert r.route("PLAN") == (r._CHEAP, "cheap")
    assert r.route("plan", fails=2) == (r._STRONG, "strong:T")
    assert r.route("PLAN", diff_lines=401)[1] == "strong:T"
    assert r.route("PLAN", files_touched=3)[1] == "strong:T"
    assert r.route("PLAN", empty_greps=2)[1] == "strong:T"
    assert r.route("PLAN", ctx_pct=60.1)[1] == "strong:T"
    assert r.route("PLAN", diff_lines=400, ctx_pct=60.0)[1] == "cheap"
    assert r.route("LOCATE", fails=9) == (r._MINI, "mini")
    assert r.route("REPAIR") == (r._CHEAP, "cheap")
    assert r.route("REPAIR", fails=3) == (r._STRONG, "strong:T")
    assert r.route("bogus") == (r._CHEAP, "default")
    assert r.route(None) == (r._CHEAP, "default")


def test_route_edit(monkeypatch):
    r = _root("route_phase")
    monkeypatch.setenv("GAMA_ROUTE_PHASE", "1")
    assert r.route("EDIT", local_ok=True) == (r._LOCAL, "local")
    assert r.route("EDIT", local_ok=False) == (r._CHEAP, "cheap")
    assert r.route("EDIT", local_ok=True, fails=2) == (r._STRONG, "strong:T")
    monkeypatch.setenv("GAMA_LOCAL_EDIT", "1")
    assert r.route("EDIT")[1] == "local"
    monkeypatch.setenv("GAMA_LOCAL_EDIT", "0")
    assert r.route("EDIT")[1] == "cheap"


def test_route_on_helper(monkeypatch):
    r = _root("route_phase")
    monkeypatch.setenv("GAMA_X_T", "yes")
    assert r._on("GAMA_X_T") is True
    monkeypatch.setenv("GAMA_X_T", "off")
    assert r._on("GAMA_X_T") is False
    monkeypatch.delenv("GAMA_X_T", raising=False)
    assert r._on("GAMA_X_T") is True


# ---------------- toolfix ----------------
def test_fix_call_basic_and_args_forms():
    t = _root("toolfix")
    assert t.fix_call({"name": "x", "args": {"a": 1}}) == {"name": "x", "args": {"a": 1}}
    assert t.fix_call({"tool": "x", "arguments": '{"a": 1}'}) == {"name": "x", "args": {"a": 1}}
    assert t.fix_call({"name": "x", "args": "not json"}) == {"name": "x", "args": {}}
    assert t.fix_call({"name": "x", "args": [1]}) == {"name": "x", "args": {}}
    assert t.fix_call({}) == {"name": "", "args": {}}


def test_fix_call_calculate_normalisation():
    t = _root("toolfix")
    r = t.fix_call({"name": "calculate", "args": {"expression": "20% of 50 plus 3,5"}})
    assert r["args"]["expression"] == "(20/100)*50 + 3.5"
    r = t.fix_call({"name": "calculate", "args": {"expression": "6 times 7 minus 2"}})
    assert r["args"]["expression"] == "6 * 7 - 2"
    r = t.fix_call({"name": "calculate", "args": {"expression": "10 divided by 2"}})
    assert r["args"]["expression"] == "10 / 2"
    assert t._norm_expr(" 5 puta 2 ") == "5 * 2"
    r = t.fix_call({"name": "calculate", "args": {"expression": 5}})
    assert r["args"]["expression"] == 5


def test_fix_call_arg_aliases():
    t = _root("toolfix")
    assert t.fix_call({"name": "bash", "args": {"command": "ls"}})["args"]["cmd"] == "ls"
    assert t.fix_call({"name": "run", "args": {"command": " ", "script": "pwd"}})["args"]["cmd"] == "pwd"
    assert t.fix_call({"name": "run", "args": {"cmd": "keep", "command": "no"}})["args"]["cmd"] == "keep"
    assert t.fix_call({"name": "fs_read", "args": {"filename": "a.txt"}})["args"]["path"] == "a.txt"
    assert t.fix_call({"name": "read_file", "args": {"file_path": "b"}})["args"]["path"] == "b"
    w = t.fix_call({"name": "fs_write", "args": {"file": "f", "text": "hi"}})["args"]
    assert w["path"] == "f" and w["content"] == "hi"
    assert t.fix_call({"name": "other", "args": {"command": "ls"}})["args"] == {"command": "ls"}


def test_fix_call_aliases_table(monkeypatch):
    t = _pkg("toolfix")
    assert t.ALIASES == {}
    monkeypatch.setitem(t.ALIASES, "old", "fs_read")
    assert t.fix_call({"name": "old", "args": {"file": "z"}}) == {
        "name": "fs_read", "args": {"file": "z", "path": "z"}}


def test_fix_calls():
    t = _root("toolfix")
    assert t.fix_calls(None) == []
    assert t.fix_calls([]) == []
    out = t.fix_calls([{"name": "a"}, {"tool": "b", "args": {}}])
    assert [c["name"] for c in out] == ["a", "b"]
