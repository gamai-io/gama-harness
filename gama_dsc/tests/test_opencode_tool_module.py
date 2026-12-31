"""Offline characterization tests for gama_opencode_tool and harness wrappers."""
import json
import os as _real_os
import re
import subprocess
import types

import pytest

import gama_opencode_tool as m
import gama_harness as g


def _ns(**kw):
    ns = types.SimpleNamespace(
        os=_real_os, json=json, _re=re,
        _opencode_exe=lambda: "/bin/oc",
        _opencode_safe_env=lambda: {"X": "1"},
        _opencode_parse_json_output=lambda out: m.opencode_parse_json_output(types.SimpleNamespace(json=json), out),
        _model_ok=lambda mdl: True,
        _cwd_effective=lambda: "/eff",
    )
    for k, v in kw.items():
        setattr(ns, k, v)
    return ns


class _R:
    def __init__(self, stdout="", stderr="", returncode=0):
        self.stdout, self.stderr, self.returncode = stdout, stderr, returncode


def _capture(monkeypatch, result=None, exc=None):
    calls = []

    def run(cmd, **kw):
        calls.append((cmd, kw))
        if exc:
            raise exc
        return result if result is not None else _R("")
    monkeypatch.setattr(subprocess, "run", run)
    return calls


# ---------- opencode_exe ----------
def test_exe_found_via_which(monkeypatch, tmp_path):
    f = tmp_path / "opencode"
    f.write_text("x")
    import shutil
    monkeypatch.setattr(shutil, "which", lambda n: str(f))
    assert m.opencode_exe(_ns()) == str(f)


def test_exe_falls_back_to_home(monkeypatch, tmp_path):
    import shutil
    monkeypatch.setattr(shutil, "which", lambda n: None)
    home = tmp_path / "h"
    (home / ".opencode" / "bin").mkdir(parents=True)
    exe = home / ".opencode" / "bin" / "opencode"
    exe.write_text("x")
    monkeypatch.setenv("HOME", str(home))
    assert m.opencode_exe(_ns()) == str(exe)


def test_exe_none_found_returns_empty(monkeypatch, tmp_path):
    import shutil
    monkeypatch.setattr(shutil, "which", lambda n: str(tmp_path / "nope"))
    fake = types.SimpleNamespace(os=types.SimpleNamespace(
        path=types.SimpleNamespace(isfile=lambda p: False, expanduser=_real_os.path.expanduser)))
    assert m.opencode_exe(fake) == ""


# ---------- safe env ----------
def test_safe_env_filters():
    env = {"PATH": "/bin", "GAMA_KEY": "a", "gama_x": "b", "MY_TOKEN": "t", "DB_PASSWORD": "p",
           "AWS_SECRET": "s", "SOME_CREDENTIAL": "c", "OPENCODE_API_KEY": "k",
           "OPENCODE_ZEN_KEY": "z", "OPENCODE_GO_KEY": "g", "HOME": "/h"}
    fake = types.SimpleNamespace(os=types.SimpleNamespace(environ=env))
    out = m.opencode_safe_env(fake)
    assert out == {"PATH": "/bin", "HOME": "/h", "OPENCODE_API_KEY": "k",
                   "OPENCODE_ZEN_KEY": "z", "OPENCODE_GO_KEY": "g"}
    assert "GAMA_KEY" in env  # original untouched


def test_safe_env_exception_returns_none():
    fake = types.SimpleNamespace(os=types.SimpleNamespace(environ=None))
    assert m.opencode_safe_env(fake) is None


# ---------- parse ----------
def _p(out):
    return m.opencode_parse_json_output(types.SimpleNamespace(json=json), out)


def test_parse_empty_and_none():
    exp = {"text": "", "session_id": "", "cost": None, "tokens": None, "errors": []}
    assert _p("") == exp
    assert _p(None) == exp


def test_parse_text_session_cost_tokens():
    out = "\n".join([
        "garbage", "",
        json.dumps({"type": "text", "sessionID": "S1", "part": {"text": "Hel"}}),
        json.dumps({"type": "text", "text": "lo "}),
        json.dumps({"type": "step_finish", "part": {"cost": 0.5, "tokens": {"in": 1}}}),
    ])
    r = _p(out)
    assert r["text"] == "Hello"
    assert r["session_id"] == "S1"
    assert r["cost"] == 0.5 and r["tokens"] == {"in": 1}


