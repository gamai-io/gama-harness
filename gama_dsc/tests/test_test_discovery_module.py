"""Offline characterization tests for gama_test_discovery and harness wrappers
g._repo_loop_state, g._tests_for_path, g._pytest_failures."""
import os
import re
import subprocess
import sys
import types

import pytest

import gama_test_discovery as td
import gama_harness as g


def _ns(**kw):
    d = dict(os=os, subprocess=subprocess, sys=sys, _RE_TEST_CMD=re.compile(r"pytest|unittest"))
    d.update(kw)
    return types.SimpleNamespace(**d)


def _touch(root, rel, text=""):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return p


# ---------------------------------------------------------------- repo_loop_state

def test_loop_state_empty_and_none():
    assert td.repo_loop_state(_ns(), None) == (-1, None, "")
    assert td.repo_loop_state(_ns(), []) == (-1, None, "")


def test_loop_state_ignores_invalid_entries():
    traj = ["x", 5, None, {"tool": "read", "args": {"cmd": "pytest"}}, {"args": {"cmd": "pytest"}}]
    assert td.repo_loop_state(_ns(), traj) == (-1, None, "")


def test_loop_state_matches_regex_and_returns_last():
    traj = [
        {"tool": "run", "args": {"cmd": "pytest a"}, "rc": 1, "out_tail": "boom"},
        {"tool": "bash", "args": {"command": "ls"}, "rc": 0},
        {"tool": "shell", "args": {"command": "python -m unittest"}, "rc": 0, "out_tail": "ok"},
    ]
    assert td.repo_loop_state(_ns(), traj) == (2, 0, "ok")


def test_loop_state_cmd_key_precedence_and_none_args():
    traj = [
        {"tool": "exec", "args": None, "rc": 3},
        {"tool": "gamashell", "args": {"cmd": "pytest", "command": "ls"}, "rc": 2, "out_tail": "t"},
    ]
    assert td.repo_loop_state(_ns(), traj) == (1, 2, "t")


def test_loop_state_test_run_tool_always_counts():
    traj = [{"tool": "test_run", "rc": 5, "out_tail_n": "nn", "out_tail": "oo"}]
    assert td.repo_loop_state(_ns(), traj) == (0, 5, "nn")


def test_loop_state_out_tail_fallback_and_none():
    traj = [{"tool": "test_run", "rc": None}]
    assert td.repo_loop_state(_ns(), traj) == (0, None, "")
    traj = [{"tool": "sandbox_shell", "args": {"cmd": "pytest"}, "rc": 1, "out_tail": "z"}]
    assert td.repo_loop_state(_ns(), traj) == (0, 1, "z")


def test_loop_state_uses_harness_regex():
    traj = [{"tool": "run", "args": {"cmd": "foo"}, "rc": 0}]
    assert td.repo_loop_state(_ns(), traj)[0] == -1
    assert td.repo_loop_state(_ns(_RE_TEST_CMD=re.compile("foo")), traj)[0] == 0


def test_wrapper_repo_loop_state(monkeypatch):
    monkeypatch.setattr(g, "_RE_TEST_CMD", re.compile("MAGICTEST"))
    traj = [{"tool": "run", "args": {"cmd": "MAGICTEST x"}, "rc": 4, "out_tail": "tl"}]
    assert g._repo_loop_state(traj) == (0, 4, "tl")
    assert g._repo_loop_state([]) == (-1, None, "")


# ---------------------------------------------------------------- tests_for_path

def test_tfp_falsy_and_non_py(tmp_path):
    h = _ns()
    assert td.tests_for_path(h, "", "a.py") == []
    assert td.tests_for_path(h, str(tmp_path), "") == []
    assert td.tests_for_path(h, None, "a.py") == []
    assert td.tests_for_path(h, str(tmp_path), "a.js") == []
    assert td.tests_for_path(h, str(tmp_path), "README") == []


def test_tfp_nonexistent(tmp_path):
    assert td.tests_for_path(_ns(), str(tmp_path), "pkg/nothing.py") == []


def test_tfp_root_conventions(tmp_path):
    _touch(tmp_path, "tests/test_foo.py")
    _touch(tmp_path, "test/test_foo.py")
    out = td.tests_for_path(_ns(), str(tmp_path), "foo.py", limit=10)
    assert out[:2] == ["tests/test_foo.py", "test/test_foo.py"] or set(out[:2]) == {"tests/test_foo.py", "test/test_foo.py"}
    assert len(set(out)) == len(out)


def test_tfp_sibling_and_subtests(tmp_path):
    _touch(tmp_path, "pkg/test_bar.py")
    _touch(tmp_path, "pkg/tests/test_bar.py")
    out = td.tests_for_path(_ns(), str(tmp_path), "pkg/bar.py", limit=10)
    assert out[0] == "pkg/test_bar.py"
    assert out[1] == "pkg/tests/test_bar.py"


