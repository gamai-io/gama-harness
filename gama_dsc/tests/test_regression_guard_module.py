"""Offline characterization tests for gama_regression_guard and its harness wrapper."""
import os
import sys
import types

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import gama_regression_guard as rg  # noqa: E402


def make_h(repo="/tmp/fake-repo", tests=None, pytest_result=(0, [], "")):
    calls = {"repo": [], "tests": [], "pytest": [], "logs": []}

    def repo_dir(text, trajectory):
        calls["repo"].append((text, trajectory))
        if isinstance(repo, Exception):
            raise repo
        return repo

    def tests_for_path(root, path):
        calls["tests"].append((root, path))
        if isinstance(tests, Exception):
            raise tests
        if callable(tests):
            return tests(root, path)
        return list(tests or [])

    def pytest_failures(root, files, timeout=90):
        calls["pytest"].append((root, files, timeout))
        if isinstance(pytest_result, Exception):
            raise pytest_result
        return pytest_result

    h = types.SimpleNamespace(
        _pytest_failures=pytest_failures,
        _repo_loop_repo_dir=repo_dir,
        _tests_for_path=tests_for_path,
        log=lambda message: calls["logs"].append(message),
        os=os,
    )
    h.calls = calls
    return h


def write_traj(*paths, tool="fs_write", ok=True):
    return [{"tool": tool, "ok": ok, "args": {"path": path}} for path in paths]


@pytest.mark.parametrize("out", [None, "", "text", [], 0])
@pytest.mark.parametrize("text", [None, "", {}, "repo text"])
def test_out_and_text_non_dict_shapes_fail_open(out, text):
    h = make_h()
    assert rg.regression_guard(h, out, text) is None
    assert h.calls["repo"] == []


def test_empty_or_missing_trajectory_is_a_noop():
    for out in ({}, {"trajectory": None}, {"trajectory": []}, {"trajectory": "not-a-list"}):
        h = make_h()
        assert rg.regression_guard(h, out, "text") is None
        assert h.calls["tests"] == [] and h.calls["pytest"] == []


def test_repo_dir_failure_and_exception_are_fail_open():
    trajectory = write_traj("src/mod.py")
    for repo in (None, "", False, RuntimeError("repo lookup")):
        h = make_h(repo=repo)
        assert rg.regression_guard(h, {"trajectory": trajectory}, "text") is None
        assert h.calls["tests"] == []


def test_tests_for_path_failure_and_exception_are_fail_open():
    trajectory = write_traj("src/mod.py")
    for tests in ([], RuntimeError("test lookup")):
        h = make_h(tests=tests)
        assert rg.regression_guard(h, {"trajectory": trajectory}, "text") is None
        assert h.calls["pytest"] == []


def test_only_successful_non_test_python_write_tools_are_candidates():
    trajectory = [
        {"tool": "fs_write", "ok": True, "args": {"path": "src/a.py"}},
        {"tool": "fs_edit", "ok": True, "args": {"file": "src/b.py"}},
        {"tool": "multi_file_edit", "ok": True, "args": {"path": "src/test_b.py"}},
        {"tool": "apply_patch", "ok": True, "args": {"path": "src/c.txt"}},
        {"tool": "fs_write", "ok": False, "args": {"path": "src/d.py"}},
        {"tool": "shell", "ok": True, "args": {"path": "src/e.py"}},
        {"tool": "fs_write", "ok": True, "args": {"path": "src/f.PY"}},
    ]
    h = make_h(tests=["tests/test_a.py"])
    assert rg.regression_guard(h, {"trajectory": trajectory}, "text") is None
    assert [path for _, path in h.calls["tests"]] == ["src/a.py", "src/b.py"]


def test_changed_paths_are_deduplicated_and_last_four_are_selected():
    paths = ["m%d.py" % i for i in range(6)] + ["m5.py"]
    h = make_h(tests=lambda root, path: ["tests/%s_test.py" % path[:-3]])
    out = {"trajectory": write_traj(*paths)}
    assert rg.regression_guard(h, out, "text") is None
    assert [p for _, p in h.calls["tests"]] == ["m3.py", "m4.py", "m5.py", "m5.py"]
    assert h.calls["pytest"] == [
        ("/tmp/fake-repo", ["tests/m3_test.py", "tests/m4_test.py", "tests/m5_test.py"], 90)
    ]


def test_tests_are_deduplicated_and_pytest_gets_first_three_with_timeout(monkeypatch):
    monkeypatch.setenv("GAMA_REGRESSION_T", "17")
    trajectory = write_traj("a.py", "b.py", "c.py", "d.py")
    h = make_h(tests=lambda root, path: ["tests/shared.py", "tests/%s.py" % path[:-3]])
    assert rg.regression_guard(h, {"trajectory": trajectory}, "text") is None
    assert h.calls["pytest"] == [("/tmp/fake-repo", ["tests/shared.py", "tests/a.py", "tests/b.py"], 17)]


