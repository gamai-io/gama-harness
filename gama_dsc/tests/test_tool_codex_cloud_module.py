"""Offline characterization tests for gama_tool_codex_cloud.tool_codex_cloud and harness wrapper g.tool_codex_cloud."""
import json
import os
import shutil
import subprocess
import types

import pytest

import gama_tool_codex_cloud as gcc
import gama_harness as g


class Harness(types.SimpleNamespace):
    pass


class Proc:
    def __init__(self, rc=0, out="", err=""):
        self.returncode = rc
        self.stdout = out
        self.stderr = err


def make_h(which="/usr/bin/codex"):
    calls = {"which": []}

    def _which(name):
        calls["which"].append(name)
        return which

    sh = types.SimpleNamespace(which=_which)
    h = Harness(json=json, os=os, shutil=sh)
    h.calls = calls
    return h


@pytest.fixture
def run(monkeypatch):
    rec = {"calls": [], "proc": Proc(0, "", ""), "exc": None}

    def fake_run(argv, **kw):
        rec["calls"].append((argv, kw))
        if rec["exc"]:
            raise rec["exc"]
        return rec["proc"]

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.delenv("GAMA_CODEX_CLOUD_TMO", raising=False)
    return rec


@pytest.mark.parametrize("args", [None, "x", [], 5])
def test_non_dict_args_default_list(run, args):
    r = gcc.tool_codex_cloud(make_h(), args)
    assert r["ok"] is True and r["action"] == "list"
    assert run["calls"][0][0] == ["codex", "cloud", "list", "--limit", "10", "--json"]


def test_empty_dict_default_list(run):
    r = gcc.tool_codex_cloud(make_h(), {})
    assert r["action"] == "list"
    assert set(r) == {"ok", "engine", "action", "rc", "ms", "out", "err"}
    assert r["engine"] == "codex_cloud" and r["rc"] == 0 and isinstance(r["ms"], int)


def test_invalid_action(run):
    r = gcc.tool_codex_cloud(make_h(), {"action": "nuke"})
    assert r == {"ok": False, "err": "codex_cloud: action must be list|status|diff|exec|apply"}
    assert run["calls"] == []


def test_action_normalized(run):
    r = gcc.tool_codex_cloud(make_h(), {"action": "  LIST "})
    assert r["action"] == "list"


def test_binary_missing(run):
    h = make_h(which=None)
    r = gcc.tool_codex_cloud(h, {})
    assert r == {"ok": False, "err": "codex CLI is not installed"}
    assert h.calls["which"] == ["codex"]
    assert run["calls"] == []


def test_validation_before_which(run):
    h = make_h(which=None)
    r = gcc.tool_codex_cloud(h, {"action": "bad"})
    assert "must be" in r["err"]
    assert h.calls["which"] == []


@pytest.mark.parametrize("lim,exp", [(None, "10"), (0, "10"), ("5", "5"), (100, "20"), (-3, "1"), ("abc", "10")])
def test_list_limit(run, lim, exp):
    gcc.tool_codex_cloud(make_h(), {"action": "list", "limit": lim})
    argv = run["calls"][0][0]
    assert argv[argv.index("--limit") + 1] == exp


def test_list_env(run):
    gcc.tool_codex_cloud(make_h(), {"env": "E1"})
    assert run["calls"][0][0][-2:] == ["--env", "E1"]


def test_list_parses_json(run):
    run["proc"] = Proc(0, ' [{"id": "t1"}] \n', "")
    r = gcc.tool_codex_cloud(make_h(), {})
    assert r["tasks"] == [{"id": "t1"}]
    assert r["out"] == '[{"id": "t1"}]'


def test_list_bad_json_no_tasks(run):
    run["proc"] = Proc(0, "not json", "")
    r = gcc.tool_codex_cloud(make_h(), {})
    assert r["ok"] is True and "tasks" not in r and r["out"] == "not json"


def test_list_empty_out_no_tasks(run):
    r = gcc.tool_codex_cloud(make_h(), {})
    assert "tasks" not in r


@pytest.mark.parametrize("act", ["status", "diff", "apply"])
def test_task_id_required(run, act):
    r = gcc.tool_codex_cloud(make_h(), {"action": act, "confirm": True})
    assert r["ok"] is False and "task_id" in r["err"] and act in r["err"]
    assert run["calls"] == []


def test_status_with_id_alias_and_attempt(run):
    gcc.tool_codex_cloud(make_h(), {"action": "status", "id": " T9 ", "attempt": "2"})
    assert run["calls"][0][0] == ["codex", "cloud", "status", "--attempt", "2", "T9"]


def test_diff_attempt_clamped_and_invalid(run):
    gcc.tool_codex_cloud(make_h(), {"action": "diff", "task_id": "T", "attempt": -4})
    assert run["calls"][0][0] == ["codex", "cloud", "diff", "--attempt", "1", "T"]
    gcc.tool_codex_cloud(make_h(), {"action": "diff", "task_id": "T", "attempt": "zz"})
    assert run["calls"][1][0] == ["codex", "cloud", "diff", "T"]


def test_apply_requires_confirm(run):
    r = gcc.tool_codex_cloud(make_h(), {"action": "apply", "task_id": "T1"})
    assert r["ok"] is False and r["dry_run"] is True
    assert r["would_run"] == "codex cloud apply T1"
    assert "confirm=true" in r["err"]
    assert run["calls"] == []


