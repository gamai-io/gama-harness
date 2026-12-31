"""Offline characterization tests for gama_auto_diag.auto_diag and harness wrapper g._auto_diag."""
import json as _json
import os as _os
import subprocess as _subprocess
import sys
import types

import pytest

import gama_auto_diag as mod
import gama_harness as g

TOOLS = ("write_file", "edit_file")


class _OS:
    """os proxy: real os with swappable environ."""

    def __init__(self, env):
        self.environ = env
        self.path = _os.path


def _ok_run(cmd, **kw):
    return types.SimpleNamespace(returncode=0, stdout="", stderr="")


def _ns(env=None, tools=TOOLS, run=None):
    logs = []
    calls = []
    inner = run or _ok_run

    def _run(cmd, **kw):
        calls.append((cmd, kw))
        return inner(cmd, **kw)

    ns = types.SimpleNamespace(
        _AUTO_DIAG_TOOLS=tools,
        json=_json,
        log=lambda msg, lvl="info": logs.append((msg, lvl)),
        os=_OS(dict(env or {})),
        subprocess=types.SimpleNamespace(run=_run),
    )
    ns.logs, ns.calls = logs, calls
    return ns


def _f(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return str(p)


# ---------- gating ----------
@pytest.mark.parametrize("val", ["0", "false", "OFF", " no ", "No"])
def test_disabled_env_returns_res_untouched(tmp_path, val):
    p = _f(tmp_path, "a.py", "x=1")
    res = {"ok": True}
    out = mod.auto_diag(_ns({"GAMA_AUTO_DIAG": val}), "write_file", {"path": p}, res)
    assert out is res and "diag" not in res


@pytest.mark.parametrize("res", [None, "str", [], {"ok": False}, {"ok": "yes"}, {}, 5])
def test_non_ok_results_passthrough(tmp_path, res):
    p = _f(tmp_path, "a.py", "x=1")
    assert mod.auto_diag(_ns(), "write_file", {"path": p}, res) is res
    if isinstance(res, dict):
        assert "diag" not in res


def test_tool_not_in_list_and_empty_list(tmp_path):
    p = _f(tmp_path, "a.py", "x=1")
    r1 = {"ok": True}
    assert mod.auto_diag(_ns(), "read_file", {"path": p}, r1) is r1 and "diag" not in r1
    r2 = {"ok": True}
    mod.auto_diag(_ns(tools=()), "write_file", {"path": p}, r2)
    assert "diag" not in r2


@pytest.mark.parametrize("tools", [["write_file"], {"write_file"}, "write_file", ("write_file",)])
def test_tools_variants(tmp_path, tools):
    p = _f(tmp_path, "a.py", "x=1")
    r = {"ok": True}
    mod.auto_diag(_ns(tools=tools), "write_file", {"path": p}, r)
    assert r["diag"] == {"ok": True, "errors": []}


def test_name_coerced_to_str(tmp_path):
    p = _f(tmp_path, "a.py", "x=1")
    r = {"ok": True}
    mod.auto_diag(_ns(tools=("None",)), None, {"path": p}, r)
    assert r["diag"]["ok"] is True


@pytest.mark.parametrize("args", [None, {}, {"path": ""}, {"path": "/nonexistent/x.py"}])
def test_bad_args_passthrough(args):
    r = {"ok": True}
    out = mod.auto_diag(_ns(), "write_file", args, r)
    assert out is r and "diag" not in r


def test_str_args_caught_and_logged():
    r = {"ok": True}
    ns = _ns()
    out = mod.auto_diag(ns, "write_file", "str", r)
    assert out is r and "diag" not in r
    assert ns.logs and ns.logs[0][0].startswith("AUTO_DIAG_V1 skip:") and ns.logs[0][1] == "warn"


def test_directory_path_skipped(tmp_path):
    r = {"ok": True}
    mod.auto_diag(_ns(), "write_file", {"path": str(tmp_path)}, r)
    assert "diag" not in r


def test_file_key_fallback(tmp_path):
    p = _f(tmp_path, "a.py", "x=")
    r = {"ok": True}
    mod.auto_diag(_ns(), "write_file", {"file": p}, r)
    assert r["diag"]["ok"] is False


def test_path_preferred_over_file(tmp_path):
    good = _f(tmp_path, "g.py", "x=1")
    bad = _f(tmp_path, "b.py", "x=")
    r = {"ok": True}
    mod.auto_diag(_ns(), "write_file", {"path": good, "file": bad}, r)
    assert r["diag"]["ok"] is True


def test_oversize_file_skipped(tmp_path):
    p = _f(tmp_path, "big.py", "x=\n" + "#" * (512 * 1024))
    r = {"ok": True}
    mod.auto_diag(_ns(), "write_file", {"path": p}, r)
    assert "diag" not in r


def test_unknown_extension_ok_diag(tmp_path):
    p = _f(tmp_path, "a.txt", "whatever")
    r = {"ok": True}
    mod.auto_diag(_ns(), "write_file", {"path": p}, r)
    assert r["diag"] == {"ok": True, "errors": []}


def test_setdefault_keeps_existing_diag(tmp_path):
    p = _f(tmp_path, "a.txt", "w")
    r = {"ok": True, "diag": {"custom": 1}}
    mod.auto_diag(_ns(), "write_file", {"path": p}, r)
    assert r["diag"] == {"custom": 1}


# ---------- python ----------
def test_python_ok(tmp_path):
    p = _f(tmp_path, "a.PY", "x = 1\n")
    r = {"ok": True}
    ns = _ns()
    assert mod.auto_diag(ns, "edit_file", {"path": p}, r) is r
    assert r["diag"] == {"ok": True, "errors": []}
    assert ns.logs == [] and ns.calls == []


def test_python_syntax_error(tmp_path):
    p = _f(tmp_path, "a.py", "x = 1\ndef f(:\n")
    r = {"ok": True}
    ns = _ns()
    mod.auto_diag(ns, "write_file", {"path": p}, r)
    d = r["diag"]
    assert d["ok"] is False and len(d["errors"]) == 1
    e = d["errors"][0]
    assert e["severity"] == "error" and e["source"] == "py_compile" and e["file"] == p
    assert e["line"] == 2 and e["message"].startswith("SyntaxError: ")
    assert "syntax error" in d["hint"]
    assert ns.logs[0][1] == "warn"
    assert ns.logs[0][0].startswith("AUTO_DIAG_V1: a.py -> SyntaxError")
    assert ns.calls == []  # in-process compile, no subprocess


def test_python_indentation_error_name(tmp_path):
    p = _f(tmp_path, "a.py", "if x:\npass\n")
    r = {"ok": True}
    mod.auto_diag(_ns(), "write_file", {"path": p}, r)
    assert r["diag"]["errors"][0]["message"].startswith("IndentationError: ")


def test_python_null_bytes_reports_error(tmp_path):
    p = tmp_path / "n.py"
    p.write_bytes(b"x = 1\x00\n")
    r = {"ok": True}
    mod.auto_diag(_ns(), "write_file", {"path": str(p)}, r)
    assert r["diag"]["ok"] is False
    assert r["diag"]["errors"][0]["source"] == "py_compile"


def test_python_invalid_utf8_replaced_still_compiles(tmp_path):
    p = tmp_path / "u.py"
    p.write_bytes(b"x = '\xff'\n")
    r = {"ok": True}
    mod.auto_diag(_ns(), "write_file", {"path": str(p)}, r)
    assert r["diag"]["ok"] is True


# ---------- json ----------
def test_json_ok(tmp_path):
    p = _f(tmp_path, "a.json", '{"a": [1,2]}')
    r = {"ok": True}
    mod.auto_diag(_ns(), "write_file", {"path": p}, r)
    assert r["diag"] == {"ok": True, "errors": []}


def test_json_error_has_line(tmp_path):
    p = _f(tmp_path, "a.json", '{\n"a": 1,\n"b": }\n')
    r = {"ok": True}
    ns = _ns()
    mod.auto_diag(ns, "write_file", {"path": p}, r)
    e = r["diag"]["errors"][0]
    assert e["source"] == "json" and e["line"] == 3 and e["file"] == p
    assert len(e["message"]) <= 300
    assert ns.logs[0][1] == "warn" and "a.json" in ns.logs[0][0]


def test_json_empty_file_error(tmp_path):
    p = _f(tmp_path, "e.json", "")
    r = {"ok": True}
    mod.auto_diag(_ns(), "write_file", {"path": p}, r)
    assert r["diag"]["ok"] is False


def test_json_uses_harness_json_module(tmp_path):
    p = _f(tmp_path, "a.json", "{")

    class FakeJson:
        def load(self, f):
            raise RuntimeError("boom " + "x" * 500)

    ns = _ns()
    ns.json = FakeJson()
    r = {"ok": True}
    mod.auto_diag(ns, "write_file", {"path": p}, r)
    e = r["diag"]["errors"][0]
    assert e["line"] is None and len(e["message"]) == 300 and e["message"].startswith("boom")


# ---------- ts/js via subprocess ----------
@pytest.mark.parametrize("ext", [".ts", ".tsx", ".js", ".TS"])
def test_ts_disabled_by_default(tmp_path, ext):
    p = _f(tmp_path, "a" + ext, "let x")
    r = {"ok": True}
    ns = _ns()
    mod.auto_diag(ns, "write_file", {"path": p}, r)
    assert r["diag"] == {"ok": True, "errors": []} and ns.calls == []


@pytest.mark.parametrize("flag", ["1", "true", "ON", " Yes "])
def test_ts_enabled_command_construction(tmp_path, monkeypatch, flag):
    monkeypatch.setattr("shutil.which", lambda n: "/usr/bin/npx")
    p = _f(tmp_path, "a.ts", "let x")
    ns = _ns({"GAMA_AUTO_DIAG_TS": flag})
    r = {"ok": True}
    mod.auto_diag(ns, "write_file", {"path": p}, r)
    cmd, kw = ns.calls[0]
    assert cmd == ["npx", "--no-install", "tsc", "--noEmit", "--pretty", "false", p]
    assert kw == {"capture_output": True, "text": True, "timeout": 25}
    assert r["diag"] == {"ok": True, "errors": []}


def test_ts_flag_other_value_off(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda n: "/usr/bin/npx")
    p = _f(tmp_path, "a.ts", "x")
    ns = _ns({"GAMA_AUTO_DIAG_TS": "maybe"})
    mod.auto_diag(ns, "write_file", {"path": p}, {"ok": True})
    assert ns.calls == []


def test_ts_no_npx_skips(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda n: None)
    p = _f(tmp_path, "a.js", "x")
    ns = _ns({"GAMA_AUTO_DIAG_TS": "1"})
    r = {"ok": True}
    mod.auto_diag(ns, "write_file", {"path": p}, r)
    assert ns.calls == [] and r["diag"]["ok"] is True


def test_ts_failure_collects_max_five_nonblank_lines(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda n: "/x/npx")
    p = _f(tmp_path, "a.ts", "x")
    out = "\n".join(["  e%d  " % i for i in range(10)])
    ns = _ns({"GAMA_AUTO_DIAG_TS": "1"},
             run=lambda c, **k: types.SimpleNamespace(returncode=2, stdout=out, stderr="err"))
    r = {"ok": True}
    mod.auto_diag(ns, "write_file", {"path": p}, r)
    errs = r["diag"]["errors"]
    assert r["diag"]["ok"] is False
    assert [e["message"] for e in errs[:3]] == ["e0", "e1", "e2"]
    assert len(errs) == 5 and all(e["source"] == "tsc" for e in errs)
    assert "line" not in errs[0]
    assert ns.logs[0][0] == "AUTO_DIAG_V1: a.ts -> e0"


def test_ts_failure_none_outputs_and_blank_lines(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda n: "/x/npx")
    p = _f(tmp_path, "a.tsx", "x")
    ns = _ns({"GAMA_AUTO_DIAG_TS": "1"},
             run=lambda c, **k: types.SimpleNamespace(returncode=1, stdout=None, stderr="\n  \nonly\n"))
    r = {"ok": True}
    mod.auto_diag(ns, "write_file", {"path": p}, r)
    assert [e["message"] for e in r["diag"]["errors"]] == ["only"]
    ns2 = _ns({"GAMA_AUTO_DIAG_TS": "1"},
              run=lambda c, **k: types.SimpleNamespace(returncode=1, stdout="", stderr=None))
    r2 = {"ok": True}
    mod.auto_diag(ns2, "write_file", {"path": p}, r2)
    assert r2["diag"] == {"ok": True, "errors": []}


def test_ts_long_line_truncated(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda n: "/x/npx")
    p = _f(tmp_path, "a.ts", "x")
    ns = _ns({"GAMA_AUTO_DIAG_TS": "1"},
             run=lambda c, **k: types.SimpleNamespace(returncode=1, stdout="y" * 999, stderr=""))
    r = {"ok": True}
    mod.auto_diag(ns, "write_file", {"path": p}, r)
    assert len(r["diag"]["errors"][0]["message"]) == 300


@pytest.mark.parametrize("exc", [
    _subprocess.TimeoutExpired(["npx"], 25),
    FileNotFoundError("npx"),
    RuntimeError("weird " + "z" * 300),
    OSError("perm"),
])
def test_ts_subprocess_exceptions_swallowed(tmp_path, monkeypatch, exc):
    monkeypatch.setattr("shutil.which", lambda n: "/x/npx")
    p = _f(tmp_path, "a.js", "x")

    def boom(c, **k):
        raise exc

    ns = _ns({"GAMA_AUTO_DIAG_TS": "1"}, run=boom)
    r = {"ok": True}
    out = mod.auto_diag(ns, "write_file", {"path": p}, r)
    assert out is r and "diag" not in r
    msg, lvl = ns.logs[-1]
    prefix = "AUTO_DIAG_V1 skip: "
    assert msg.startswith(prefix) and lvl == "warn" and len(msg) <= len(prefix) + 100


# ---------- outer exception handling ----------
def test_missing_harness_attr_not_swallowed():
    with pytest.raises(AttributeError):
        mod.auto_diag(types.SimpleNamespace(), "x", {}, {})


def test_environ_failure_is_logged_and_res_returned():
    ns = _ns()

    class BadEnv:
        def get(self, *a):
            raise RuntimeError("env broke")

    ns.os.environ = BadEnv()
    r = {"ok": True}
    assert mod.auto_diag(ns, "write_file", {}, r) is r
    assert ns.logs == [("AUTO_DIAG_V1 skip: env broke", "warn")]


def test_error_log_message_truncated_to_120(tmp_path):
    p = _f(tmp_path, "a.json", "{")

    class FJ:
        def load(self, f):
            raise ValueError("m" * 400)

    ns = _ns()
    ns.json = FJ()
    mod.auto_diag(ns, "write_file", {"path": p}, {"ok": True})
    assert ns.logs[0][0] == "AUTO_DIAG_V1: a.json -> " + "m" * 120


# ---------- real harness wrapper ----------
def test_wrapper_forwards_harness_module(monkeypatch):
    seen = []

    def fake(h, name, args, res):
        seen.append((h, name, args, res))
        return "RET"

    monkeypatch.setattr(g, "_auto_diag_core", fake)
    a, r = {"path": "p"}, {"ok": True}
    assert g._auto_diag("write_file", a, r) == "RET"
    assert seen == [(sys.modules[g.__name__], "write_file", a, r)]


def test_wrapper_real_end_to_end(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_AUTO_DIAG", raising=False)
    p = _f(tmp_path, "a.json", "{")
    monkeypatch.setattr(g, "log", lambda *a, **k: None)
    r = {"ok": True}
    names = tuple(g._AUTO_DIAG_TOOLS)
    if not names:
        pytest.skip("no tools configured")
    out = g._auto_diag(names[0], {"path": p}, r)
    assert out is r and r["diag"]["ok"] is False
