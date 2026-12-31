"""Offline characterization tests for gama_opencode_cli.opencode_cli
and the harness wrapper g._opencode_cli."""
import subprocess
import types

import pytest

import gama_opencode_cli as goc
import gama_harness as g

EXE = "/fake/opencode"


class _FakeOS:
    class path:
        isfile_result = True

        @staticmethod
        def isfile(p):
            return _FakeOS.path.isfile_result


class _FakeShutil:
    found = EXE

    @staticmethod
    def which(name):
        return _FakeShutil.found


class _FakeTime:
    @staticmethod
    def time():
        return 0.0


class _Proc:
    def __init__(self, rc=0, out="", err=""):
        self.returncode = rc
        self.stdout = out
        self.stderr = err


class _Sub:
    TimeoutExpired = subprocess.TimeoutExpired

    def __init__(self, behavior=None):
        self.calls = []
        self.behavior = behavior or (lambda cmd, kw: _Proc(0, "out", ""))

    def run(self, cmd, **kw):
        self.calls.append((cmd, kw))
        return self.behavior(cmd, kw)


def _ns(sub=None, parse=None, safe_env=None, cwd="/work"):
    _FakeOS.path.isfile_result = True
    _FakeShutil.found = EXE
    sub = sub or _Sub()
    return types.SimpleNamespace(
        _cwd_effective=lambda: cwd,
        _opencode_parse_json_output=parse or (lambda raw: {"text": "parsed", "session_id": "S1", "cost": 0.5, "tokens": {"in": 1}}),
        _opencode_safe_env=safe_env or (lambda: {"SAFE": "1"}),
        os=_FakeOS, shutil=_FakeShutil, subprocess=sub, time=_FakeTime,
    ), sub


def test_missing_executable_not_file():
    ns, _ = _ns()
    _FakeOS.path.isfile_result = False
    assert goc.opencode_cli(ns, {}) == {"ok": False, "err": "opencode CLI is not installed"}


def test_missing_executable_which_none_uses_fallback():
    ns, sub = _ns()
    _FakeShutil.found = None
    r = goc.opencode_cli(ns, {"action": "version"})
    assert r["ok"] is True
    assert sub.calls[0][0] == ["/usr/local/bin/opencode", "--version"]


@pytest.mark.parametrize("act,cmd", [
    ("version", [EXE, "--version"]),
    ("--version", [EXE, "--version"]),
    ("models", [EXE, "models"]),
    ("help", [EXE, "--help"]),
    ("--help", [EXE, "--help"]),
])
def test_simple_actions(act, cmd):
    ns, sub = _ns(_Sub(lambda c, k: _Proc(0, "v1.2", "")))
    r = goc.opencode_cli(ns, {"action": act})
    assert sub.calls[0][0] == cmd
    kw = sub.calls[0][1]
    assert kw["input"] is None
    assert kw["cwd"] == "/work"
    assert kw["env"] == {"SAFE": "1"}
    assert kw["capture_output"] is True and kw["text"] is True
    assert kw["timeout"] == 30
    assert r == {"ok": True, "action": act.lower(), "rc": 0, "stdout": "v1.2", "stderr": "", "say": "v1.2"}


def test_action_case_insensitive_and_non_dict_args_default_run():
    ns, _ = _ns()
    assert goc.opencode_cli(ns, None) == {"ok": False, "err": "prompt is required for action=run"}
    ns, sub = _ns()
    goc.opencode_cli(ns, {"action": "  VERSION "})
    assert sub.calls[0][0] == [EXE, "--version"]


def test_run_requires_prompt():
    ns, sub = _ns()
    assert goc.opencode_cli(ns, {"action": "run", "prompt": "   "}) == {"ok": False, "err": "prompt is required for action=run"}
    assert sub.calls == []


def test_run_default_shape_and_stdin():
    ns, sub = _ns(_Sub(lambda c, k: _Proc(0, "raw", "e")))
    r = goc.opencode_cli(ns, {"prompt": "hello"})
    cmd, kw = sub.calls[0]
    assert cmd == [EXE, "run", "--format", "json"]
    assert kw["input"] == "hello"
    assert kw["timeout"] == 120
    assert r["ok"] is True and r["action"] == "run" and r["rc"] == 0
    assert r["say"] == "parsed"
    assert r["session_id"] == "S1" and r["cost"] == 0.5 and r["tokens"] == {"in": 1}
    assert r["prompt"] == "hello"
    assert r["stdout"] == "raw" and r["stderr"] == "e"


def test_run_text_alias():
    ns, sub = _ns()
    goc.opencode_cli(ns, {"text": "via text"})
    assert sub.calls[0][1]["input"] == "via text"
    assert sub.calls[0][0][:2] == [EXE, "run"]


def test_run_all_flags():
    ns, sub = _ns()
    goc.opencode_cli(ns, {"prompt": "p", "model": "m", "agent": "ag", "continue": True,
                          "auto": True, "worktree": True, "archived": True})
    assert sub.calls[0][0] == [EXE, "run", "--format", "json", "--model", "m", "--agent", "ag",
                               "--continue", "--auto", "--worktree", "--archived"]