def test_parse_session_key_variants():
    assert _p(json.dumps({"type": "x", "session_id": "A"}))["session_id"] == "A"
    assert _p(json.dumps({"type": "x", "session": "B"}))["session_id"] == "B"
    assert _p(json.dumps({"type": "x", "part": {"sessionID": "C"}}))["session_id"] == "C"


def test_parse_errors_variants_and_truncation():
    out = "\n".join([
        json.dumps({"type": "error", "error": "boom"}),
        json.dumps({"type": "error", "message": "msg"}),
        json.dumps({"type": "error", "part": {"a": 1}}),
        json.dumps({"type": "error", "error": "e" * 500}),
    ])
    r = _p(out)
    assert r["errors"][0] == "boom" and r["errors"][1] == "msg"
    assert r["errors"][2] == "{'a': 1}"
    assert len(r["errors"][3]) == 300


def test_parse_skips_bad_lines():
    out = "{not json\n[1,2]\n" + json.dumps({"type": "text", "text": "ok"}) + "\n[1]"
    assert _p(out)["text"] == "ok"
    assert _p(json.dumps({"type": "text", "part": "str", "text": "t"}))["text"] == "t"


def test_parse_step_finish_zero_cost_kept():
    r = _p(json.dumps({"type": "step_finish", "part": {"cost": 0, "tokens": 0}}))
    assert r["cost"] == 0 and r["tokens"] == 0


# ---------- free tool ----------
def test_free_not_installed(monkeypatch):
    calls = _capture(monkeypatch)
    r = m.tool_opencode_free(_ns(_opencode_exe=lambda: ""), "hi")
    assert r == {"ok": False, "err": "opencode CLI is not installed"} and not calls


def test_free_empty_prompt(monkeypatch):
    calls = _capture(monkeypatch)
    assert m.tool_opencode_free(_ns(), "  ") == {"ok": False, "err": "treba q"}
    assert m.tool_opencode_free(_ns(), None)["err"] == "treba q" and not calls


@pytest.mark.parametrize("inp,exp", [
    ("mimo-v2.6-flash-free", "opencode/mimo-v2.6-flash-free"),
    ("foo", "opencode/foo-free"),
    ("prov/bar", "prov/bar-free"),
    ("prov/bar-free", "prov/bar-free"),
    ("", "opencode/mimo-v2.6-flash-free"),
    (None, "opencode/mimo-v2.6-flash-free"),
])
def test_free_model_normalization(monkeypatch, inp, exp):
    calls = _capture(monkeypatch, _R(json.dumps({"type": "text", "text": "A"})))
    r = m.tool_opencode_free(_ns(), "q", model=inp)
    cmd, kw = calls[0]
    assert cmd == ["/bin/oc", "run", "--format", "json", "-m", exp]
    assert r["model"] == exp


def test_free_success_shape_and_kwargs(monkeypatch):
    out = "\x1b[31m" + json.dumps({"type": "text", "sessionID": "S", "text": "Hi"}) + "\x1b[0m\n" + \
        json.dumps({"type": "step_finish", "part": {"cost": 0}})
    calls = _capture(monkeypatch, _R(out, "warn"))
    r = m.tool_opencode_free(_ns(), " q ", timeout=7)
    cmd, kw = calls[0]
    assert kw["input"] == "q" and kw["timeout"] == 7 and kw["start_new_session"] is True
    assert kw["cwd"] == _real_os.path.expanduser("~") and kw["env"] == {"X": "1"}
    assert kw["capture_output"] and kw["text"]
    assert r == {"ok": True, "engine": "opencode-free", "model": "opencode/mimo-v2.6-flash-free",
                 "out": "Hi", "say": "Hi", "session_id": "S", "cost": 0, "err": "warn"}


def test_free_plain_text_fallback_filters_lines(monkeypatch):
    out = "> header\nreal line\n{\"type\": \"x\"}\n\nsecond"
    _capture(monkeypatch, _R(out))
    r = m.tool_opencode_free(_ns(), "q")
    assert r["ok"] and r["out"] == "real line\nsecond"


