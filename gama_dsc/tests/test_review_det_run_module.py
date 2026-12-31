"""Characterization tests for gama_review_det_run.review_det_run and harness wrapper (offline)."""
import os
import re
import sys
import types

import gama_review_det_run as m


class FakeShutil:
    def __init__(self, tools=None):
        self.tools = tools or {}

    def which(self, name):
        return self.tools.get(name)


def make_h(target, run, tools=None, count=None):
    calls = []

    def _run(cmd, cwd, timeout=60):
        calls.append((list(cmd), cwd, timeout))
        return run(cmd, cwd, timeout)

    h = types.SimpleNamespace(
        _re=re,
        _review_count_pytest=count or (lambda o: {"passed": 2, "failed": 1, "error": 0, "skipped": 0, "collected": 3}),
        _review_run_tool=_run,
        _review_target=lambda text: target,
        os=os,
        shutil=FakeShutil(tools),
        sys=sys,
    )
    h.calls = calls
    return h


def ok_run(cmd, cwd, timeout):
    return (True, "", "", 0, False)


def test_no_target_degraded():
    h = make_h(None, ok_run)
    r = m.review_det_run(h, "hello")
    assert r["target"] is None
    assert r["degraded"] is True
    assert r["trajectory"] == []
    assert r["tests"] == {"passed": 0, "failed": 0, "error": 0, "skipped": 0, "collected": 0}
    assert r["block"].startswith("DETERMINISTICKI NALAZI:\n- Cilj: nije provjereno")
    assert r["block"].count("nije provjereno") == 5
    assert h.calls == []