def test_run_worktree_name():
    ns, sub = _ns()
    goc.opencode_cli(ns, {"prompt": "p", "worktree": "wt1"})
    assert sub.calls[0][0][-2:] == ["--worktree", "wt1"]


def test_parse_exception_falls_back_to_stdout():
    def boom(raw):
        raise ValueError("bad")
    ns, _ = _ns(_Sub(lambda c, k: _Proc(0, "plain out", "")), parse=boom)
    r = goc.opencode_cli(ns, {"prompt": "p"})
    assert r["say"] == "plain out"
    assert "session_id" not in r and "cost" not in r and "tokens" not in r


def test_parse_empty_dict_no_session_keys_and_say_fallback():
    ns, _ = _ns(_Sub(lambda c, k: _Proc(0, "o", "")), parse=lambda raw: {})
    r = goc.opencode_cli(ns, {"prompt": "p"})
    assert r["say"] == "o"
    assert "session_id" not in r


def test_parse_text_empty_uses_out_and_missing_session_blank():
    ns, _ = _ns(_Sub(lambda c, k: _Proc(0, "o", "")), parse=lambda raw: {"text": "", "cost": 1})
    r = goc.opencode_cli(ns, {"prompt": "p"})
    assert r["say"] == "o"
    assert r["session_id"] == "" and r["cost"] == 1 and r["tokens"] is None


def test_parse_not_called_for_non_run():
    called = []
    ns, _ = _ns(parse=lambda raw: called.append(raw) or {})
    goc.opencode_cli(ns, {"action": "models"})
    assert called == []


def test_returncode_nonzero():
    ns, _ = _ns(_Sub(lambda c, k: _Proc(2, "", "bad things")), parse=lambda r: {})
    r = goc.opencode_cli(ns, {"prompt": "p"})
    assert r["ok"] is False and r["rc"] == 2
    assert r["say"] == "bad things"


def test_output_truncation():
    ns, _ = _ns(_Sub(lambda c, k: _Proc(0, "x" * 20000, "y" * 9000)), parse=lambda r: {})
    r = goc.opencode_cli(ns, {"action": "models"})
    assert len(r["stdout"]) == 12000 and len(r["stderr"]) == 4000
    assert len(r["say"]) == 4000


def test_none_stdout_stderr():
    ns, _ = _ns(_Sub(lambda c, k: _Proc(0, None, None)))
    r = goc.opencode_cli(ns, {"action": "models"})
    assert r["stdout"] == "" and r["stderr"] == "" and r["say"] == ""


def test_prompt_truncated_to_200_in_result():
    ns, _ = _ns()
    r = goc.opencode_cli(ns, {"prompt": "z" * 500})
    assert r["prompt"] == "z" * 200


def test_simple_action_with_prompt_includes_prompt_but_no_stdin():
    ns, sub = _ns()
    r = goc.opencode_cli(ns, {"action": "version", "prompt": "hi"})
    assert sub.calls[0][1]["input"] is None
    assert r["prompt"] == "hi"


def test_subprocess_timeout():
    def to(cmd, kw):
        raise subprocess.TimeoutExpired(cmd, kw["timeout"])
    ns, _ = _ns(_Sub(to))
    r = goc.opencode_cli(ns, {"prompt": "p" * 300, "timeout": 40})
    assert r == {"ok": False, "err": "opencode CLI timeout after 40s", "prompt": "p" * 200}


def test_subprocess_timeout_default_in_message():
    def to(cmd, kw):
        raise subprocess.TimeoutExpired(cmd, 1)
    ns, _ = _ns(_Sub(to))
    r = goc.opencode_cli(ns, {"action": "models"})
    assert r["err"] == "opencode CLI timeout after 30s" and r["prompt"] == ""


def test_subprocess_exception():
    def bad(cmd, kw):
        raise OSError("e" * 500)
    ns, _ = _ns(_Sub(bad))
    r = goc.opencode_cli(ns, {"prompt": "q"})
    assert r["ok"] is False
    assert r["err"] == "opencode CLI: " + "e" * 200
    assert r["prompt"] == "q"


def test_env_and_cwd_called_per_run():
    envs, cwds = [], []
    ns, sub = _ns()
    ns._opencode_safe_env = lambda: envs.append(1) or {"A": "b"}
    ns._cwd_effective = lambda: cwds.append(1) or "/x"
    goc.opencode_cli(ns, {"action": "help"})
    assert envs == [1] and cwds == [1]
    assert sub.calls[0][1]["env"] == {"A": "b"} and sub.calls[0][1]["cwd"] == "/x"


@pytest.mark.parametrize("act,given,expected", [
    ("run", None, 120),
    ("run", 1, 5),
    ("run", 2, 5),
    ("run", 50, 50),
    ("run", 300, 300),
    ("run", 5000, 600),
    ("version", None, 30),
    ("models", 1000, 600),
])
def test_timeout_parsing_and_clamp(act, given, expected):
    ns, sub = _ns()
    a = {"action": act, "prompt": "p"}
    if given is not None:
        a["timeout"] = given
    goc.opencode_cli(ns, a)
    assert sub.calls[0][1]["timeout"] == expected


