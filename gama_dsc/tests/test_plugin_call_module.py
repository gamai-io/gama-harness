# -*- coding: utf-8 -*-
"""Characterization tests for extracted gama_plugin_call (offline, fake harness)."""
import json
import os
import subprocess
import sys
import threading
import time
import types

import pytest

import gama_harness as g
import gama_plugin_call as pcm


class Var:
    def __init__(self, v=""):
        self.v = v

    def get(self):
        return self.v


def make_h(tmp_path, spec=None, full="p__tool", run=None, sandbox=False, bwrap=None,
           validate=None, budget=None, resolve=None, max_out=1000, no_limit=False):
    calls = {"run": [], "log": [], "reload": 0, "bwrap": [], "budget": [], "validate": []}
    tools = {full: spec} if spec is not None else {}

    def _run(cmd, cwd, env, stdin, tmo):
        calls["run"].append((cmd, cwd, env, stdin, tmo))
        if callable(run):
            return run(cmd, cwd, env, stdin, tmo)
        return run if run is not None else (0, "{}", "")

    def _budget(msgs, model=None, sid=None, max_out=0):
        calls["budget"].append((msgs, model, sid, max_out))
        if isinstance(budget, Exception):
            raise budget
        return budget

    def _validate(schema, a):
        calls["validate"].append((schema, dict(a)))
        return validate

    def _bw(cmd, cwd, pdir, net=False, fs_roots=None, extra_env=None):
        calls["bwrap"].append((cmd, cwd, pdir, net, fs_roots, extra_env))
        if isinstance(bwrap, Exception):
            raise bwrap
        return bwrap

    def _reload():
        calls["reload"] += 1

    def _resolve(pdir, cmd):
        return resolve(pdir, cmd) if callable(resolve) else (cmd if resolve is None else resolve)

    h = types.SimpleNamespace(
        PLUGIN_DIR=str(tmp_path / "plugins"),
        PLUGIN_TOOLS=tools,
        _CUR_SID_V=Var("sid1"),
        _PLUGIN_LOCK=threading.RLock(),
        _PLUGIN_MAX_OUT=max_out,
        _budget_precheck=_budget,
        _no_limit=lambda: no_limit,
        _plugin_bwrap_cmd=_bw,
        _plugin_log=lambda *a, **k: calls["log"].append(a),
        _plugin_maybe_reload=_reload,
        _plugin_resolve_cmd=_resolve,
        _plugin_run_killpg=_run,
        _plugin_sandbox_on=lambda: sandbox,
        _plugin_validate_args=_validate,
        json=json, os=os, subprocess=subprocess, time=time,
    )
    return h, calls


@pytest.fixture(autouse=True)
def fake_perm(monkeypatch):
    """No active profile -> permission profile logic inert."""
    pp = types.ModuleType("gama_permission_profiles")
    pp.get_active_profile = lambda: None
    pm = types.ModuleType("gama_permission_modes")
    pm.current_profile = lambda sid: None
    monkeypatch.setitem(sys.modules, "gama_permission_profiles", pp)
    monkeypatch.setitem(sys.modules, "gama_permission_modes", pm)
    return pp, pm


def S(**kw):
    d = {"plugin": "p", "tool": "tool", "command": ["echo", "x"]}
    d.update(kw)
    return d


def test_unknown_tool_and_reload(tmp_path):
    h, c = make_h(tmp_path, spec=None)
    r = pcm.plugin_call(h, "nope", {})
    assert r == {"ok": False, "err": "unknown plugin tool 'nope'"}
    assert c["reload"] == 1 and c["run"] == []


def test_success_dict(tmp_path):
    h, c = make_h(tmp_path, S(side_effect="read"), run=(0, ' {"a": 1} \n', ""))
    r = pcm.plugin_call(h, "p__tool", {"x": 1})
    assert r["ok"] is True and r["a"] == 1
    assert r["plugin"] == "p" and r["tool"] == "tool" and r["side_effect"] == "read"
    assert r["sandboxed"] is False and isinstance(r["ms"], int)
    cmd, cwd, env, stdin, tmo = c["run"][0]
    assert cmd == ["echo", "x"] and cwd == "/tmp/plugin-p" and tmo == 20.0
    assert json.loads(stdin) == {"x": 1}
    assert env["HOME"] == "/tmp" and "PATH" in env
    assert c["budget"][0][2] == "sid1" and c["budget"][0][3] == 512


def test_success_non_dict_and_empty(tmp_path):
    h, _ = make_h(tmp_path, S(), run=(0, "[1,2]", ""))
    r = pcm.plugin_call(h, "p__tool", None)
    assert r["ok"] is True and r["result"] == [1, 2]
    h, _ = make_h(tmp_path, S(), run=(0, "", ""))
    assert pcm.plugin_call(h, "p__tool", {})["ok"] is True
    h, _ = make_h(tmp_path, S(), run=(0, '{"ok": false, "e": 1}', ""))
    assert pcm.plugin_call(h, "p__tool", {})["ok"] is False


