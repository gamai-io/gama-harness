"""Batch 190: SWE env-spec quirks (f2p_mode, baseline_allow_errors, quarantine). Offline."""
import importlib.util
import json
import pathlib
import subprocess
import sys
import types

import pytest

BENCH = pathlib.Path(__file__).resolve().parents[2] / "benchmarks"


@pytest.fixture(scope="module")
def ad():
    if str(BENCH) not in sys.path:
        sys.path.insert(0, str(BENCH))
    spec = importlib.util.spec_from_file_location("b190_swebench_adapter", str(BENCH / "swebench_adapter.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write_specs(tmp_path, spec_map):
    p = tmp_path / "specs.json"
    p.write_text(json.dumps({"schema_version": 1, "instances": spec_map}))
    return str(p)


def _instance(**kw):
    inst = {
        "instance_id": "o__r-1",
        "repo": "o/r",
        "base_commit": "abcdef1234567",
        "problem_statement": "fix it",
        "patch": "diff --git a/a.py b/a.py\n+x\n",
        "test_patch": "diff --git a/tests/test_a.py b/tests/test_a.py\n--- a/tests/test_a.py\n+++ b/tests/test_a.py\n",
        "FAIL_TO_PASS": ["tests/test_a.py::test_x", "tests/test_b.py::test_y"],
        "PASS_TO_PASS": [],
    }
    inst.update(kw)
    return inst


# 1) load_env_specs -------------------------------------------------------

def test_load_defaults(ad, tmp_path):
    s = ad.load_env_specs(_write_specs(tmp_path, {"o__r-1": {}}))["o__r-1"]
    assert s["f2p_mode"] == "nodeids"
    assert s["baseline_allow_errors"] is False
    assert s["quarantine_reason"] is None
    assert s["baseline_error_markers"] == []


def test_load_preserves(ad, tmp_path):
    s = ad.load_env_specs(_write_specs(tmp_path, {"o__r-1": {
        "f2p_mode": "files", "baseline_allow_errors": True, "quarantine_reason": "why",
        "baseline_error_markers": ["cannot import name"]}}))["o__r-1"]
    assert s["f2p_mode"] == "files"
    assert s["baseline_allow_errors"] is True
    assert s["quarantine_reason"] == "why"
    assert s["baseline_error_markers"] == ["cannot import name"]


@pytest.mark.parametrize("bad", [
    {"f2p_mode": "bogus"},
    {"f2p_mode": 1},
    {"baseline_allow_errors": "true"},
    {"baseline_allow_errors": 1},
    {"quarantine_reason": 5},
    {"quarantine_reason": ["x"]},
    {"baseline_error_markers": "cannot import name"},
    {"baseline_error_markers": [""]},
    {"baseline_error_markers": [1]},
    {"baseline_allow_errors": True},
    {"quarantine_reason": ""},
    {"quarantine_reason": "   "},
])
def test_load_rejects_invalid(ad, tmp_path, bad):
    with pytest.raises(ad.ManifestError):
        ad.load_env_specs(_write_specs(tmp_path, {"o__r-1": bad}))


# 2) shipped specs --------------------------------------------------------

def test_shipped_specs():
    raw = json.loads((BENCH / "swebench_env_specs.json").read_text())
    inst = raw.get("instances", raw)
    assert len(inst) == 20
    assert isinstance(inst["psf__requests-1724"].get("quarantine_reason"), str)
    assert inst["psf__requests-1724"]["quarantine_reason"]
    p4551 = inst["pylint-dev__pylint-4551"]
    assert p4551["f2p_mode"] == "files" and p4551["baseline_allow_errors"] is True
    assert any("get_annotation" in x for x in p4551["baseline_error_markers"])
    assert any("infer_node" in x for x in p4551["baseline_error_markers"])
    assert inst["pylint-dev__pylint-4604"]["baseline_allow_errors"] is True
    assert inst["pylint-dev__pylint-4604"]["baseline_error_markers"] == [
        "cannot import name 'IS_PYPY' from 'pylint.constants'"]


def test_shipped_specs_load(ad):
    specs = ad.load_env_specs()
    assert len(specs) == 20
    assert specs["pylint-dev__pylint-4551"]["f2p_mode"] == "files"
    assert specs["psf__requests-1724"]["quarantine_reason"]


# 3) _f2p_targets ---------------------------------------------------------

def test_f2p_targets_files(ad):
    inst = _instance(test_patch=(
        "diff --git a/tests/test_a.py b/tests/test_a.py\n--- a\n+++ b\n"
        "diff --git a/tests/test_c.py b/tests/test_c.py\n--- a\n+++ b\n"))
    assert ad._f2p_targets(inst, {"f2p_mode": "files"}) == ["tests/test_a.py", "tests/test_c.py"]


def test_f2p_targets_files_fallback(ad):
    inst = _instance(test_patch="")
    assert ad._f2p_targets(inst, {"f2p_mode": "files"}) == ["tests/test_a.py", "tests/test_b.py"]


def test_f2p_targets_nodeids(ad):
    inst = _instance()
    want = ["tests/test_a.py::test_x", "tests/test_b.py::test_y"]
    assert ad._f2p_targets(inst, {"f2p_mode": "nodeids"}) == want
    assert ad._f2p_targets(inst, {}) == want
    assert ad._f2p_targets(inst, None) == want


# 4) prepare_instance baseline gate --------------------------------------

@pytest.fixture
def prep(ad, tmp_path, monkeypatch):
    calls = {}

    monkeypatch.setattr(ad, "clone_base", lambda repo, commit, dest: None)
    monkeypatch.setattr(ad, "apply_patch_to_repo", lambda repo_dir, patch: True)
    monkeypatch.setattr(ad, "_git_reset_clean", lambda repo_dir, commit: True)

    def fake_run(argv, **kw):
        if argv[:2] == ["uv", "venv"]:
            vp = pathlib.Path(argv[-1]) / "bin" / "python"
            vp.parent.mkdir(parents=True, exist_ok=True)
            vp.write_text("")
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(ad.subprocess, "run", fake_run)

    def go(res, spec):
        def fake_pytest(venv_python, repo_dir, nodeids, env=None, timeout=120.0):
            calls["targets"] = list(nodeids)
            out = {"rc": 0, "passed": 0, "failed": 0, "errors": 0, "timeout": False, "out_tail": ""}
            out.update(res)
            return out
        monkeypatch.setattr(ad, "run_pytest", fake_pytest)
        info = ad.prepare_instance(_instance(), tmp_path / "root", spec, timeout=5)
        return info, calls
    return go


def test_prepare_allow_errors_accepts_collection_error(prep):
    spec = {"baseline_allow_errors": True,
            "baseline_error_markers": ["cannot import name 'IS_PYPY' from 'pylint.constants'"]}
    info, _ = prep({"rc": 2, "passed": 0, "failed": 0, "errors": 1,
                    "out_tail": "ImportError: cannot import name 'IS_PYPY' from 'pylint.constants'"},
                   spec)
    assert info["ok"] is True
    assert info["baseline_f2p_failed"] is True
    assert info["baseline_f2p_rc"] == 2
    assert info["baseline_allow_errors"] is True


def test_prepare_allow_errors_requires_marker_match(prep):
    spec = {"baseline_allow_errors": True,
            "baseline_error_markers": ["cannot import name 'IS_PYPY' from 'pylint.constants'"]}
    info, _ = prep({"rc": 2, "passed": 0, "failed": 0, "errors": 1,
                    "out_tail": "ImportError: cannot import name 'IS_PYPY' from 'pylint.constants'"},
                   spec)
    assert info["ok"] is True
    info2, _ = prep({"rc": 2, "passed": 0, "failed": 0, "errors": 1,
                     "out_tail": "ModuleNotFoundError: No module named 'pytest'"}, spec)
    assert info2["ok"] is False
    assert info2["error_kind"] == "invalid_baseline"


def test_prepare_allow_errors_marker_from_head_output(prep):
    # 21 repeated test-node errors fill the 800-char tail; ImportError is at head.
    spec = {"baseline_allow_errors": True,
            "baseline_error_markers": ["cannot import name 'IS_PYPY' from 'pylint.constants'"]}
    info, _ = prep({"rc": 4, "passed": 0, "failed": 0, "errors": 21,
                    "out_tail": "ERROR tests/checkers/unittest_variables.py\n" * 20,
                    "out_head": "tests/checkers/unittest_variables.py:30: in <module>\n"
                                "E   ImportError: cannot import name 'IS_PYPY' from 'pylint.constants'"},
                   spec)
    assert info["ok"] is True
    assert info["baseline_f2p_failed"] is True


def test_prepare_allow_errors_without_markers_rejects_collection_error(prep):
    info, _ = prep({"rc": 2, "passed": 0, "failed": 0, "errors": 1,
                    "out_tail": "ImportError: cannot import name 'IS_PYPY'"},
                   {"baseline_allow_errors": True})
    assert info["ok"] is False
    assert info["error_kind"] == "invalid_baseline"


def test_prepare_allow_errors_rejects_already_passes(prep):
    info, _ = prep({"rc": 0, "passed": 2}, {"baseline_allow_errors": True})
    assert info["ok"] is False
    assert info["error_kind"] == "invalid_baseline"
    assert info["baseline_f2p_failed"] is False


def test_prepare_allow_errors_accepts_genuine_failure(prep):
    info, _ = prep({"rc": 1, "passed": 0, "failed": 1, "errors": 0}, {"baseline_allow_errors": True})
    assert info["ok"] is True


def test_prepare_allow_errors_rejects_mixed_failed_and_errors(prep):
    info, _ = prep({"rc": 1, "passed": 0, "failed": 1, "errors": 1}, {"baseline_allow_errors": True})
    assert info["ok"] is False
    assert info["error_kind"] == "invalid_baseline"


def test_prepare_allow_errors_rejects_rc2_no_errors(prep):
    info, _ = prep({"rc": 2, "passed": 0, "failed": 0, "errors": 0}, {"baseline_allow_errors": True})
    assert info["ok"] is False
    assert info["error_kind"] == "invalid_baseline"


def test_prepare_strict_accepts_failure(prep):
    info, _ = prep({"rc": 1, "passed": 1, "failed": 1, "errors": 0}, {"baseline_allow_errors": False})
    assert info["ok"] is True and info["baseline_f2p_failed"] is True


def test_prepare_strict_rejects_collection_error(prep):
    info, _ = prep({"rc": 2, "passed": 0, "failed": 0, "errors": 1}, {})
    assert info["ok"] is False
    assert info["error_kind"] == "invalid_baseline"
    assert info["baseline_f2p_failed"] is False


def test_prepare_strict_rejects_failed_with_errors(prep):
    info, _ = prep({"rc": 1, "failed": 1, "errors": 1}, {"baseline_allow_errors": False})
    assert info["ok"] is False


def test_prepare_files_mode_targets(prep):
    info, calls = prep({"rc": 1, "failed": 1}, {"f2p_mode": "files"})
    assert info["ok"] is True
    assert info["f2p_mode"] == "files"
    assert calls["targets"] == ["tests/test_a.py"]


# 5) grade_instance -------------------------------------------------------

@pytest.fixture
def grade(ad, monkeypatch):
    calls = []
    monkeypatch.setattr(ad, "_git_reset_clean", lambda repo_dir, commit: True)
    monkeypatch.setattr(ad, "apply_patch_to_repo", lambda repo_dir, patch: True)
    monkeypatch.setattr(ad, "_restore_test_paths", lambda repo_dir, commit, paths: True)

    def fake_pytest(venv_python, repo_dir, nodeids, env=None, timeout=120.0):
        calls.append(list(nodeids))
        return {"rc": 0, "passed": 3, "failed": 0, "errors": 0, "timeout": False, "out_tail": ""}
    monkeypatch.setattr(ad, "run_pytest", fake_pytest)
    return calls


def test_grade_files_mode(ad, grade, tmp_path):
    inst = _instance()
    res = ad.grade_instance(inst, str(tmp_path), "python", "", {"f2p_mode": "files"})
    assert grade[0] == ["tests/test_a.py"]
    assert res["f2p_total"] == 2
    assert res["f2p_mode"] == "files"
    assert res["f2p_ok"] is True
    assert res["status"] == "resolved"


def test_grade_nodeids_default(ad, grade, tmp_path):
    inst = _instance()
    res = ad.grade_instance(inst, str(tmp_path), "python", "", {})
    assert grade[0] == ["tests/test_a.py::test_x", "tests/test_b.py::test_y"]
    assert res["f2p_mode"] == "nodeids"
    assert res["f2p_total"] == 2
    assert res["status"] == "resolved"


# 6) live_run quarantine --------------------------------------------------

def test_live_run_quarantine(ad, tmp_path, monkeypatch):
    inst = _instance()
    man = tmp_path / "manifest.json"
    man.write_text(json.dumps({"dataset": "d", "split": "s", "instances": [inst]}))
    specs = _write_specs(tmp_path, {"o__r-1": {"quarantine_reason": "upstream broken"}})

    def boom(*a, **k):
        raise AssertionError("prepare_instance must not be called")
    monkeypatch.setattr(ad, "prepare_instance", boom)

    rep = ad.live_run(str(man), specs_path=specs, workdir=str(tmp_path / "work"),
                      prepare_only=True)
    row = rep["results"][0]
    assert row["status"] == "env_unavailable"
    assert row["error_kind"] == "quarantined"
    assert row["quarantine_reason"] == "upstream broken"
    assert rep["summary"]["env_skipped"] == 1
    assert rep["summary"]["errors"] == 0
    assert rep["summary"]["total"] == 1
    assert row["f2p_mode"] == "nodeids"