def test_free_nonzero_rc_and_empty(monkeypatch):
    _capture(monkeypatch, _R("", "e" * 900, 1))
    r = m.tool_opencode_free(_ns(), "q")
    assert r["ok"] is False and r["out"] == "" and len(r["err"]) == 400
    _capture(monkeypatch, _R(json.dumps({"type": "text", "text": "x"}), "", 2))
    assert m.tool_opencode_free(_ns(), "q")["ok"] is False


def test_free_truncation(monkeypatch):
    _capture(monkeypatch, _R(json.dumps({"type": "text", "text": "a" * 5000 + "Z"})))
    r = m.tool_opencode_free(_ns(), "q")
    assert len(r["out"]) == 4000 and r["out"].endswith("Z") and len(r["say"]) == 4000


def test_free_timeout_and_exception(monkeypatch):
    _capture(monkeypatch, exc=subprocess.TimeoutExpired("x", 3))
    assert m.tool_opencode_free(_ns(), "q", timeout=3) == {"ok": False, "err": "opencode-free timeout after 3s"}
    _capture(monkeypatch, exc=OSError("bad"))
    assert m.tool_opencode_free(_ns(), "q") == {"ok": False, "err": "opencode-free: bad"}


# ---------- main tool ----------
def test_main_not_installed():
    r = m.tool_opencode(_ns(_opencode_exe=lambda: ""), "p")
    assert r == {"ok": False, "engine": "opencode", "err": "opencode CLI is not installed"}


def test_main_model_blocked(monkeypatch):
    calls = _capture(monkeypatch)
    r = m.tool_opencode(_ns(_model_ok=lambda x: False), "p", model="--evil")
    assert r == {"ok": False, "err": "ARG_INJECTION_BLOCK: nedozvoljen model"} and not calls


def test_main_default_argv_and_cwd(monkeypatch):
    calls = _capture(monkeypatch, _R("plain out", "", 0))
    r = m.tool_opencode(_ns(), 123)
    cmd, kw = calls[0]
    assert cmd == ["/bin/oc", "run", "--format", "json"]
    assert kw["input"] == "123" and kw["timeout"] == 300 and kw["start_new_session"] is True
    assert kw["env"] == {"X": "1"}
    # live harness _cwd_effective is honored
    assert kw["cwd"] == "/eff"
    assert r == {"ok": True, "engine": "opencode", "out": "plain out", "say": "plain out",
                 "session_id": "", "cost": None, "tokens": None, "rc": 0, "err": ""}


def test_main_all_flags_order(monkeypatch):
    calls = _capture(monkeypatch, _R("x"))
    m.tool_opencode(_ns(), "p", model="a/b", agent="ag", session="s1", fork=True, worktree="wt", archived=True)
    assert calls[0][0] == ["/bin/oc", "run", "--format", "json", "--model", "a/b", "--agent", "ag",
                           "--session", "s1", "--fork", "--worktree", "wt", "--archived"]


def test_main_worktree_true_has_no_value(monkeypatch):
    calls = _capture(monkeypatch, _R("x"))
    m.tool_opencode(_ns(), "p", worktree=True)
    assert calls[0][0][-1] == "--worktree" and calls[0][0].count("--worktree") == 1


@pytest.mark.parametrize("t,exp", [(0, 300), (None, 300), (1, 5), (9999, 600), ("45", 45)])
def test_main_timeout_clamp(monkeypatch, t, exp):
    calls = _capture(monkeypatch, _R("x"))
    m.tool_opencode(_ns(), "p", timeout=t)
    assert calls[0][1]["timeout"] == exp


def test_main_parsed_result_and_truncation(monkeypatch):
    out = json.dumps({"type": "text", "sessionID": "S", "text": "b" * 9000 + "E"}) + "\n" + \
        json.dumps({"type": "step_finish", "part": {"cost": 1.5, "tokens": {"t": 2}}})
    _capture(monkeypatch, _R(out, "x" * 600, 0))
    r = m.tool_opencode(_ns(), "p")
    assert r["session_id"] == "S" and r["cost"] == 1.5 and r["tokens"] == {"t": 2}
    assert len(r["out"]) == 8000 and r["out"].endswith("E") and len(r["say"]) == 4000
    assert len(r["err"]) == 400