def test_invalid_timeout_returns_error_without_subprocess():
    ns, sub = _ns()
    r = goc.opencode_cli(ns, {"action": "run", "prompt": "p", "timeout": "abc"})
    assert r["ok"] is False and "opencode CLI:" in r["err"]
    assert sub.calls == []


def test_timeout_zero_uses_default():
    ns, sub = _ns()
    goc.opencode_cli(ns, {"prompt": "p", "timeout": 0})
    assert sub.calls[0][1]["timeout"] == 120


def test_batch_requires_tasks():
    ns, _ = _ns()
    for a in ({"action": "run_batch"}, {"action": "run_batch", "tasks": []},
              {"action": "run_batch", "tasks": "x"}):
        assert goc.opencode_cli(ns, a) == {"ok": False, "err": "tasks must be a non-empty list for action=run_batch"}


def test_batch_single_task_not_parallel():
    ns, sub = _ns()
    r = goc.opencode_cli(ns, {"action": "run_batch", "tasks": ["one"]})
    assert r["ok"] is True and r["action"] == "run_batch" and r["count"] == 1
    assert r["parallel"] is False and r["wall_ms"] == 0
    assert len(r["results"]) == 1 and r["results"][0]["action"] == "run"
    assert sub.calls[0][1]["input"] == "one"
    assert sub.calls[0][1]["timeout"] == 120


def test_batch_multi_parallel_and_task_dict_override():
    ns, sub = _ns()
    r = goc.opencode_cli(ns, {"action": "run_batch", "model": "base",
                              "tasks": ["a", {"prompt": "b", "model": "other"}, {"prompt": "c", "timeout": 9}]})
    assert r["count"] == 3 and r["parallel"] is True and r["ok"] is True
    assert r["wall_ms"] == 0
    assert [x["prompt"] for x in r["results"]] == ["a", "b", "c"]
    by_prompt = {kw["input"]: (cmd, kw) for cmd, kw in sub.calls}
    assert "base" in by_prompt["a"][0]
    assert "other" in by_prompt["b"][0] and "base" not in by_prompt["b"][0]
    assert by_prompt["c"][1]["timeout"] == 9


def test_batch_ok_if_any_ok():
    def beh(cmd, kw):
        return _Proc(0 if kw["input"] == "good" else 1, "o", "")
    ns, _ = _ns(_Sub(beh), parse=lambda r: {})
    r = goc.opencode_cli(ns, {"action": "run_batch", "tasks": ["bad", "good"]})
    assert r["ok"] is True
    assert [x["ok"] for x in r["results"]] == [False, True]
    r = goc.opencode_cli(ns, {"action": "run_batch", "tasks": ["bad", "bad2"]})
    assert r["ok"] is False


def test_batch_single_task_failure_propagates():
    ns, _ = _ns(_Sub(lambda c, k: _Proc(1, "", "no")), parse=lambda r: {})
    r = goc.opencode_cli(ns, {"action": "run_batch", "tasks": ["x"]})
    assert r["ok"] is False and r["count"] == 1


def test_batch_caps_at_8_tasks():
    ns, sub = _ns()
    r = goc.opencode_cli(ns, {"action": "run_batch", "tasks": ["t%d" % i for i in range(12)], "max_workers": 99})
    assert r["count"] == 8 and len(sub.calls) == 8


@pytest.mark.parametrize("mw", [0, "bad", -3, 100, None])
def test_batch_max_workers_tolerated(mw):
    ns, _ = _ns()
    r = goc.opencode_cli(ns, {"action": "run_batch", "tasks": ["a", "b"], "max_workers": mw})
    assert r["count"] == 2 and r["ok"] is True


def test_batch_task_without_prompt_reports_error_item():
    ns, _ = _ns()
    r = goc.opencode_cli(ns, {"action": "run_batch", "tasks": [{"model": "m"}, "ok"]})
    errs = [x for x in r["results"] if not x.get("ok")]
    assert errs == [{"ok": False, "err": "prompt is required for action=run"}]
    assert r["ok"] is True


def test_batch_task_can_override_action_to_version():
    ns, sub = _ns()
    r = goc.opencode_cli(ns, {"action": "run_batch", "tasks": [{"action": "version"}, {"action": "models"}]})
    cmds = sorted(c for c, _ in sub.calls)
    assert cmds == [[EXE, "--version"], [EXE, "models"]]
    assert r["ok"] is True


def test_wrapper_forwards_harness_module_and_args(monkeypatch):
    seen = {}

    def fake(harness, args):
        seen["h"] = harness
        seen["a"] = args
        return {"sentinel": True}

    monkeypatch.setattr(g, "_opencode_cli_core", fake)
    args = {"action": "version"}
    assert g._opencode_cli(args) == {"sentinel": True}
    assert seen["h"] is g
    assert seen["a"] is args


def test_wrapper_is_core_binding():
    assert g._opencode_cli_core is goc.opencode_cli


def test_harness_has_required_deps():
    for n in ("_cwd_effective", "_opencode_parse_json_output", "_opencode_safe_env",
              "os", "shutil", "subprocess", "time"):
        assert hasattr(g, n), n
