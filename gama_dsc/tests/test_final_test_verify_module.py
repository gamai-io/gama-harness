# -*- coding: utf-8 -*-
"""Offline characterization tests for extracted gama_final_test_verify + harness wrappers."""
import os
import re
import subprocess
import types

import pytest

import gama_final_test_verify as ftv
import gama_harness as g


def _touch(p, text=""):
    os.makedirs(os.path.dirname(str(p)), exist_ok=True)
    with open(str(p), "w") as f:
        f.write(text)
    return str(p)


class FakeTime:
    def __init__(self):
        self.t = 100.0

    def time(self):
        self.t += 1.0
        return self.t


class FakePopen:
    last = None
    rc = 0
    so = ""
    se = ""
    raise_timeout = False
    raise_init = None

    def __init__(self, argv, **kw):
        if FakePopen.raise_init:
            raise FakePopen.raise_init
        self.argv, self.kw = argv, kw
        self.pid = 4242
        self.returncode = FakePopen.rc
        self.killed = False
        self.calls = 0
        FakePopen.last = self

    def communicate(self, timeout=None):
        self.calls += 1
        self.timeout = timeout if self.calls == 1 else getattr(self, "timeout", timeout)
        if FakePopen.raise_timeout and self.calls == 1:
            raise subprocess.TimeoutExpired("x", timeout)
        return FakePopen.so, FakePopen.se

    def kill(self):
        self.killed = True


@pytest.fixture
def popen(monkeypatch):
    FakePopen.last = None
    FakePopen.rc, FakePopen.so, FakePopen.se = 0, "", ""
    FakePopen.raise_timeout = False
    FakePopen.raise_init = None
    sub = types.SimpleNamespace(Popen=FakePopen, TimeoutExpired=subprocess.TimeoutExpired,
                                PIPE=subprocess.PIPE)
    monkeypatch.setattr(os, "killpg", lambda *a, **k: None)
    monkeypatch.setattr(os, "getpgid", lambda pid: pid)
    return types.SimpleNamespace(os=os, _re=re, subprocess=sub, time=FakeTime())


# ---------- ftv_test_files ----------

def test_test_files_root_and_tests_dir(tmp_path):
    _touch(tmp_path / "test_a.py")
    _touch(tmp_path / "b_test.py")
    _touch(tmp_path / "other.py")
    _touch(tmp_path / "tests" / "test_c.py")
    _touch(tmp_path / "test" / "x_test.py")
    h = types.SimpleNamespace(_FTV_TEST_RE=g._FTV_TEST_RE, os=os)
    out = ftv.ftv_test_files(h, str(tmp_path))
    names = [os.path.basename(x) for x in out]
    assert "test_a.py" in names and "b_test.py" in names
    assert "test_c.py" in names and "x_test.py" in names
    assert "other.py" not in names


def test_test_files_deep_two_levels_and_skipped_dirs(tmp_path):
    _touch(tmp_path / "tests" / "unit" / "test_u.py")
    _touch(tmp_path / "tests" / "unit" / "deeper" / "test_d.py")
    _touch(tmp_path / "tests" / "unit" / "deeper" / "evenmore" / "test_e.py")
    _touch(tmp_path / "tests" / "unit" / "deeper" / "evenmore" / "most" / "test_f.py")
    _touch(tmp_path / "tests" / "node_modules" / "test_n.py")
    h = types.SimpleNamespace(_FTV_TEST_RE=g._FTV_TEST_RE, os=os)
    names = [os.path.basename(x) for x in ftv.ftv_test_files(h, str(tmp_path))]
    assert "test_u.py" in names and "test_d.py" in names
    # directory loop processes files at depth 2, then prunes deeper subdirs
    assert "test_e.py" in names
    assert "test_f.py" not in names and "test_n.py" not in names