def test_py_file_all_ok_no_tools(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("x=1\n")
    h = make_h(str(f), ok_run)
    r = m.review_det_run(h, "t")
    assert r["degraded"] is False
    assert r["target"] == str(f)
    assert "- py_compile: OK" in r["block"]
    assert "- ruff: nije provjereno (nema ruff)" in r["block"]
    assert "- mypy: nije provjereno (nema mypy)" in r["block"]
    assert "- pytest: nije provjereno (nema pytest testova)" in r["block"]
    tr = r["trajectory"]
    assert tr[0] == {"tool": "py_compile", "args": {"target": str(f)}, "ok": True}
    assert tr[1] == {"tool": "ruff", "args": {"target": str(f)}, "ok": False, "not_run": True, "skipped": "not_installed"}
    assert tr[2]["tool"] == "mypy" and tr[2]["skipped"] == "not_installed"
    assert tr[3]["skipped"] == "no_tests"
    assert h.calls[0][0] == [sys.executable, "-m", "py_compile", str(f)]
    assert h.calls[0][1] == str(tmp_path)
    assert h.calls[0][2] == 60


def test_py_compile_fail_and_timeout(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("")
    err = "\n".join("e%d" % i for i in range(20))
    h = make_h(str(f), lambda c, w, t: (False, "", err, 1, False))
    r = m.review_det_run(h, "t")
    assert "- py_compile: FAIL\n  e0\n  e1" in r["block"]
    assert "e11" in r["block"] and "e12" not in r["block"]
    assert r["trajectory"][0]["ok"] is False
    h = make_h(str(f), lambda c, w, t: (False, "", "", -1, True))
    r = m.review_det_run(h, "t")
    assert "- py_compile: TIMEOUT" in r["block"]


def test_py_compile_fail_uses_stdout_when_no_stderr(tmp_path):
    f = tmp_path / "a.pyw"
    f.write_text("")
    h = make_h(str(f), lambda c, w, t: (False, "out-msg", "", 1, False))
    r = m.review_det_run(h, "t")
    assert "FAIL\n  out-msg" in r["block"]


def test_non_py_file(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("")
    h = make_h(str(f), ok_run, tools={"ruff": "/bin/ruff", "mypy": "/bin/mypy"})
    r = m.review_det_run(h, "t")
    assert "- py_compile: nije provjereno (cilj nije .py/dir)" in r["block"]
    assert "- mypy: nije provjereno (cilj nije .py/dir)" in r["block"]
    names = [t["tool"] for t in r["trajectory"]]
    assert names == ["ruff", "pytest"]


def test_dir_compileall_and_cwd(tmp_path):
    h = make_h(str(tmp_path), ok_run)
    r = m.review_det_run(h, "t", timeout=7)
    assert h.calls[0][0] == [sys.executable, "-m", "compileall", "-q", str(tmp_path)]
    assert h.calls[0][1] == str(tmp_path)
    assert h.calls[0][2] == 7
    assert r["trajectory"][0]["args"] == {"target": str(tmp_path), "mode": "compileall"}


def test_ruff_parsing_and_timeout(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("")
    out = "\n".join(["a.py:1:2: F401 x"] * 25 + ["Found 25 errors"])

    def run(cmd, cwd, timeout):
        if cmd[0] == "/bin/ruff":
            return (False, out, "", 1, False)
        return (True, "", "", 0, False)

    h = make_h(str(f), run, tools={"ruff": "/bin/ruff"})
    r = m.review_det_run(h, "t")
    assert "- ruff: 25 nalaza" in r["block"]
    assert r["block"].count("a.py:1:2:") == 20
    rt = [t for t in r["trajectory"] if t["tool"] == "ruff"][0]
    assert rt == {"tool": "ruff", "args": {"target": str(f)}, "ok": True, "rc": 1, "findings": 25}
    assert h.calls[1][0] == ["/bin/ruff", "check", str(f), "--output-format", "concise", "--no-cache"]

    h = make_h(str(f), lambda c, w, t: (False, "", "", -1, True), tools={"ruff": "/bin/ruff"})
    r = m.review_det_run(h, "t")
    assert "- ruff: TIMEOUT" in r["block"]
    rt = [t for t in r["trajectory"] if t["tool"] == "ruff"][0]
    assert rt["ok"] is False


def test_mypy_parsing_and_timeout(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("")

    def run(cmd, cwd, timeout):
        if cmd[0] == "/bin/mypy":
            return (False, "a.py:1: error: x\na.py:2: Error: y\n", "a.py:3: error: z", 1, False)
        return (True, "", "", 0, False)

    h = make_h(str(f), run, tools={"mypy": "/bin/mypy"})
    r = m.review_det_run(h, "t")
    assert "- mypy: 3 gresaka" in r["block"]
    mt = [t for t in r["trajectory"] if t["tool"] == "mypy"][0]
    assert mt == {"tool": "mypy", "args": {"target": str(f)}, "ok": True, "rc": 1, "errors": 3}
    assert h.calls[-1][0] == ["/bin/mypy", str(f), "--ignore-missing-imports", "--no-error-summary", "--no-color-output"]

    h = make_h(str(f), lambda c, w, t: (False, "", "", -1, True) if c[0] == "/bin/mypy" else (True, "", "", 0, False),
               tools={"mypy": "/bin/mypy"})
    r = m.review_det_run(h, "t")
    assert "- mypy: TIMEOUT" in r["block"]


def test_pytest_single_test_file(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_REVIEW_PYTEST_TIMEOUT", raising=False)
    f = tmp_path / "test_x.py"
    f.write_text("")
    seen = []

    def run(cmd, cwd, timeout):
        if "pytest" in cmd:
            seen.append(timeout)
            return (False, "l1\nl2\nFAILED", "", 1, False)
        return (True, "", "", 0, False)

    h = make_h(str(f), run)
    r = m.review_det_run(h, "t")
    assert seen == [60]
    assert r["tests"] == {"passed": 2, "failed": 1, "error": 0, "skipped": 0, "collected": 3}
    assert "- pytest: 2 passed, 1 failed, 0 error, 0 skipped (collected=3) [iz pytest izlaza]" in r["block"]
    assert "\n  l1\n  l2\n  FAILED" in r["block"]
    pt = r["trajectory"][-1]
    assert pt["tool"] == "pytest" and pt["ok"] is True and pt["rc"] == 1 and pt["tests"] == r["tests"]
    assert h.calls[-1][0] == [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(f)]


def test_pytest_pass_has_no_tail_and_env_timeout(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_REVIEW_PYTEST_TIMEOUT", "5")
    f = tmp_path / "x_test.py"
    f.write_text("")
    seen = []

    def run(cmd, cwd, timeout):
        if "pytest" in cmd:
            seen.append(timeout)
        return (True, "out", "", 0, False)

    h = make_h(str(f), run)
    r = m.review_det_run(h, "t")
    assert seen == [5]
    assert r["block"].rstrip().endswith("[iz pytest izlaza]")


def test_pytest_empty_env_defaults_60(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_REVIEW_PYTEST_TIMEOUT", "")
    f = tmp_path / "test_x.py"
    f.write_text("")
    seen = []

    def run(cmd, cwd, timeout):
        if "pytest" in cmd:
            seen.append(timeout)
        return (True, "", "", 0, False)

    m.review_det_run(make_h(str(f), run), "t")
    assert seen == [60]


def test_pytest_timeout(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_REVIEW_PYTEST_TIMEOUT", "9")
    f = tmp_path / "test_x.py"
    f.write_text("")

    def run(cmd, cwd, timeout):
        if "pytest" in cmd:
            return (False, "", "", -1, True)
        return (True, "", "", 0, False)

    r = m.review_det_run(make_h(str(f), run), "t")
    assert "- pytest: TIMEOUT (9s)" in r["block"]
    assert r["trajectory"][-1]["ok"] is False


def test_dir_collects_tests_and_non_test_file_skipped(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "test_a.py").write_text("")
    (tmp_path / "sub" / "b_test.py").write_text("")
    (tmp_path / "plain.py").write_text("")
    h = make_h(str(tmp_path), ok_run)
    r = m.review_det_run(h, "t")
    assert r["trajectory"][-1]["tool"] == "pytest"
    assert r["trajectory"][-1].get("skipped") is None

    f = tmp_path / "plain.py"
    r = m.review_det_run(make_h(str(f), ok_run), "t")
    assert r["trajectory"][-1]["skipped"] == "no_tests"
    assert r["tests"]["collected"] == 0


def test_dir_without_tests(tmp_path):
    r = m.review_det_run(make_h(str(tmp_path), ok_run), "t")
    assert r["trajectory"][-1]["skipped"] == "no_tests"
    assert r["degraded"] is False


def test_tool_exception_propagates(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("")

    def run(cmd, cwd, timeout):
        raise RuntimeError("boom")

    h = make_h(str(f), run)
    try:
        m.review_det_run(h, "t")
    except RuntimeError as ex:
        assert str(ex) == "boom"
    else:
        raise AssertionError("expected exception")


def test_relative_file_cwd_fallback(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    h = make_h("rel.py", ok_run)
    m.review_det_run(h, "t")
    assert h.calls[0][1] == str(tmp_path)


def test_wrapper_default_timeout_and_keyword(monkeypatch):
    import gama_harness as g
    seen = []

    def fake(harness, text, timeout=None):
        seen.append((harness, text, timeout))
        return {"ok": 1}

    monkeypatch.setattr(g, "_review_det_run_core", fake)
    assert g._review_det_run("abc") == {"ok": 1}
    assert g._review_det_run("abc", timeout=5) == {"ok": 1}
    assert g._review_det_run("abc", 9) == {"ok": 1}
    assert seen[0][0] is sys.modules["gama_harness"]
    assert [s[2] for s in seen] == [60, 5, 9]
    assert seen[0][1] == "abc"
