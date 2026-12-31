"""Offline characterization tests for gama_gate_v1 and the harness wrappers."""
import json
import os
import re
import subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_gate_v1 as g  # noqa: E402


def make_h(logs=None):
    h = types.SimpleNamespace()
    h._REVIEW_BLOCK_RE = re.compile(
        r'\bP[01]\b|security|injection|secret|data\s*loss|crash|kritičn\w*|visok\w*', re.I)
    h._GATE_CMD_TOOLS = {"shell", "ssh"}
    h._GATE_INSPECT_TOOLS = {"fs_write", "fs_edit"}
    h._GATE_PATH_RE = re.compile(r'(?:/tmp|workspace|/opt|/home|/var)/[\w./-]+\.(?:py|js|sh)')
    h._GATE_EXT_RE = re.compile(r'\.(?:py|js|sh)$')
    h._GATE_TEST_RE = re.compile(r'pytest|py_compile|node --check|bash -n')
    h._GATE_TEST_CHK_RE = re.compile(r'py_compile|node --check|bash -n')
    h._re = re
    h.os = os
    h.json = json
    h.subprocess = subprocess
    h.logs = logs if logs is not None else []
    h.log = lambda msg, lvl="info": h.logs.append((msg, lvl))
    h._gate_cmd_text = lambda e: g.gate_cmd_text(h, e)
    h._gate_repo_for_path = lambda p: g.gate_repo_for_path(h, p)
    return h


# ---- review_blocked
@pytest.mark.parametrize("txt", ["P0 bug", "security hole", "possible data loss", "kritična greška",
                                 "visok rizik", "no issues here but crash on start"])
def test_review_blocked_true(txt):
    assert g.review_blocked(make_h(), txt) is True


@pytest.mark.parametrize("txt", ["", None, "   ", "all fine", "nema security problema", "not a crash",
                                 "without injection", "clean security", "security: nema", "security - no issues",
                                 "crash passed"])
def test_review_blocked_false(txt):
    assert g.review_blocked(make_h(), txt) is False


# ---- gate_mode
@pytest.mark.parametrize("val,exp", [("0", "off"), ("OFF", "off"), ("false", "off"), ("disabled", "off"),
                                     ("enforce", "enforce"), ("1", "enforce"), ("Strict", "enforce"),
                                     ("yes", "enforce"), ("warn", "warn"), ("garbage", "warn"), ("", "warn")])
def test_gate_mode(monkeypatch, val, exp):
    monkeypatch.setenv("G_FLAG", val)
    assert g.gate_mode(make_h(), "G_FLAG") == exp


def test_gate_mode_unset(monkeypatch):
    monkeypatch.delenv("G_FLAG", raising=False)
    assert g.gate_mode(make_h(), "G_FLAG") == "warn"


# ---- traj_json / cmd_text
def test_traj_json():
    h = make_h()
    assert g.gate_traj_json(h, {"trajectory": [{"a": "č"}]}) == '[{"a": "č"}]'
    assert g.gate_traj_json(h, {}) == "[]"


def test_traj_json_fallback():
    class Bad:
        def __repr__(self):
            return "BAD"
    h = make_h()
    out = {"trajectory": [Bad()]}
    assert g.gate_traj_json(h, out) == "[BAD]"


def test_cmd_text():
    h = make_h()
    assert g.gate_cmd_text(h, {"args": {"command": "ls"}}) == "ls"
    assert g.gate_cmd_text(h, {"args": {"command": " ", "cmd": "pwd"}}) == "pwd"
    assert g.gate_cmd_text(h, {"args": {"script_path": "/tmp/a.sh"}}) == "/tmp/a.sh"
    assert g.gate_cmd_text(h, {"args": {"x": 1}}) == '{"x": 1}'
    assert g.gate_cmd_text(h, {}) == "{}"
    assert g.gate_cmd_text(h, "notdict") == "{}"