def test_test_files_limit_returns_early(tmp_path):
    _touch(tmp_path / "test_root_a.py")
    _touch(tmp_path / "test_root_b.py")
    _touch(tmp_path / "tests" / "test_sub.py")
    h = types.SimpleNamespace(_FTV_TEST_RE=g._FTV_TEST_RE, os=os)
    out = ftv.ftv_test_files(h, str(tmp_path), limit=1)
    # limit is checked after each directory scan; root already exceeds it, so tests/ is skipped
    assert len(out) == 2 and all("tests" not in x.split(os.sep)[-2:-1] for x in out)


def test_test_files_missing_root_empty(tmp_path):
    h = types.SimpleNamespace(_FTV_TEST_RE=g._FTV_TEST_RE, os=os)
    assert ftv.ftv_test_files(h, str(tmp_path / "nope")) == []


def test_test_files_uses_live_re_seam(tmp_path, monkeypatch):
    _touch(tmp_path / "spec_x.py")
    _touch(tmp_path / "test_y.py")
    assert [os.path.basename(x) for x in g._ftv_test_files(str(tmp_path))] == ["test_y.py"]
    monkeypatch.setattr(g, "_FTV_TEST_RE", re.compile(r"^spec_.*\.py$"))
    assert [os.path.basename(x) for x in g._ftv_test_files(str(tmp_path))] == ["spec_x.py"]


# ---------- ftv_run ----------

def test_run_success_result_and_env(popen, monkeypatch):
    monkeypatch.setenv("PYTEST_ADDOPTS", "-x")
    monkeypatch.setenv("HOME", "/h")
    monkeypatch.delenv("GOCACHE", raising=False)
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    FakePopen.so = "3 passed in 0.1s\n"
    r = ftv.ftv_run(popen, ["pytest", "-q"], "/cwd", "pytest", "python", 30, env_extra={"A": 1})
    p = FakePopen.last
    assert p.argv == ["pytest", "-q"]
    assert p.kw["cwd"] == "/cwd" and p.kw["start_new_session"] is True and p.kw["text"] is True
    env = p.kw["env"]
    assert env["CI"] == "1" and env["PYTHONDONTWRITEBYTECODE"] == "1"
    assert "PYTEST_ADDOPTS" not in env and env["A"] == "1"
    assert env["XDG_CACHE_HOME"] == os.path.join("/h", ".cache")
    assert env["GOCACHE"] == os.path.join("/tmp", "gocache-ftv")
    assert p.timeout == 30
    assert r["ok"] is True and r["cmd"] == "pytest" and r["lang"] == "python"
    assert r["rc"] == 0 and r["out"] == "3 passed in 0.1s" and r["n_files"] == 0


def test_run_home_fallback(popen, monkeypatch):
    monkeypatch.setenv("HOME", "")
    ftv.ftv_run(popen, ["x"], ".", "x", "python", 5)
    assert FakePopen.last.kw["env"]["HOME"] == os.path.expanduser("~")


def test_run_stderr_appended_and_truncated(popen):
    FakePopen.so, FakePopen.se = "o" * 2000, "ERR"
    r = ftv.ftv_run(popen, ["x"], ".", "x", "python", 5)
    assert len(r["out"]) == 1200 and r["out"].endswith("\nERR")


@pytest.mark.parametrize("out,ok", [
    ("1 failed, 2 passed", False),
    ("--- FAIL: TestX", False),
    ("no tests ran in 0.0s", False),
    ("panic: boom", False),
    ("ok  pkg 0.1s", True),
])
def test_run_rc0_negative_markers(popen, out, ok):
    FakePopen.rc, FakePopen.so = 0, out
    assert ftv.ftv_run(popen, ["x"], ".", "x", "python", 5)["ok"] is ok


def test_run_nonzero_rc_not_ok(popen):
    FakePopen.rc, FakePopen.so = 1, "something"
    r = ftv.ftv_run(popen, ["x"], ".", "x", "python", 5)
    assert r["ok"] is False and r["rc"] == 1