def test_main_nonzero_rc_and_empty(monkeypatch):
    _capture(monkeypatch, _R("some", "bad", 3))
    r = m.tool_opencode(_ns(), "p")
    assert r["ok"] is False and r["rc"] == 3 and r["out"] == "some"
    _capture(monkeypatch, _R("", "", 0))
    assert m.tool_opencode(_ns(), "p")["ok"] is False


def test_main_timeout_and_exception(monkeypatch):
    _capture(monkeypatch, exc=subprocess.TimeoutExpired("x", 1))
    assert m.tool_opencode(_ns(), "p", timeout=42) == {"ok": False, "err": "opencode timeout after 42s"}
    _capture(monkeypatch, exc=subprocess.TimeoutExpired("x", 1))
    assert m.tool_opencode(_ns(), "p", timeout=None)["err"] == "opencode timeout after 300s"
    _capture(monkeypatch, exc=RuntimeError("kaboom"))
    assert m.tool_opencode(_ns(), "p") == {"ok": False, "err": "opencode: kaboom"}


def test_main_cwd_effective_module_global_seam(monkeypatch):
    calls = _capture(monkeypatch, _R("x"))
    monkeypatch.setattr(m, "_cwd_effective", lambda: "/eff", raising=False)
    m.tool_opencode(_ns(_cwd_effective=lambda: "/harness"), "p")
    assert calls[0][1]["cwd"] == "/harness"


def test_main_live_seams_resolved_at_call_time(monkeypatch):
    calls = _capture(monkeypatch, _R("x"))
    h = _ns()
    m.tool_opencode(h, "p")
    h._opencode_exe = lambda: "/other/oc"
    h._opencode_safe_env = lambda: {"Y": "2"}
    m.tool_opencode(h, "p")
    assert calls[1][0][0] == "/other/oc" and calls[1][1]["env"] == {"Y": "2"}


# ---------- wrappers ----------
def test_wrapper_exe_env_parse(monkeypatch):
    seen = {}

    def exe_core(h):
        seen["h"] = h
        return "E"
    monkeypatch.setattr(g, "_opencode_exe_core", exe_core)
    assert g._opencode_exe() == "E" and seen["h"] is g
    monkeypatch.setattr(g, "_opencode_safe_env_core", lambda h: ("env", h))
    assert g._opencode_safe_env() == ("env", g)
    monkeypatch.setattr(g, "_opencode_parse_json_output_core", lambda h, out: (h, out))
    assert g._opencode_parse_json_output("o") == (g, "o")


def test_wrapper_free_forwards_kwargs(monkeypatch):
    got = {}

    def core(h, q, **kw):
        got.update(h=h, q=q, kw=kw)
        return "R"
    monkeypatch.setattr(g, "tool_opencode_free_core", core)
    assert g.tool_opencode_free("q", model="mm", timeout=5) == "R"
    assert got == {"h": g, "q": "q", "kw": {"model": "mm", "timeout": 5}}
    g.tool_opencode_free("q2")
    assert got["kw"] == {"model": "mimo-v2.6-flash-free", "timeout": 90}


def test_wrapper_main_forwards_kwargs(monkeypatch):
    got = {}

    def core(h, p, **kw):
        got.update(h=h, p=p, kw=kw)
        return "R"
    monkeypatch.setattr(g, "tool_opencode_core", core)
    assert g.tool_opencode("p", model="m", timeout=9, agent="a", session="s", fork=True,
                           worktree="w", archived=True) == "R"
    assert got["kw"] == {"model": "m", "timeout": 9, "agent": "a", "session": "s", "fork": True,
                         "worktree": "w", "archived": True}
    g.tool_opencode("p")
    assert got["kw"] == {"model": "", "timeout": 300, "agent": "", "session": "", "fork": False,
                         "worktree": "", "archived": False}


def test_wrapper_end_to_end_live_harness(monkeypatch):
    calls = _capture(monkeypatch, _R(json.dumps({"type": "text", "text": "yo"})))
    monkeypatch.setattr(g, "_opencode_exe", lambda: "/bin/oc")
    monkeypatch.setattr(g, "_model_ok", lambda x: True)
    r = g.tool_opencode("hi")
    assert r["ok"] and r["out"] == "yo" and calls[0][0][0] == "/bin/oc"