# ---- test evidence
def test_test_evidence():
    h = make_h()

    def ev(*es):
        return g.gate_test_evidence(h, {"trajectory": list(es)})
    assert ev({"args": {"command": "pytest x"}, "ok": True}) is True
    assert ev({"args": {"command": "pytest x"}, "ok": False}) is False
    assert ev({"args": {"command": "pytest x"}}) is False  # no ok, not static
    assert ev({"args": {"command": "python -m py_compile a.py"}}) is True
    assert ev({"args": {"command": "ls"}, "ok": True}) is False
    assert ev("junk", {"args": {"command": "bash -n a.sh"}}) is True
    assert g.gate_test_evidence(h, {}) is False


# ---- touched paths
def test_touched_paths():
    h = make_h()
    traj = [
        "junk",
        {"tool": "fs_write", "args": {"path": "/tmp/a.py"}},
        {"tool": "fs_edit", "args": {"dst": "/etc/x.py"}},
        {"tool": "shell", "args": {"command": "python /tmp/a.py && sh /opt/b.sh; node /var/c.js)"}},
        {"tool": "other", "args": {"command": "python /tmp/zzz.py"}},
        {"tool": "shell", "args": {"command": "python /root/n.py"}},
    ]
    assert g.gate_touched_paths(h, {"trajectory": traj}) == ["/tmp/a.py", "/opt/b.sh", "/var/c.js"]


def test_touched_paths_limit_and_str_args():
    h = make_h()
    traj = [{"tool": "shell", "args": "run /tmp/p%d.py" % i} for i in range(10)]
    assert len(g.gate_touched_paths(h, {"trajectory": traj})) == 6


# ---- repo_for_path
def test_repo_for_path(tmp_path):
    h = make_h()
    (tmp_path / ".git").mkdir()
    sub = tmp_path / "a" / "b"
    sub.mkdir(parents=True)
    assert g.gate_repo_for_path(h, str(sub / "f.py")) == str(tmp_path)


def test_repo_for_path_none(tmp_path):
    h = make_h()
    h.os = types.SimpleNamespace(path=types.SimpleNamespace(
        dirname=os.path.dirname, abspath=os.path.abspath, join=os.path.join,
        isdir=lambda p: False))
    assert g.gate_repo_for_path(h, str(tmp_path / "f.py")) is None


def test_repo_for_path_error():
    h = make_h()
    assert g.gate_repo_for_path(h, None) is None


# ---- git diff
def _git(*a, cwd):
    subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True)


def test_git_diff_modified_and_untracked(tmp_path):
    import shutil
    if not shutil.which("git"):
        pytest.skip("no git")
    _git("init", "-q", cwd=tmp_path)
    _git("config", "user.email", "t@t", cwd=tmp_path)
    _git("config", "user.name", "t", cwd=tmp_path)
    f = tmp_path / "a.py"
    f.write_text("x = 1\n")
    _git("add", "a.py", cwd=tmp_path)
    _git("commit", "-qm", "i", cwd=tmp_path)
    f.write_text("x = 2\n")
    new = tmp_path / "new.py"
    new.write_text("y = 1\n")
    h = make_h()
    d = g.gate_git_diff(h, [str(f)])
    assert "-x = 1" in d and "+x = 2" in d
    d2 = g.gate_git_diff(h, [str(new)])
    assert "+y = 1" in d2


def test_git_diff_no_repo_and_empty(tmp_path):
    h = make_h()
    h._gate_repo_for_path = lambda p: None
    assert g.gate_git_diff(h, [str(tmp_path / "a.py")]) == ""
    assert g.gate_git_diff(h, None) == ""


def test_git_diff_no_git(monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "which", lambda n: None)
    assert g.gate_git_diff(make_h(), ["/tmp/a.py"]) == ""


def test_git_diff_subprocess_error_and_truncate(monkeypatch, tmp_path):
    import shutil
    monkeypatch.setattr(shutil, "which", lambda n: "/usr/bin/git")
    h = make_h()
    h._gate_repo_for_path = lambda p: str(tmp_path)
    calls = []

    def boom(*a, **k):
        calls.append(a)
        raise OSError("x")
    h.subprocess = types.SimpleNamespace(run=boom)
    assert g.gate_git_diff(h, [str(tmp_path / "a.py")]) == ""
    assert len(calls) == 2  # diff then --no-index fallback

    h.subprocess = types.SimpleNamespace(
        run=lambda *a, **k: types.SimpleNamespace(stdout="z" * 20000))
    assert len(g.gate_git_diff(h, [str(tmp_path / "a.py")])) == 14000