def test_budget_deny_and_exception(tmp_path):
    h, c = make_h(tmp_path, S(), budget={"ok": False, "err": "budget"})
    r = pcm.plugin_call(h, "p__tool", {})
    assert r["ok"] is False and r["err"] == "budget"
    assert r["plugin"] == "p" and r["tool"] == "p__tool" and c["run"] == []
    h, c = make_h(tmp_path, S(), budget=RuntimeError("x"), run=(0, "{}", ""))
    assert pcm.plugin_call(h, "p__tool", {})["ok"] is True


def test_gate_side_effect_and_name(tmp_path):
    h, c = make_h(tmp_path, S(side_effect="write"))
    r = pcm.plugin_call(h, "p__tool", {})
    assert r["gated"] is True and r["name_gate"] is False and c["run"] == []
    assert c["log"]
    h, c = make_h(tmp_path, S(tool="Shell"), full="p__Shell")
    r = pcm.plugin_call(h, "p__Shell", {})
    assert r["gated"] is True and r["name_gate"] is True and "run/shell" in r["err"]
    # confirm passes and is stripped from stdin
    h, c = make_h(tmp_path, S(side_effect="destructive"), run=(0, "{}", ""))
    assert pcm.plugin_call(h, "p__tool", {"confirm": True, "k": 1})["ok"] is True
    assert json.loads(c["run"][0][3]) == {"k": 1}
    # no_limit bypasses
    h, c = make_h(tmp_path, S(side_effect="send"), run=(0, "{}", ""), no_limit=True)
    assert pcm.plugin_call(h, "p__tool", {})["ok"] is True


def test_validate_error(tmp_path):
    h, c = make_h(tmp_path, S(schema={"type": "object"}), validate="missing y")
    r = pcm.plugin_call(h, "p__tool", {"x": 1})
    assert r == {"ok": False, "plugin": "p", "err": "argumenti: missing y"}
    assert c["validate"][0] == ({"type": "object"}, {"x": 1}) and c["run"] == []


def test_resolve_cmd_empty(tmp_path):
    h, c = make_h(tmp_path, S(), resolve=[])
    r = pcm.plugin_call(h, "p__tool", {})
    assert r["ok"] is False and "has no command" in r["err"]
    h, c = make_h(tmp_path, S(command=["a"]), resolve=lambda pdir, cmd: ["/r/" + cmd[0]],
                  run=(0, "{}", ""))
    pcm.plugin_call(h, "p__tool", {})
    assert c["run"][0][0] == ["/r/a"]


def test_timeout_custom(tmp_path):
    def run(*a):
        raise subprocess.TimeoutExpired("x", 3)
    h, c = make_h(tmp_path, S(timeout_s=3), run=run)
    r = pcm.plugin_call(h, "p__tool", {})
    assert r["timeout"] is True and r["timeout_s"] == 3.0 and "timeout (3.0s)" in r["err"]
    assert c["log"][-1][1] == "warning"


def test_generic_error_and_not_found(tmp_path):
    def boom(*a):
        raise ValueError("bad")
    h, _ = make_h(tmp_path, S(), run=boom)
    r = pcm.plugin_call(h, "p__tool", {})
    assert r["ok"] is False and "error: bad" in r["err"]

    def nf(*a):
        raise FileNotFoundError()
    h, _ = make_h(tmp_path, S(), run=nf)
    r = pcm.plugin_call(h, "p__tool", {})
    assert "command not found (echo)" in r["err"]


def test_nonzero_rc_and_bad_json_and_truncate(tmp_path):
    h, _ = make_h(tmp_path, S(), run=(3, "", "stderr msg"))
    r = pcm.plugin_call(h, "p__tool", {})
    assert r["rc"] == 3 and "izlaz 3: stderr msg" in r["err"]
    h, _ = make_h(tmp_path, S(), run=(1, "notjson", ""))
    r = pcm.plugin_call(h, "p__tool", {})
    assert r["err"] == "plugin did not return JSON" and r["stdout_head"] == "notjson" and r["rc"] == 1
    # truncation to _PLUGIN_MAX_OUT breaks JSON
    h, _ = make_h(tmp_path, S(), run=(0, '{"k": "' + "a" * 100 + '"}', ""), max_out=10)
    r = pcm.plugin_call(h, "p__tool", {})
    assert r["ok"] is False and len(r["stdout_head"]) == 10


def test_sandbox_bwrap_used(tmp_path):
    h, c = make_h(tmp_path, S(permissions={"net": True, "fs_roots": ["/a"]}), sandbox=True,
                  bwrap=["bwrap", "echo"], run=(0, "{}", ""))
    r = pcm.plugin_call(h, "p__tool", {})
    assert r["sandboxed"] is True and c["run"][0][0] == ["bwrap", "echo"]
    bw = c["bwrap"][0]
    assert bw[3] is True and bw[4] == ["/a"] and bw[2].endswith("plugins/p")


