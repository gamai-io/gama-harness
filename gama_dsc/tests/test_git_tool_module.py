"""Offline characterization tests for gama_git_tool.git_tool and harness wrapper g._git_tool."""
import os
import subprocess
import sys
import types

import pytest

import gama_git_tool as m
import gama_harness as g


class Proc:
    def __init__(self, rc=0, out="", err=""):
        self.returncode = rc
        self.stdout = out
        self.stderr = err


class Env:
    def __init__(self, tmp_path, proc=None, gate=None, git=True):
        self.repo = tmp_path / "repo"
        self.repo.mkdir()
        if git:
            (self.repo / ".git").mkdir()
        self.calls = []
        self.proc = proc if proc is not None else Proc(0, "ok\n")
        self.gate_calls = []
        self.gate = gate

        def run(cmd, **kw):
            self.calls.append((cmd, kw))
            if isinstance(self.proc, BaseException):
                raise self.proc
            return self.proc

        def gate_fn(real):
            self.gate_calls.append(real)
            return self.gate

        self.h = types.SimpleNamespace(
            _NT_ROOTS=(str(tmp_path),),
            _GAMAOS_DIR=str(tmp_path / "gamaos"),
            _GAMA_REPOS_DIR=str(tmp_path / "repos"),
            _git_default_repo=lambda: str(self.repo),
            _rg2_commit_gate=gate_fn,
            _truncate_middle=lambda s, n: s if len(s) <= n else s[:n],
            os=os,
            subprocess=types.SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired),
        )

    def call(self, args):
        return m.git_tool(self.h, args)

    @property
    def cmd(self):
        return self.calls[-1][0]


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("GAMA_GIT_TOOL", raising=False)