# ---- review_call
def _which(names):
    return lambda n: ("/bin/" + n) if n in names else None


def _run_factory(results, calls):
    def run(cmd, **k):
        calls.append((cmd, k))
        r = results[cmd[0]]
        if isinstance(r, BaseException):
            raise r
        return types.SimpleNamespace(stdout=r[0], stderr=r[1] if len(r) > 1 else "")
    return run


def test_review_codex_success(monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "which", _which({"codex", "claude"}))
    h = make_h()
    calls = []
    h.subprocess = types.SimpleNamespace(TimeoutExpired=subprocess.TimeoutExpired,
                                         run=_run_factory({"codex": ("\x1b[1mhello\x1b[0m\n",)}, calls))
    assert g.gate_review_call(h, "p", timeout=7) == "hello"
    assert calls[0][1]["timeout"] == 7 and calls[0][1]["input"] == "p"
    assert len(calls) == 1


def test_review_codex_fail_falls_to_claude(monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "which", _which({"codex", "claude"}))
    h = make_h()
    calls = []
    h.subprocess = types.SimpleNamespace(
        TimeoutExpired=subprocess.TimeoutExpired,
        run=_run_factory({"codex": RuntimeError("bad"), "claude": ("A" * 7000,)}, calls))
    out = g.gate_review_call(h, "p")
    assert out == "A" * 6000
    assert any("codex err: bad" in m for m, _ in h.logs)


def test_review_timeouts_return_empty(monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "which", _which({"codex", "claude"}))
    h = make_h()
    te = subprocess.TimeoutExpired("x", 3)
    h.subprocess = types.SimpleNamespace(TimeoutExpired=subprocess.TimeoutExpired,
                                         run=_run_factory({"codex": te, "claude": te}, []))
    assert g.gate_review_call(h, "p", timeout=3) == ""
    msgs = [m for m, _ in h.logs]
    assert "REVIEW_GATE_V1 codex timeout 3s" in msgs
    assert "REVIEW_GATE_V1 claude timeout 3s" in msgs


def test_review_claude_not_logged_in(monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "which", _which({"claude"}))
    h = make_h()
    h.subprocess = types.SimpleNamespace(
        TimeoutExpired=subprocess.TimeoutExpired,
        run=_run_factory({"claude": ("text", "Please run /login")}, []))
    assert g.gate_review_call(h, "p") == ""


def test_review_no_tools(monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "which", lambda n: None)
    assert g.gate_review_call(make_h(), "p") == ""


# ---- wrappers
def test_wrapper_timeout_forwarding(monkeypatch):
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
    assert "def _gate_review_call(prompt, timeout=60):" in src
    assert "return _gate_review_call_core(sys.modules[__name__], prompt, timeout=timeout)" in src
    seen = {}

    def fake(h, p, timeout=60):
        seen.update(h=h, p=p, t=timeout)
        return "r"
    monkeypatch.setattr(g, "gate_review_call", fake)

    def wrapper(prompt, timeout=60):
        return g.gate_review_call(sys.modules[__name__], prompt, timeout=timeout)
    assert wrapper("q", timeout=9) == "r"
    assert seen["t"] == 9 and seen["p"] == "q"


@pytest.mark.parametrize("name,core", [
    ("_review_blocked", "review_blocked"), ("_gate_mode", "gate_mode"),
    ("_gate_traj_json", "gate_traj_json"), ("_gate_cmd_text", "gate_cmd_text"),
    ("_gate_test_evidence", "gate_test_evidence"), ("_gate_touched_paths", "gate_touched_paths"),
    ("_gate_repo_for_path", "gate_repo_for_path"), ("_gate_git_diff", "gate_git_diff"),
    ("_gate_review_call", "gate_review_call")])
def test_wrappers_present_in_harness(name, core):
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
    assert "from gama_gate_v1 import %s as %s_core" % (core, name) in src
    assert "def %s(" % name in src
    assert "%s_core(sys.modules[__name__]" % name in src