def test_tfp_root_level_test_file(tmp_path):
    _touch(tmp_path, "test_foo.py")
    assert td.tests_for_path(_ns(), str(tmp_path), "foo.py") == ["test_foo.py"]


def test_tfp_absolute_equals_relative(tmp_path):
    _touch(tmp_path, "pkg/tests/test_bar.py")
    _touch(tmp_path, "pkg/bar.py")
    rel = td.tests_for_path(_ns(), str(tmp_path), "pkg/bar.py")
    ab = td.tests_for_path(_ns(), str(tmp_path), str(tmp_path / "pkg" / "bar.py"))
    assert rel == ab == ["pkg/tests/test_bar.py"]


def test_tfp_limit_slicing(tmp_path):
    for d in ("tests", "test", "testing"):
        _touch(tmp_path, "%s/test_foo.py" % d)
    assert len(td.tests_for_path(_ns(), str(tmp_path), "foo.py", limit=1)) == 1
    assert len(td.tests_for_path(_ns(), str(tmp_path), "foo.py", limit=2)) == 2
    assert len(td.tests_for_path(_ns(), str(tmp_path), "foo.py", limit=0)) == 0
    assert len(td.tests_for_path(_ns(), str(tmp_path), "foo.py", limit=10)) == 3


def test_tfp_walk_finds_deeper_prefers_tests_dir(tmp_path):
    _touch(tmp_path, "a/b/test_qux_extra.py")
    _touch(tmp_path, "a/tests/test_qux_more.py")
    out = td.tests_for_path(_ns(), str(tmp_path), "qux.py", limit=5)
    assert out[0] == os.path.join("a", "tests", "test_qux_more.py")
    assert os.path.join("a", "b", "test_qux_extra.py") in out


def test_tfp_skips_docs_and_hidden(tmp_path):
    _touch(tmp_path, "docs/test_zed.py")
    _touch(tmp_path, ".hidden/test_zed.py")
    _touch(tmp_path, "node_modules/test_zed.py")
    assert td.tests_for_path(_ns(), str(tmp_path), "zed.py") == []


def test_tfp_import_grep_finds_test(tmp_path):
    _touch(tmp_path, "tests/test_other.py", "from pkg.mod import f\n")
    _touch(tmp_path, "tests/test_unrelated.py", "import os\n")
    out = td.tests_for_path(_ns(), str(tmp_path), "pkg/mod.py", limit=5)
    assert out == [os.path.join("tests", "test_other.py")]


def test_tfp_exception_returns_empty():
    class Boom:
        @property
        def os(self):
            raise RuntimeError("x")
    with pytest.raises(RuntimeError):
        td.tests_for_path(Boom(), "/r", "a.py")


def test_wrapper_tests_for_path_forwards_limit(tmp_path, monkeypatch):
    for d in ("tests", "test", "testing"):
        _touch(tmp_path, "%s/test_foo.py" % d)
    assert len(g._tests_for_path(str(tmp_path), "foo.py")) == 3
    assert len(g._tests_for_path(str(tmp_path), "foo.py", limit=1)) == 1
    seen = {}

    def fake(h, repo, path, limit=3):
        seen.update(h=h, repo=repo, path=path, limit=limit)
        return ["sentinel"]
    monkeypatch.setattr(g, "_tests_for_path_core", fake)
    assert g._tests_for_path("R", "p.py", limit=7) == ["sentinel"]
    assert seen["limit"] == 7 and seen["repo"] == "R" and seen["h"] is sys.modules[g.__name__]


# ---------------------------------------------------------------- pytest_failures

class _Run:
    def __init__(self, rc=0, out="", err=""):
        self.returncode, self.stdout, self.stderr = rc, out, err


def _fake_sub(result=None, exc=None, calls=None):
    def run(cmd, **kw):
        if calls is not None:
            calls.append((cmd, kw))
        if exc:
            raise exc
        return result
    return types.SimpleNamespace(run=run)


def test_pf_parses_failed_and_error_lines(tmp_path):
    out = "..F\nFAILED t/test_a.py::test_x - assert 1\nERROR t/test_b.py::test_y\nnoise\n2 failed in 0.1s\n"
    h = _ns(subprocess=_fake_sub(_Run(1, out)), sys=types.SimpleNamespace(executable="/py"))
    rc, fails, tail = td.pytest_failures(h, str(tmp_path), ["t/test_a.py"])
    assert rc == 1
    assert fails == ["FAILED t/test_a.py::test_x - assert 1", "ERROR t/test_b.py::test_y"]
    assert tail.splitlines()[-1] == "2 failed in 0.1s"


def test_pf_caps_failures_and_truncates(tmp_path):
    out = "\n".join("FAILED t::t%d %s" % (i, "x" * 300) for i in range(12))
    h = _ns(subprocess=_fake_sub(_Run(1, out)), sys=types.SimpleNamespace(executable="/py"))
    rc, fails, tail = td.pytest_failures(h, str(tmp_path), ["a"])
    assert len(fails) == 8 and all(len(f) <= 160 for f in fails)
    assert len(tail) <= 300