@pytest.mark.parametrize("result", [(-1, ["FAILED x"], "tail"), (4, [], "usage"), (5, [], "no tests")])
def test_pytest_infrastructure_rcs_do_not_trigger(result):
    h = make_h(tests=["tests/test_mod.py"], pytest_result=result)
    assert rg.regression_guard(h, {"trajectory": write_traj("mod.py")}, "text") is None
    assert h.calls["logs"] == []


def test_pytest_failure_patterns_are_forwarded_and_extracted_into_hint():
    failures = [
        "FAILED tests/test_mod.py::test_one - assert 1",
        "ERROR tests/test_mod.py::test_two",
        "FAILED tests/test_mod.py::test_three - boom",
    ]
    h = make_h(tests=["tests/test_mod.py"], pytest_result=(1, failures, "3 failed in 0.1s"))
    result = rg.regression_guard(h, {"trajectory": write_traj("mod.py")}, "text")
    assert result[0] == failures
    assert "FAILED: FAILED tests/test_mod.py::test_one - assert 1 | ERROR tests/test_mod.py::test_two" in result[1]
    assert "python -m pytest tests/test_mod.py -q" in result[1]
    assert h.calls["logs"] == ["REGRESSION_GUARD_V1: 3 FAILED u tests/test_mod.py"]


def test_nonzero_rc_without_extracted_failures_uses_tail():
    h = make_h(tests=["tests/test_mod.py"], pytest_result=(2, [], "ERROR collecting test_mod.py"))
    result = rg.regression_guard(h, {"trajectory": write_traj("mod.py")}, "text")
    assert "FAILED: ERROR collecting test_mod.py" in result[1]


def test_rc_zero_with_failures_still_triggers_and_messages_are_capped():
    failures = ["FAILED %d" % i for i in range(8)]
    tests = ["t%d.py" % i for i in range(5)]
    h = make_h(tests=tests, pytest_result=(0, failures, "tail"))
    result = rg.regression_guard(h, {"trajectory": write_traj("mod.py")}, "text")
    assert result[0] is failures
    assert result[1].count("FAILED:") == 1
    assert " | ".join(failures[:5]) in result[1]
    assert "t0.py t1.py t2.py" in result[1]
    assert h.calls["logs"] == ["REGRESSION_GUARD_V1: 8 FAILED u t0.py,t1.py"]


def test_env_switches_block_guard(monkeypatch):
    trajectory = write_traj("mod.py")
    for value in ("0", "false", "off", "no"):
        monkeypatch.setenv("GAMA_REGRESSION_GUARD", value)
        h = make_h(tests=["tests/test_mod.py"], pytest_result=(1, ["FAILED x"], "tail"))
        assert rg.regression_guard(h, {"trajectory": trajectory}, "text") is None
        assert h.calls["repo"] == []


def test_default_environment_allows_guard(monkeypatch):
    monkeypatch.delenv("GAMA_REGRESSION_GUARD", raising=False)
    h = make_h(tests=["tests/test_mod.py"], pytest_result=(1, ["FAILED x"], "tail"))
    assert rg.regression_guard(h, {"trajectory": write_traj("mod.py")}, "text") is not None


@pytest.mark.parametrize("bad_result", [None, "FAILED x", {"rc": 1}, (1, ["only-two-fields"])])
def test_unexpected_pytest_result_shapes_fail_open(bad_result):
    h = make_h(tests=["tests/test_mod.py"], pytest_result=bad_result)
    assert rg.regression_guard(h, {"trajectory": write_traj("mod.py")}, "text") is None


def test_helper_and_logging_exceptions_are_swallowed():
    h = make_h(tests=["tests/test_mod.py"], pytest_result=(1, ["FAILED x"], "tail"))
    h.log = lambda message: (_ for _ in ()).throw(RuntimeError("logger"))
    assert rg.regression_guard(h, {"trajectory": write_traj("mod.py")}, "text") is None
    h = make_h(tests=["tests/test_mod.py"], pytest_result=RuntimeError("pytest"))
    assert rg.regression_guard(h, {"trajectory": write_traj("mod.py")}, "text") is None


def test_harness_wrapper_forwards_namespace_out_and_text(monkeypatch):
    import gama_harness as g

    seen = {}

    def fake(core_harness, out, text):
        seen.update(h=core_harness, out=out, text=text)
        return {"sentinel": True}

    monkeypatch.setattr(g, "_regression_guard_core", fake)
    out = {"trajectory": []}
    assert g._regression_guard(out, "request") == {"sentinel": True}
    assert seen == {"h": g.sys.modules[g.__name__], "out": out, "text": "request"}
