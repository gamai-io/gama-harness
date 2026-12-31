"""Offline characterization tests for gama_baseline_gate_check and its wrapper."""
import os as _real_os
import re
import sys
import types

import pytest

import gama_baseline_gate_check as mod
import gama_harness as g


class _FakeOS:
    path = _real_os.path

    def __init__(self, env=None):
        self.environ = dict(env if env is not None else {"GAMA_BASELINE_GATE": "1"})


class _FakeRun:
    def __init__(self, result=None):
        self.result = result if result is not None else {"ok": True, "failing": []}
        self.calls = []

    def snapshot(self, repo, tests, py=None, runs=1, timeout=0):
        self.calls.append((repo, list(tests), py, runs, timeout))
        if isinstance(self.result, BaseException):
            raise self.result
        return self.result


@pytest.fixture
def env(monkeypatch):
    selected = {"tests": []}
    runner = _FakeRun()
    logs = []
    repo_calls = []
    repo_py_result = "PY"

    def select(repo, changed, cap=3):
        selected["call"] = (repo, list(changed), cap)
        if isinstance(selected.get("result"), BaseException):
            raise selected["result"]
        return selected.get("result", {"tests": []})

    testsel = types.ModuleType("gama_testsel")
    testsel.select = select
    regress = types.ModuleType("gama_swe_regress")
    regress.snapshot = runner.snapshot
    monkeypatch.setitem(sys.modules, "gama_testsel", testsel)
    monkeypatch.setitem(sys.modules, "gama_swe_regress", regress)

    h = types.SimpleNamespace(
        _BASELINE_STATE={},
        _repo_py=None,
        log=logs.append,
        os=_FakeOS(),
    )
    h.selected = selected
    h.runner = runner
    h.logs = logs
    h.repo_calls = repo_calls
    # Keep this mutable through the namespace without adding another harness dependency.
    h.repo_py_value = "PY"

    def fake_repo_py(repo):
        repo_calls.append(repo)
        if isinstance(h.repo_py_value, BaseException):
            raise h.repo_py_value
        return h.repo_py_value

    h._repo_py = fake_repo_py
    return h


def _baseline(h, sid="", *, repo="/tmp/fake-repo", tests=None, failing=None, ok=True):
    h._BASELINE_STATE[str(sid or "")] = {
        "repo": repo,
        "tests": list(tests if tests is not None else ["test_old.py::test_ok"]),
        "failing": list(failing if failing is not None else ["test_old.py::test_before"]),
        "ok": ok,
        "ts": 1.0,
    }


def _changed(path="changed.py", tool="fs_edit", ok=True):
    return {"trajectory": [{"tool": tool, "ok": ok, "args": {"path": path}}]}


def test_preamble_has_exact_four_harness_dependencies():
    src = open(mod.__file__, encoding="utf-8").read()
    deps = re.findall(r"^    (\w+) = h\.(\w+)$", src, re.M)
    assert sorted(deps) == sorted([
        ("_BASELINE_STATE", "_BASELINE_STATE"),
        ("_repo_py", "_repo_py"),
        ("log", "log"),
        ("os", "os"),
    ])


@pytest.mark.parametrize("value", [None, "", "plain text", [], [1]])
def test_out_non_dict_variants_return_none_without_calls(env, value):
    _baseline(env)
    assert mod.baseline_gate_check(env, value, "text", sid=None) is None
    assert env.repo_calls == []
    assert env.runner.calls == []


@pytest.mark.parametrize("text", [None, "", "ordinary text", {"text": "not used"}])
@pytest.mark.parametrize("sid", [None, "", "S1", 7])
def test_text_and_sid_variants_are_safe_and_normalized(env, text, sid):
    _baseline(env, sid=sid)
    env.selected["result"] = {"tests": []}
    assert mod.baseline_gate_check(env, _changed(), text, sid=sid) is None
    assert list(env._BASELINE_STATE) == [str(sid or "")]
    assert env.selected["call"] == ("/tmp/fake-repo", ["changed.py"], 3)


def test_disabled_gate_returns_none_for_all_state_and_output_shapes(env):
    env.os.environ["GAMA_BASELINE_GATE"] = " OFF "
    _baseline(env)
    for out in (None, {}, "out"):
        assert mod.baseline_gate_check(env, out, None) is None
    assert env.repo_calls == []


@pytest.mark.parametrize("state", [None, {}, {"ok": False}])
def test_missing_or_not_green_state_returns_none(env, state):
    env._BASELINE_STATE[""] = state
    assert mod.baseline_gate_check(env, _changed(), "text") is None
    assert env.runner.calls == []