def test_disabled(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_GIT_TOOL", "off")
    e = Env(tmp_path)
    r = e.call({})
    assert r["ok"] is False and "disabled" in r["err"] and not e.calls


@pytest.mark.parametrize("bad", [None, "x", 5, [1], ()])
def test_non_dict_args_default_status(tmp_path, bad):
    e = Env(tmp_path)
    r = e.call(bad)
    assert r["ok"] is True and r["action"] == "status"
    assert e.cmd == ["git", "-C", os.path.realpath(str(e.repo)), "status"]


def test_unknown_action(tmp_path):
    e = Env(tmp_path)
    r = e.call({"action": "push"})
    assert r["ok"] is False and r["err"].startswith("unknown action: push (allowed: status|diff")
    assert not e.calls


def test_action_case_insensitive(tmp_path):
    e = Env(tmp_path)
    assert e.call({"action": "  STATUS "})["action"] == "status"


def test_repo_not_in_allowlist(tmp_path):
    e = Env(tmp_path)
    r = e.call({"repo": "/etc"})
    assert r["ok"] is False and r["err"].startswith("repo not in allowlist: /etc")
    assert not e.calls


def test_repo_not_dir(tmp_path):
    e = Env(tmp_path)
    r = e.call({"repo": str(tmp_path / "nope")})
    assert r["ok"] is False and "does not exist" in r["err"]


def test_not_git_repo(tmp_path):
    e = Env(tmp_path, git=False)
    r = e.call({})
    assert r["ok"] is False and r["err"].startswith("not a git repo") and r["action"] == "status"


def test_realpath_exception(tmp_path, monkeypatch):
    e = Env(tmp_path)

    def boom(p):
        raise ValueError("bad path")
    monkeypatch.setattr(os.path, "realpath", boom)
    r = e.call({})
    assert r["ok"] is False and r["err"] == "repo: bad path"


def test_symlink_escape_rejected(tmp_path):
    base = tmp_path / "base"
    base.mkdir()
    e = Env(base)
    outside = tmp_path / "outside"
    (outside / ".git").mkdir(parents=True)
    link = base / "link"
    link.symlink_to(outside)
    r = e.call({"repo": str(link)})
    assert r["ok"] is False and "allowlist" in r["err"]


@pytest.mark.parametrize("a", ["--force", "-f", "push origin", "--no-verify"])
def test_forbidden_tokens(tmp_path, a):
    e = Env(tmp_path)
    r = e.call({"args": a})
    assert r["ok"] is False and r["err"].startswith("zabranjeni argument(i)")
    assert not e.calls


@pytest.mark.parametrize("seq", ["reset --hard", "clean -fdx", "clean -fd"])
def test_forbidden_sequences(tmp_path, seq):
    e = Env(tmp_path)
    r = e.call({"args": seq})
    assert r["ok"] is False and r["err"].startswith("zabranjen")
    assert not e.calls


def test_forbidden_sequence_case_insensitive(tmp_path):
    e = Env(tmp_path)
    r = e.call({"args": "RESET --HARD"})
    assert r["err"] == "zabranjena sekvenca: reset --hard"


def test_args_parse_error(tmp_path):
    e = Env(tmp_path)
    r = e.call({"args": "'unterminated"})
    assert r["ok"] is False and r["err"].startswith("args parse:")


def test_status_with_args(tmp_path):
    e = Env(tmp_path)
    e.call({"action": "status", "args": "-s -b"})
    assert e.cmd[-3:] == ["status", "-s", "-b"]


def test_diff_path_then_args(tmp_path):
    e = Env(tmp_path)
    e.call({"action": "diff", "path": "a.py", "args": "--stat"})
    assert e.cmd[3:] == ["diff", "a.py", "--stat"]
    e.call({"action": "diff"})
    assert e.cmd[3:] == ["diff"]


def test_log_default_and_custom(tmp_path):
    e = Env(tmp_path)
    e.call({"action": "log"})
    assert e.cmd[3:] == ["log", "--oneline", "-n", "50"]
    e.call({"action": "log", "args": "-n 3"})
    assert e.cmd[3:] == ["log", "-n", "3"]


def test_show_default_and_custom(tmp_path):
    e = Env(tmp_path)
    e.call({"action": "show"})
    assert e.cmd[3:] == ["show", "--stat", "HEAD"]
    e.call({"action": "show", "args": "abc123"})
    assert e.cmd[3:] == ["show", "abc123"]


def test_add(tmp_path):
    e = Env(tmp_path)
    assert e.call({"action": "add"}) == {"ok": False, "err": "add trazi path ili args"}
    e.call({"action": "add", "path": "f.txt"})
    assert e.cmd[3:] == ["add", "f.txt"]
    e.call({"action": "add", "args": "-A"})
    assert e.cmd[3:] == ["add", "-A"]


def test_commit_requires_message(tmp_path):
    e = Env(tmp_path)
    assert e.call({"action": "commit"}) == {"ok": False, "err": "commit trazi message"}
    assert not e.gate_calls


@pytest.mark.parametrize("gate", [None, {}, {"blocked": False}])
def test_commit_gate_allow(tmp_path, gate):
    e = Env(tmp_path, gate=gate)
    r = e.call({"action": "commit", "message": "hi there", "args": "--amend"})
    assert r["ok"] is True
    assert e.cmd[3:] == ["commit", "-m", "hi there", "--amend"]
    assert e.gate_calls == [os.path.realpath(str(e.repo))]


def test_commit_gate_deny(tmp_path):
    gate = {"blocked": True, "p0": ["x"]}
    e = Env(tmp_path, gate=gate)
    r = e.call({"action": "commit", "message": "m"})
    assert r["ok"] is False and r["action"] == "commit" and r["review"] is gate
    assert "review gate" in r["err"] and not e.calls


def test_branch(tmp_path):
    e = Env(tmp_path)
    e.call({"action": "branch"})
    assert e.cmd[3:] == ["branch"]
    e.call({"action": "branch", "args": "-a"})
    assert e.cmd[3:] == ["branch", "-a"]


def test_checkout(tmp_path):
    e = Env(tmp_path)
    assert e.call({"action": "checkout"})["err"].startswith("checkout trazi args")
    e.call({"action": "checkout", "args": "-b feat"})
    assert e.cmd[3:] == ["checkout", "-b", "feat"]


def test_restore(tmp_path):
    e = Env(tmp_path)
    assert e.call({"action": "restore"})["err"] == "restore trazi path ili args"
    e.call({"action": "restore", "path": "a", "args": "--staged"})
    assert e.cmd[3:] == ["restore", "a", "--staged"]


def test_revert_adds_no_edit(tmp_path):
    e = Env(tmp_path)
    assert e.call({"action": "revert"})["err"].startswith("revert trazi args")
    e.call({"action": "revert", "args": "HEAD"})
    assert e.cmd[3:] == ["revert", "HEAD", "--no-edit"]
    e.call({"action": "revert", "args": "HEAD --no-edit"})
    assert e.cmd[3:] == ["revert", "HEAD", "--no-edit"]


def test_apply(tmp_path):
    e = Env(tmp_path)
    assert e.call({"action": "apply"})["err"] == "apply trazi path ili args"
    e.call({"action": "apply", "path": "p.diff"})
    assert e.cmd[3:] == ["apply", "p.diff"]


def test_stash(tmp_path):
    e = Env(tmp_path)
    e.call({"action": "stash"})
    assert e.cmd[3:] == ["stash", "list"]
    e.call({"action": "stash", "args": "pop"})
    assert e.cmd[3:] == ["stash", "pop"]


def test_result_shape_and_env(tmp_path):
    e = Env(tmp_path, proc=Proc(0, "out", "warn"))
    r = e.call({"action": "status"})
    real = os.path.realpath(str(e.repo))
    assert r == {"ok": True, "action": "status", "repo": real, "cmd": "git -C %s status" % real,
                 "rc": 0, "out": "out\nwarn", "truncated": False}
    kw = e.calls[-1][1]
    assert kw["timeout"] == 20 and kw["cwd"] == real and kw["capture_output"] and kw["text"]
    assert kw["env"]["GIT_TERMINAL_PROMPT"] == "0"
    assert kw["env"]["GIT_EDITOR"] == "true" and kw["env"]["GIT_PAGER"] == "cat"


def test_nonzero_rc(tmp_path):
    e = Env(tmp_path, proc=Proc(1, None, "fatal"))
    r = e.call({})
    assert r["ok"] is False and r["rc"] == 1 and r["out"] == "\nfatal"


def test_explicit_repo(tmp_path):
    e = Env(tmp_path)
    other = tmp_path / "other"
    (other / ".git").mkdir(parents=True)
    e.call({"repo": str(other)})
    assert e.cmd[2] == os.path.realpath(str(other))


def test_line_truncation_limit(tmp_path):
    e = Env(tmp_path, proc=Proc(0, "\n".join("l%d" % i for i in range(10))))
    r = e.call({"limit": 3})
    assert r["truncated"] is True
    assert r["out"] == "l0\nl1\nl2\n... [truncated, 10 lines]"


@pytest.mark.parametrize("lim", ["abc", 0])
def test_limit_default_200(tmp_path, lim):
    # non-numeric / falsy -> default 200, so 300 lines truncate
    e = Env(tmp_path, proc=Proc(0, "\n".join(str(i) for i in range(300))))
    r = e.call({"limit": lim})
    assert r["truncated"] is True and r["out"].endswith("... [truncated, 300 lines]")
    assert len(r["out"].splitlines()) == 201


def test_limit_negative_clamped_to_one(tmp_path):
    e = Env(tmp_path, proc=Proc(0, "\n".join(str(i) for i in range(300))))
    r = e.call({"limit": -5})
    assert r["truncated"] is True and r["out"] == "0\n... [truncated, 300 lines]"


def test_limit_upper_clamp(tmp_path):
    e = Env(tmp_path, proc=Proc(0, "\n".join(str(i) for i in range(300))))
    assert e.call({"limit": 99999})["truncated"] is False


def test_truncate_middle_applied(tmp_path):
    e = Env(tmp_path, proc=Proc(0, "x" * 70000))
    r = e.call({"limit": 5000})
    assert len(r["out"]) == 60000


def test_timeout(tmp_path):
    e = Env(tmp_path, proc=subprocess.TimeoutExpired(["git"], 20))
    r = e.call({})
    assert r == {"ok": False, "err": "timeout 20s", "action": "status",
                 "repo": os.path.realpath(str(e.repo))}


def test_subprocess_error(tmp_path):
    e = Env(tmp_path, proc=FileNotFoundError("git missing"))
    assert e.call({}) == {"ok": False, "err": "git: git missing"}


def test_wrapper_forwarding(monkeypatch):
    seen = {}

    def fake(h, a):
        seen["h"], seen["a"] = h, a
        return {"ok": True, "fwd": 1}
    monkeypatch.setattr(g, "_git_tool_core", fake)
    args = {"action": "log"}
    assert g._git_tool(args) == {"ok": True, "fwd": 1}
    assert seen["a"] is args
    assert seen["h"] is sys.modules[g.__name__]