def test_pf_success_rc0(tmp_path):
    h = _ns(subprocess=_fake_sub(_Run(0, "3 passed in 0.01s\n", "")), sys=types.SimpleNamespace(executable="/py"))
    assert td.pytest_failures(h, str(tmp_path), ["a"]) == (0, [], "3 passed in 0.01s")


def test_pf_stderr_included(tmp_path):
    h = _ns(subprocess=_fake_sub(_Run(2, "", "ERROR collecting x\n")), sys=types.SimpleNamespace(executable="/py"))
    rc, fails, tail = td.pytest_failures(h, str(tmp_path), ["a"])
    assert rc == 2 and fails == ["ERROR collecting x"]


def test_pf_command_env_and_kwargs(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_REGRESSION_PY", raising=False)
    monkeypatch.setenv("PYTHONPATH", "/extra")
    (tmp_path / "src").mkdir()
    calls = []
    h = _ns(subprocess=_fake_sub(_Run(0, "ok"), calls=calls), sys=types.SimpleNamespace(executable="/fake/py"))
    td.pytest_failures(h, str(tmp_path), ["a.py", "b.py"], timeout=17)
    cmd, kw = calls[0]
    assert cmd == ["/fake/py", "-m", "pytest", "-q", "--tb=no", "-rf", "-p", "no:cacheprovider", "a.py", "b.py"]
    assert kw["timeout"] == 17 and kw["cwd"] == str(tmp_path)
    assert kw["capture_output"] is True and kw["text"] is True
    pp = kw["env"]["PYTHONPATH"].split(os.pathsep)
    assert pp == [str(tmp_path), str(tmp_path / "src"), "/extra"]
    assert kw["env"]["PYTHONDONTWRITEBYTECODE"] == "1"


def test_pf_env_override_python(tmp_path, monkeypatch):
    py = tmp_path / "mypy"
    py.write_text("")
    monkeypatch.setenv("GAMA_REGRESSION_PY", str(py))
    monkeypatch.delenv("PYTHONPATH", raising=False)
    calls = []
    h = _ns(subprocess=_fake_sub(_Run(0, ""), calls=calls), sys=types.SimpleNamespace(executable="/fake/py"))
    td.pytest_failures(h, str(tmp_path), [])
    assert calls[0][0][0] == str(py)
    assert calls[0][0][-1] == "no:cacheprovider"  # empty files -> no extra args
    assert calls[0][1]["env"]["PYTHONPATH"] == str(tmp_path)


def test_pf_timeout_and_exception(tmp_path):
    h = _ns(subprocess=_fake_sub(exc=subprocess.TimeoutExpired("pytest", 1)),
            sys=types.SimpleNamespace(executable="/py"))
    rc, fails, tail = td.pytest_failures(h, str(tmp_path), ["a"])
    assert rc == -1 and fails == [] and "timed out" in tail
    h = _ns(subprocess=_fake_sub(exc=OSError("x" * 500)), sys=types.SimpleNamespace(executable="/py"))
    rc, fails, tail = td.pytest_failures(h, str(tmp_path), ["a"])
    assert (rc, fails) == (-1, []) and len(tail) == 160


def test_pf_none_output(tmp_path):
    h = _ns(subprocess=_fake_sub(_Run(0, None, None)), sys=types.SimpleNamespace(executable="/py"))
    assert td.pytest_failures(h, str(tmp_path), ["a"]) == (0, [], "")


def test_wrapper_pytest_failures_live(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(g.subprocess, "run", lambda cmd, **kw: (calls.append((cmd, kw)), _Run(1, "FAILED a::b\n"))[1])
    monkeypatch.delenv("GAMA_REGRESSION_PY", raising=False)
    rc, fails, tail = g._pytest_failures(str(tmp_path), ["a.py"], timeout=5)
    assert (rc, fails) == (1, ["FAILED a::b"])
    assert calls[0][0][0] == g.sys.executable and calls[0][1]["timeout"] == 5


def test_wrapper_pytest_failures_default_and_forward(monkeypatch):
    seen = {}

    def fake(h, repo, files, timeout=None):
        seen.update(h=h, repo=repo, files=files, timeout=timeout)
        return (9, ["f"], "t")
    monkeypatch.setattr(g, "_pytest_failures_core", fake)
    assert g._pytest_failures("R", ["x"]) == (9, ["f"], "t")
    assert seen["timeout"] == 90 and seen["h"] is sys.modules[g.__name__]
    g._pytest_failures("R", ["x"], timeout=3)
    assert seen["timeout"] == 3


def test_wrapper_repo_loop_state_delegates(monkeypatch):
    monkeypatch.setattr(g, "_repo_loop_state_core", lambda h, traj: ("d", h is sys.modules[g.__name__], traj))
    assert g._repo_loop_state([1]) == ("d", True, [1])