def test_sandbox_skipped_cases(tmp_path):
    h, c = make_h(tmp_path, S(permissions={"self_sandbox": True}), sandbox=True, bwrap=["bw"],
                  run=(0, "{}", ""))
    r = pcm.plugin_call(h, "p__tool", {})
    assert r["sandboxed"] is False and c["bwrap"] == []
    h, c = make_h(tmp_path, S(), sandbox=True, bwrap=RuntimeError("x"), run=(0, "{}", ""))
    r = pcm.plugin_call(h, "p__tool", {})
    assert r["sandboxed"] is False and c["run"][0][0] == ["echo", "x"]
    h, c = make_h(tmp_path, S(), sandbox=True, bwrap=None, run=(0, "{}", ""))
    assert pcm.plugin_call(h, "p__tool", {})["sandboxed"] is False


def test_sandbox_fallback_unsandboxed(tmp_path):
    seq = []

    def run(cmd, *a):
        seq.append(cmd)
        if cmd[0] == "bwrap":
            raise FileNotFoundError()
        return (0, "{}", "")
    h, c = make_h(tmp_path, S(), sandbox=True, bwrap=["bwrap", "echo"], run=run)
    r = pcm.plugin_call(h, "p__tool", {})
    assert r["ok"] is True and r["sandboxed"] is False
    assert seq == [["bwrap", "echo"], ["echo", "x"]]

    def run_to(cmd, *a):
        if cmd[0] == "bwrap":
            raise FileNotFoundError()
        raise subprocess.TimeoutExpired("x", 1)
    h, _ = make_h(tmp_path, S(), sandbox=True, bwrap=["bwrap", "echo"], run=run_to)
    assert pcm.plugin_call(h, "p__tool", {})["timeout"] is True

    def run_err(cmd, *a):
        if cmd[0] == "bwrap":
            raise FileNotFoundError()
        raise OSError("zzz")
    h, _ = make_h(tmp_path, S(), sandbox=True, bwrap=["bwrap", "echo"], run=run_err)
    r = pcm.plugin_call(h, "p__tool", {})
    assert r["ok"] is False and "zzz" in r["err"]


def test_permission_profile_deny_error_and_restricted(tmp_path, fake_perm):
    pp, pm = fake_perm
    pp.get_active_profile = lambda: {"ok": True, "network": False, "fs_roots_enforced": False}
    pp.child_profile = lambda par, kind: {"fs_roots": []}
    pp.check_tool = lambda ch, full, args: {"effect": "deny", "reason": "nope"}
    h, c = make_h(tmp_path, S(), run=(0, "{}", ""))
    r = pcm.plugin_call(h, "p__tool", {})
    assert r["denied"] == "permission_profile" and "nope" in r["err"] and c["run"] == []
    # error -> fail closed
    pp.check_tool = lambda *a: (_ for _ in ()).throw(RuntimeError("boom"))
    r = pcm.plugin_call(h, "p__tool", {})
    assert r["denied"] == "permission_profile_error" and "boom" in r["err"]
    # network requested but parent disallows
    pp.check_tool = lambda *a: {"effect": "allow"}
    h, c = make_h(tmp_path, S(permissions={"net": True}), run=(0, "{}", ""))
    r = pcm.plugin_call(h, "p__tool", {})
    assert r["denied"] == "permission_profile" and "network" in r["err"]
    # restricted + sandbox missing -> refuse fallback
    def nf(*a):
        raise FileNotFoundError()
    h, c = make_h(tmp_path, S(), sandbox=True, bwrap=["bw", "echo"], run=nf)
    r = pcm.plugin_call(h, "p__tool", {})
    assert "refusing unsandboxed fallback" in r["err"]


def test_fs_roots_outside_parent(tmp_path, fake_perm):
    pp, pm = fake_perm
    pp.get_active_profile = lambda: {"network": True, "fs_roots_enforced": True}
    pp.child_profile = lambda par, kind: {"fs_roots": ["/allowed"]}
    pp.check_tool = lambda *a: {"effect": "allow"}
    h, c = make_h(tmp_path, S(permissions={"fs_roots": ["/other"]}), run=(0, "{}", ""))
    r = pcm.plugin_call(h, "p__tool", {})
    assert r["denied"] == "permission_profile" and "fs_roots" in r["err"]
    # sandbox narrows fs_roots to allowed
    h, c = make_h(tmp_path, S(permissions={"fs_roots": ["/allowed/sub"]}), sandbox=True,
                  bwrap=["bw"], run=(0, "{}", ""))
    r = pcm.plugin_call(h, "p__tool", {})
    assert r["ok"] is True and c["bwrap"][0][4] == ["/allowed/sub"]


def test_wrapper_delegation(monkeypatch):
    seen = {}

    def fake(h, full, args):
        seen["a"] = (h, full, args)
        return {"ok": True, "w": 1}
    monkeypatch.setattr(g, "_plugin_call_core", fake)
    assert g._plugin_call("p__t", {"a": 1}) == {"ok": True, "w": 1}
    assert seen["a"][0] is sys.modules[g.__name__] and seen["a"][1:] == ("p__t", {"a": 1})