def test_apply_confirmed(run):
    run["proc"] = Proc(0, "applied", "")
    r = gcc.tool_codex_cloud(make_h(), {"action": "apply", "task_id": "T1", "confirm": True})
    assert r["ok"] is True and r["out"] == "applied"
    assert run["calls"][0][0] == ["codex", "cloud", "apply", "T1"]


def test_exec_requires_confirm(run):
    r = gcc.tool_codex_cloud(make_h(), {"action": "exec", "env": "E", "query": "q"})
    assert r["ok"] is False and r["dry_run"] is True and "would_run" not in r
    assert run["calls"] == []


def test_exec_requires_env_and_query(run):
    r = gcc.tool_codex_cloud(make_h(), {"action": "exec", "confirm": True, "query": "q"})
    assert "env" in r["err"]
    r = gcc.tool_codex_cloud(make_h(), {"action": "exec", "confirm": True, "env": "E"})
    assert "query" in r["err"]
    r = gcc.tool_codex_cloud(make_h(), {"action": "exec", "confirm": True, "env": "  ", "query": "q"})
    assert "env" in r["err"]
    assert run["calls"] == []


def test_exec_full_argv(run):
    gcc.tool_codex_cloud(make_h(), {"action": "exec", "confirm": 1, "env": "E", "prompt": " do it ",
                                    "branch": "main", "attempts": 99})
    assert run["calls"][0][0] == ["codex", "cloud", "exec", "--env", "E", "--branch", "main",
                                  "--attempts", "5", "do it"]


def test_exec_query_aliases_and_bad_attempts(run):
    gcc.tool_codex_cloud(make_h(), {"action": "exec", "confirm": True, "env": "E", "task": "t", "attempts": "x"})
    assert run["calls"][0][0] == ["codex", "cloud", "exec", "--env", "E", "t"]
    gcc.tool_codex_cloud(make_h(), {"action": "exec", "confirm": True, "env": "E", "query": "q", "attempts": -2})
    assert run["calls"][1][0][-3:] == ["--attempts", "1", "q"]


def test_subprocess_kwargs_and_timeout(run, monkeypatch):
    gcc.tool_codex_cloud(make_h(), {})
    kw = run["calls"][0][1]
    assert kw["capture_output"] is True and kw["text"] is True and kw["timeout"] == 90
    monkeypatch.setenv("GAMA_CODEX_CLOUD_TMO", "500")
    gcc.tool_codex_cloud(make_h(), {})
    assert run["calls"][1][1]["timeout"] == 120
    monkeypatch.setenv("GAMA_CODEX_CLOUD_TMO", "30")
    gcc.tool_codex_cloud(make_h(), {})
    assert run["calls"][2][1]["timeout"] == 30
    monkeypatch.setenv("GAMA_CODEX_CLOUD_TMO", "")
    gcc.tool_codex_cloud(make_h(), {})
    assert run["calls"][3][1]["timeout"] == 90


def test_nonzero_rc_error_from_stderr(run):
    run["proc"] = Proc(2, "o", "e" * 600)
    r = gcc.tool_codex_cloud(make_h(), {})
    assert r["ok"] is False and r["rc"] == 2 and r["err"] == "e" * 500


def test_nonzero_rc_error_falls_back_to_stdout(run):
    run["proc"] = Proc(1, "o" * 400, "")
    r = gcc.tool_codex_cloud(make_h(), {})
    assert r["err"] == "o" * 300 and "tasks" not in r


def test_none_streams(run):
    run["proc"] = Proc(0, None, None)
    r = gcc.tool_codex_cloud(make_h(), {})
    assert r["out"] == "" and r["err"] == ""


def test_out_truncated(run):
    run["proc"] = Proc(0, "x" * 9000, "")
    r = gcc.tool_codex_cloud(make_h(), {"action": "status", "task_id": "T"})
    assert len(r["out"]) == 8000


def test_timeout_expired(run):
    run["exc"] = subprocess.TimeoutExpired(["codex"], 90)
    r = gcc.tool_codex_cloud(make_h(), {"action": "diff", "task_id": "T"})
    assert r == {"ok": False, "engine": "codex_cloud", "action": "diff", "err": "codex_cloud timeout"}


def test_generic_exception(run):
    run["exc"] = OSError("b" * 300)
    r = gcc.tool_codex_cloud(make_h(), {})
    assert r["ok"] is False and r["action"] == "list"
    assert r["err"] == "codex_cloud: " + "b" * 180


def test_wrapper_forwards(monkeypatch):
    seen = {}

    def fake(h, a):
        seen["v"] = (h, a)
        return {"sentinel": 1}

    monkeypatch.setattr(g, "tool_codex_cloud_core", fake)
    a = {"action": "list"}
    assert g.tool_codex_cloud(a) == {"sentinel": 1}
    assert seen["v"][0] is g and seen["v"][1] is a


def test_wrapper_real_path(monkeypatch, run):
    monkeypatch.setattr(g.shutil, "which", lambda n: "/x/codex")
    r = g.tool_codex_cloud({"action": "status", "task_id": "Z"})
    assert r["ok"] is True and run["calls"][0][0] == ["codex", "cloud", "status", "Z"]