def test_run_infra_skipped(popen):
    FakePopen.rc, FakePopen.so = 1, "dial tcp: lookup proxy"
    r = ftv.ftv_run(popen, ["go", "test"], ".", "go test", "go", 5)
    assert r["ok"] is None and r["skipped"] == "infra" and r["rc"] == 1


def test_run_infra_with_real_failure_not_skipped(popen):
    FakePopen.rc, FakePopen.so = 1, "go: downloading x\n--- FAIL: TestA"
    r = ftv.ftv_run(popen, ["go", "test"], ".", "go test", "go", 5)
    assert r["ok"] is False and "skipped" not in r


def test_run_timeout(popen):
    FakePopen.raise_timeout = True
    r = ftv.ftv_run(popen, ["x"], ".", "lbl", "python", 7)
    assert r == {"ok": False, "timeout": True, "cmd": "lbl", "lang": "python", "rc": None,
                 "out": "timeout 7s", "n_files": 0, "sec": 7}


def test_run_popen_exception(popen):
    FakePopen.raise_init = FileNotFoundError("nope")
    r = ftv.ftv_run(popen, ["zzz"], ".", "lbl", "rust", 5)
    assert r["ok"] is False and r["rc"] is None and r["out"].startswith("greska: ")
    assert "nope" in r["out"] and r["lang"] == "rust"


def test_run_wrapper_forwards(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_ftv_run_core",
                        lambda h, *a, **k: seen.update(h=h, a=a, k=k) or {"ok": True})
    assert g._ftv_run(["a"], "/c", "l", "python", 9, env_extra={"X": "1"}) == {"ok": True}
    assert seen["h"] is g
    assert seen["a"] == (["a"], "/c", "l", "python", 9) and seen["k"] == {"env_extra": {"X": "1"}}


# ---------- ftv_failures ----------

def test_failures_parse():
    h = types.SimpleNamespace(_re=re)
    out = ("FAILED tests/a.py::t1 - assert 1\n  ERROR tests/b.py::t2\nPASSED x\n"
           "FAILED tests/a.py::t1 - dup\nFAILED\n3 failed")
    assert ftv.ftv_failures(h, out) == {"tests/a.py::t1", "tests/b.py::t2"}


def test_failures_none_and_empty():
    h = types.SimpleNamespace(_re=re)
    assert ftv.ftv_failures(h, None) == set()
    assert ftv.ftv_failures(h, "") == set()


def test_failures_wrapper_live():
    assert g._ftv_failures("ERROR a.py::x\nok") == {"a.py::x"}


# ---------- ftv_baseline ----------

class StashSub:
    def __init__(self, rcs):
        self.rcs = dict(rcs)
        self.calls = []

    def run(self, argv, **kw):
        self.calls.append(argv)
        key = argv[1] + (" " + argv[2] if argv[1] == "stash" else "")
        rc = self.rcs.get(key, 0)
        return types.SimpleNamespace(returncode=rc, stdout="", stderr="boom")


def _bh(tmp_path, rcs=None, run_out="FAILED t.py::a\n", logs=None):
    runs = []
    logs = [] if logs is None else logs

    def fake_run(argv, cwd, label, lang, timeout, env_extra=None):
        runs.append((argv, cwd, label, lang, timeout))
        return {"out": run_out}
    sub = StashSub(rcs or {})
    h = types.SimpleNamespace(
        _ftv_failures=lambda t: ftv.ftv_failures(types.SimpleNamespace(_re=re), t),
        _ftv_run=fake_run, _re=re, log=lambda m, lvl="info": logs.append((m, lvl)),
        os=os, subprocess=sub)
    return h, sub, runs, logs


def test_baseline_no_git_dir(tmp_path):
    h, sub, runs, _ = _bh(tmp_path)
    assert ftv.ftv_baseline(h, str(tmp_path), "py", ["t.py"]) == (None, False)
    assert sub.calls == [] and runs == []