@pytest.mark.parametrize("tool", ["fs_write", "fs_edit", "multi_file_edit", "apply_patch"])
@pytest.mark.parametrize("key", ["path", "file"])
def test_successful_python_edit_runs_selection_and_snapshot(env, tool, key):
    _baseline(env, tests=["old"], failing=["old-fail"])
    env.selected["result"] = {"tests": ["new", "old"]}
    env.runner.result = {"ok": True, "failing": ["old-fail", "new-fail"],
                         "stdout": "pytest pass", "stderr": "", "returncode": 1}
    out = {"trajectory": [{"tool": tool, "ok": True, "args": {key: "changed.py"}}]}

    result = mod.baseline_gate_check(env, out, "ignored", sid="")

    assert result[0] == ["new-fail"]
    assert result[1].startswith("Pokreni i popravi tacno ove testove")
    assert env.selected["call"] == ("/tmp/fake-repo", ["changed.py"], 3)
    assert env.runner.calls == [("/tmp/fake-repo", ["old", "new"], "PY", 1, 120.0)]
    assert env.logs == ["BASELINE_GATE_V1: 1 NOVIH padova (prije 1, poslije 2)"]


@pytest.mark.parametrize("snapshot", [
    {"ok": True, "failing": []},
    {"ok": True, "failing": ["same"]},
    {"ok": False, "failing": ["new"]},
    {"ok": True, "failing": ["new"], "returncode": 1, "stdout": "FAIL", "stderr": "err"},
    {"ok": True, "failing": ["new"], "returncode": 2, "stdout": "ERROR", "stderr": "trace"},
])
def test_pytest_pass_fail_error_exit_shapes(env, snapshot):
    _baseline(env, failing=["same"])
    env.runner.result = snapshot
    result = mod.baseline_gate_check(env, _changed(), "text")
    if snapshot.get("ok") and snapshot.get("failing") == ["new"]:
        assert result is not None and result[0] == ["new"]
    else:
        assert result is None


def test_selection_errors_are_swallowed_but_snapshot_still_runs(env):
    _baseline(env, tests=["base"])
    env.selected["result"] = RuntimeError("selection failed")
    env.runner.result = {"ok": True, "failing": ["new"]}
    assert mod.baseline_gate_check(env, _changed(), "text") is not None
    assert env.runner.calls == [("/tmp/fake-repo", ["base"], "PY", 1, 120.0)]


@pytest.mark.parametrize("repo_py", ["", None, ["python", "-X"]])
def test_repo_py_success_shapes_are_passed_through(env, repo_py):
    _baseline(env)
    env.repo_py_value = repo_py
    env.runner.result = {"ok": True, "failing": ["new"]}
    assert mod.baseline_gate_check(env, _changed(), "text")[0] == ["new"]
    assert env.runner.calls[0][2] == repo_py


@pytest.mark.parametrize("error", [RuntimeError("repo py failed"), ValueError("repo py error")])
def test_repo_py_errors_return_none_and_are_not_logged(env, error):
    _baseline(env)
    env.repo_py_value = error
    assert mod.baseline_gate_check(env, _changed(), "text") is None
    assert env.logs == []
    assert env.runner.calls == []


def test_non_python_or_failed_edits_and_no_new_failures_are_idempotent(env):
    _baseline(env, failing=["same"])
    for out in (_changed("README.md"), _changed("a.py", ok=False),
                {"trajectory": [{"tool": "run_cmd", "ok": True, "args": {"path": "a.py"}}]}):
        assert mod.baseline_gate_check(env, out, "text") is None
    env.runner.result = {"ok": True, "failing": ["same"]}
    assert mod.baseline_gate_check(env, _changed(), "text") is None
    assert env._BASELINE_STATE[""]["failing"] == ["same"]
    assert env.logs == []


def test_state_is_read_only_and_missing_result_keys_are_safe(env):
    _baseline(env, tests=["base"], failing=["old"])
    before = repr(env._BASELINE_STATE)
    env.runner.result = {}
    assert mod.baseline_gate_check(env, _changed(), "text") is None
    assert repr(env._BASELINE_STATE) == before


def test_result_shapes_string_and_none_are_swallowed(env):
    _baseline(env)
    for result in ("pytest output", None):
        env.runner.result = result
        assert mod.baseline_gate_check(env, _changed(), "text") is None


def test_outer_errors_are_swallowed(env):
    env.os.environ = None
    assert mod.baseline_gate_check(env, _changed(), "text") is None


# ---- harness wrapper -------------------------------------------------------

def test_wrapper_default_sid_and_keyword_forwarding(monkeypatch):
    seen = {}

    def fake(harness, out, text, sid="x"):
        seen.update(harness=harness, out=out, text=text, sid=sid)
        return "R"

    monkeypatch.setattr(g, "_baseline_gate_check_core", fake)
    assert g._baseline_gate_check("OUT", "TEXT") == "R"
    assert seen["harness"] is sys.modules[g.__name__]
    assert (seen["out"], seen["text"], seen["sid"]) == ("OUT", "TEXT", "")

    assert g._baseline_gate_check({"x": 1}, "T", sid="S9") == "R"
    assert seen["sid"] == "S9"