def test_baseline_success_stash_and_pop(tmp_path):
    os.makedirs(tmp_path / ".git")
    h, sub, runs, logs = _bh(tmp_path)
    r = ftv.ftv_baseline(h, str(tmp_path), "PY", ["t.py", "u.py"], timeout=77)
    assert r == ({"t.py::a"}, True)
    assert [c[:3] for c in sub.calls] == [["git", "stash", "push"], ["git", "stash", "pop"]]
    argv, cwd, label, lang, to = runs[0]
    assert argv == ["PY", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--maxfail=40", "t.py", "u.py"]
    assert (cwd, label, lang, to) == (str(tmp_path), "pytest baseline", "python", 77)
    assert logs == []


def test_baseline_stash_push_fails_touches_nothing(tmp_path):
    os.makedirs(tmp_path / ".git")
    h, sub, runs, _ = _bh(tmp_path, {"stash push": 1})
    assert ftv.ftv_baseline(h, str(tmp_path), "py", []) == (None, False)
    assert len(sub.calls) == 1 and runs == []


def test_baseline_pop_fail_apply_ok_drops(tmp_path):
    os.makedirs(tmp_path / ".git")
    h, sub, runs, logs = _bh(tmp_path, {"stash pop": 1})
    assert ftv.ftv_baseline(h, str(tmp_path), "py", ["t.py"])[1] is True
    assert [c[2] for c in sub.calls] == ["push", "pop", "apply", "drop"]
    assert logs[0][1] == "warn" and "FTV_STASH_RESTORE_V1" in logs[0][0]


def test_baseline_pop_and_apply_fail_logs_error(tmp_path):
    os.makedirs(tmp_path / ".git")
    h, sub, runs, logs = _bh(tmp_path, {"stash pop": 1, "stash apply": 1})
    assert ftv.ftv_baseline(h, str(tmp_path), "py", ["t.py"])[1] is True
    assert [c[2] for c in sub.calls] == ["push", "pop", "apply"]
    assert logs[-1][1] == "error" and "NIJE VRACEN" in logs[-1][0]


def test_baseline_run_raises_still_restores(tmp_path):
    os.makedirs(tmp_path / ".git")
    h, sub, runs, logs = _bh(tmp_path)

    def boom(*a, **k):
        raise RuntimeError("kaboom")
    h._ftv_run = boom
    assert ftv.ftv_baseline(h, str(tmp_path), "py", ["t.py"]) == (None, False)
    assert [c[2] for c in sub.calls] == ["push", "pop"]
    assert any("FTV_BASELINE_DELTA_V1 skip" in m for m, _ in logs)


def test_baseline_wrapper_forwards(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_ftv_baseline_core",
                        lambda h, *a, **k: seen.update(h=h, a=a, k=k) or ({"x"}, True))
    assert g._ftv_baseline("/d", "py", ["a"], timeout=5) == ({"x"}, True)
    assert seen["h"] is g and seen["a"] == ("/d", "py", ["a"]) and seen["k"] == {"timeout": 5}
    g._ftv_baseline("/d", "py", ["a"])
    assert seen["k"] == {"timeout": 150}


# ---------- ftv_project_root ----------

H_OS = types.SimpleNamespace(os=os)


@pytest.mark.parametrize("marker", ["pyproject.toml", "setup.py", "setup.cfg", "go.mod",
                                    "package.json", "Cargo.toml", "Makefile", "tox.ini"])
def test_project_root_marker_walks_up(tmp_path, marker):
    _touch(tmp_path / marker)
    sub = tmp_path / "src" / "pkg"
    os.makedirs(sub)
    assert ftv.ftv_project_root(H_OS, str(sub)) == str(tmp_path)


def test_project_root_tests_dir_marker(tmp_path):
    os.makedirs(tmp_path / "tests")
    os.makedirs(tmp_path / "src")
    assert ftv.ftv_project_root(H_OS, str(tmp_path / "src")) == str(tmp_path)


def test_project_root_start_itself(tmp_path):
    _touch(tmp_path / "pyproject.toml")
    assert ftv.ftv_project_root(H_OS, str(tmp_path)) == str(tmp_path)


def test_project_root_no_marker_returns_start(tmp_path):
    d = tmp_path / "a" / "b"
    os.makedirs(d)
    # guard against markers in real ancestors: only 4 levels are searched
    start = str(d)
    res = ftv.ftv_project_root(H_OS, start)
    assert res == start or os.path.isdir(res)


def test_project_root_max_four_levels(tmp_path):
    _touch(tmp_path / "pyproject.toml")
    deep = tmp_path / "a" / "b" / "c" / "d" / "e"
    os.makedirs(deep)
    # 5 levels below root: iterations check e,d,c,b -> root is not reached
    assert ftv.ftv_project_root(H_OS, str(deep)) == str(deep)
    assert ftv.ftv_project_root(H_OS, str(deep.parent)) == str(deep.parent)
    # one level below root: iterations check a then root -> marker found
    assert ftv.ftv_project_root(H_OS, str(tmp_path / "a")) == str(tmp_path)


def test_project_root_none_start_uses_cwd(tmp_path, monkeypatch):
    _touch(tmp_path / "pyproject.toml")
    monkeypatch.chdir(tmp_path)
    assert ftv.ftv_project_root(H_OS, None) == os.path.abspath(str(tmp_path))
    assert g._ftv_project_root(None) == os.path.abspath(str(tmp_path))


# ---------- ftv_agent_full_run ----------

def _h_full():
    return types.SimpleNamespace(_FTV_FULL_RUN_RE=g._FTV_FULL_RUN_RE,
                                 _last_write_idx=g._last_write_idx, _re=re)


def _w():
    return {"tool": "fs_write", "ok": True, "args": {"path": "a.py"}}


def _r(cmd, out="5 passed in 1s", **kw):
    d = {"tool": "run", "ok": True, "args": {"cmd": cmd}, "out_tail": out}
    d.update(kw)
    return d


def test_full_run_matches_after_write():
    res = ftv.ftv_agent_full_run(_h_full(), [_w(), _r("pytest -q")])
    assert res == ("pytest -q", "5 passed in 1s")


def test_full_run_no_write_returns_none():
    assert ftv.ftv_agent_full_run(_h_full(), [_r("pytest")]) is None
    assert ftv.ftv_agent_full_run(_h_full(), None) is None


def test_full_run_before_write_ignored():
    assert ftv.ftv_agent_full_run(_h_full(), [_r("pytest"), _w()]) is None


@pytest.mark.parametrize("cmd", ["pytest -k foo", "pytest tests/a.py::t", "pytest --lf",
                                 "pytest tests/test_a.py", "echo hi"])
def test_full_run_subsets_rejected(cmd):
    assert ftv.ftv_agent_full_run(_h_full(), [_w(), _r(cmd)]) is None


@pytest.mark.parametrize("cmd", ["python -m pytest", "npm test", "go test ./...", "cargo test",
                                 "cd x && pytest -q", "yarn test"])
def test_full_run_accepts_variants(cmd):
    assert ftv.ftv_agent_full_run(_h_full(), [_w(), _r(cmd)])[0] == cmd


def test_full_run_failed_output_rejected():
    assert ftv.ftv_agent_full_run(_h_full(), [_w(), _r("pytest", "2 failed, 3 passed")]) is None
    assert ftv.ftv_agent_full_run(_h_full(), [_w(), _r("pytest", "collected")]) is None
    assert ftv.ftv_agent_full_run(_h_full(), [_w(), _r("pytest", "5 passed", rc=1)]) is None


def test_full_run_rc_line_in_output_overrides():
    assert ftv.ftv_agent_full_run(_h_full(), [_w(), _r("pytest", "5 passed\nrc=2\n")]) is None
    assert ftv.ftv_agent_full_run(_h_full(), [_w(), _r("pytest", "5 passed\nrc=0\n", rc=3)]) is not None


def test_full_run_test_run_without_cmd():
    t = {"tool": "test_run", "ok": True, "args": {}, "out_tail_n": "ok  pkg 0.1s ", "rc": 0}
    res = ftv.ftv_agent_full_run(_h_full(), [_w(), t])
    assert res[0] == "test_run" and res[1] == "ok  pkg 0.1s "


def test_full_run_skips_not_ok_and_bad_entries():
    bad = _r("pytest")
    bad["ok"] = False
    assert ftv.ftv_agent_full_run(_h_full(), [_w(), "x", bad, {"tool": "fs_read", "ok": True}]) is None
    assert ftv.ftv_agent_full_run(_h_full(), [_w(), bad, _r("pytest")]) is not None


def test_full_run_live_regex_seam(monkeypatch):
    traj = [_w(), _r("mytest")]
    assert g._ftv_agent_full_run(traj) is None
    monkeypatch.setattr(g, "_FTV_FULL_RUN_RE", re.compile(r"^mytest$"))
    assert g._ftv_agent_full_run(traj)[0] == "mytest"


def test_full_run_live_last_write_seam(monkeypatch):
    monkeypatch.setattr(g, "_last_write_idx", lambda t: -1)
    assert g._ftv_agent_full_run([_w(), _r("pytest")]) is None


def test_full_run_wrapper_delegates(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_ftv_agent_full_run_core",
                        lambda h, t: seen.update(h=h, t=t) or ("c", "o"))
    assert g._ftv_agent_full_run([1]) == ("c", "o") and seen == {"h": g, "t": [1]}


# ---------- ftv_none ----------

def test_none_logs_and_returns_none():
    logs = []
    h = types.SimpleNamespace(log=lambda m, lvl="info": logs.append((m, lvl)))
    assert ftv.ftv_none(h, "r" * 100, sid="s" * 50) is None
    assert logs == [("FTV_NONE: %s sid=%s" % ("r" * 80, "s" * 30), "warn")]


def test_none_sid_default_and_log_failure():
    logs = []
    h = types.SimpleNamespace(log=lambda m, lvl="info": logs.append(m))
    ftv.ftv_none(h, "early")
    assert logs == ["FTV_NONE: early sid="]

    def bad(*a, **k):
        raise RuntimeError("x")
    assert ftv.ftv_none(types.SimpleNamespace(log=bad), "early", "s") is None


def test_none_wrapper_forwards_sid(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_ftv_none_core",
                        lambda h, r, sid=None: seen.update(h=h, r=r, sid=sid))
    g._ftv_none("why", "SID")
    assert seen == {"h": g, "r": "why", "sid": "SID"}
    g._ftv_none("why")
    assert seen["sid"] is None


def test_none_live_log_seam(monkeypatch):
    logs = []
    monkeypatch.setattr(g, "log", lambda m, lvl="info": logs.append((m, lvl)))
    assert g._ftv_none("early", "abc") is None
    assert logs == [("FTV_NONE: early sid=abc", "warn")]


def test_wrapper_test_files_forwards_limit(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_ftv_test_files_core",
                        lambda h, root, limit=60: seen.update(h=h, root=root, limit=limit) or ["x"])
    assert g._ftv_test_files("/r", limit=3) == ["x"]
    assert seen == {"h": g, "root": "/r", "limit": 3}
    g._ftv_test_files("/r")
    assert seen["limit"] == 60


def test_wrapper_project_root_delegates(monkeypatch):
    monkeypatch.setattr(g, "_ftv_project_root_core", lambda h, s: ("R", h is g, s))
    assert g._ftv_project_root("s") == ("R", True, "s")
