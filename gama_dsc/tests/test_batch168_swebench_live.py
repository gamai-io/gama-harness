"""Batch 168: SWE-bench live local runner/grader (offline, deterministic; stdlib + git + pytest)."""
import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
BENCH_DIR = ROOT / "benchmarks"
SPECS = BENCH_DIR / "swebench_env_specs.json"

SENT_TEST_PATCH = "SENTINEL_TEST_PATCH_aa11"
SENT_GOLD = "SENTINEL_GOLD_PATCH_bb22"

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git required")


@pytest.fixture(scope="module")
def ad():
    spec = importlib.util.spec_from_file_location("b168_swebench_adapter", str(BENCH_DIR / "swebench_adapter.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["b168_swebench_adapter"] = mod
    spec.loader.exec_module(mod)
    return mod


def _git(repo, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                    "-c", "commit.gpgsign=false", *args], cwd=str(repo), check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def _head(repo):
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(repo), check=True,
                          stdout=subprocess.PIPE, text=True).stdout.strip()


TEST_PATCH = (
    "diff --git a/tests/test_new.py b/tests/test_new.py\n"
    "new file mode 100644\n"
    "index 0000000..1111111\n"
    "--- /dev/null\n"
    "+++ b/tests/test_new.py\n"
    "@@ -0,0 +1,5 @@\n"
    "+import sys, os\n"
    "+sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))\n"
    "+from calc import add\n"
    "+def test_add():\n"
    "+    assert add(2, 3) == 5\n"
)


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    (r / "tests").mkdir(parents=True)
    (r / "calc.py").write_text("def add(a, b):\n    return a - b\n\ndef one():\n    return 1\n")
    (r / "tests" / "test_base.py").write_text(
        "import sys, os\nsys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))\n"
        "from calc import one\ndef test_one():\n    assert one() == 1\n")
    _git(r, "init", "-q")
    _git(r, "add", "-A")
    _git(r, "commit", "-q", "-m", "base")
    return r


def _instance(repo):
    return {
        "instance_id": "proj__repo-1",
        "repo": "proj/repo",
        "base_commit": _head(repo),
        "problem_statement": "PROBLEM_TEXT add() subtracts instead of adds",
        "test_patch": TEST_PATCH,
        "patch": "diff --git a/calc.py b/calc.py\n+# " + SENT_GOLD + "\n",
        "FAIL_TO_PASS": ["tests/test_new.py::test_add"],
        "PASS_TO_PASS": ["tests/test_base.py::test_one"],
    }


FIX = (
    "diff --git a/calc.py b/calc.py\n"
    "--- a/calc.py\n"
    "+++ b/calc.py\n"
    "@@ -1,2 +1,2 @@\n"
    " def add(a, b):\n"
    "-    return a - b\n"
    "+    return a + b\n"
)
WRONG = FIX.replace("a + b", "a * b")


# (1) env specs
def test_env_specs_file_and_loader(ad):
    assert SPECS.exists()
    specs = ad.load_env_specs(str(SPECS))
    for iid in ("pallets__flask-5014", "pytest-dev__pytest-10356"):
        s = specs[iid]
        for k in ("python", "install", "env", "p2p_mode"):
            assert k in s
        assert isinstance(s["install"], list) and s["install"]
        assert s["p2p_mode"] in ("nodeids", "files")
    assert ad.load_env_specs()


def test_env_specs_errors(ad, tmp_path):
    with pytest.raises(ad.ManifestError):
        ad.load_env_specs(str(tmp_path / "missing.json"))
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    with pytest.raises(ad.ManifestError):
        ad.load_env_specs(str(bad))
    for spec in ({"install": "-e ."}, {"p2p_mode": "weird"}, {"env": []}, {"python": 3}):
        p = tmp_path / "s.json"
        p.write_text(json.dumps({"instances": {"a__b-1": spec}}))
        with pytest.raises(ad.ManifestError):
            ad.load_env_specs(str(p))


# (2) live prompt
@needs_git
def test_live_prompt_no_hidden(ad, repo):
    inst = _instance(repo)
    prompt = ad.build_live_prompt(inst, "/tmp/some/repo_dir", "/tmp/venv/bin/python")
    assert "PROBLEM_TEXT" in prompt
    assert "/tmp/some/repo_dir" in prompt
    assert inst["base_commit"] in prompt
    for s in (SENT_GOLD, "tests/test_new.py", "test_add", "test_one", "assert add(2, 3)"):
        assert s not in prompt
    assert prompt == ad.build_live_prompt(inst, "/tmp/some/repo_dir", "/tmp/venv/bin/python")


# (3) test_patch_paths
def test_test_patch_paths(ad):
    tp = ("diff --git a/tests/b.py b/tests/b.py\n+x\n"
          "diff --git a/tests/a.py b/tests/a.py\n+y\n"
          "diff --git a/tests/a.py b/tests/a.py\n+z\n")
    assert ad.test_patch_paths(tp) == ["tests/a.py", "tests/b.py"]
    assert ad.test_patch_paths("") == []


@pytest.mark.parametrize("bad", [
    "diff --git a/../evil.py b/../evil.py\n",
    "diff --git a//etc/passwd b//etc/passwd\n",
])
def test_test_patch_paths_rejects_unsafe(ad, bad):
    with pytest.raises(ad.ManifestError):
        ad.test_patch_paths(bad)


# (4) extract_agent_patch
@needs_git
def test_extract_agent_patch(ad, repo):
    base = _head(repo)
    (repo / "calc.py").write_text("def add(a, b):\n    return a + b\n\ndef one():\n    return 1\n")
    (repo / "newmod.py").write_text("X = 1\n")
    (repo / "__pycache__").mkdir()
    (repo / "__pycache__" / "x.pyc").write_bytes(b"\0")
    patch, changed, tampered = ad.extract_agent_patch(repo, base, ["tests/test_new.py"])
    assert "calc.py" in changed and "newmod.py" in changed
    assert not any("__pycache__" in c for c in changed)
    assert "return a + b" in patch and "newmod.py" in patch
    assert tampered is False


@needs_git
def test_extract_agent_patch_tamper(ad, repo):
    base = _head(repo)
    (repo / "tests" / "test_base.py").write_text("def test_one():\n    assert True\n")
    _, changed, tampered = ad.extract_agent_patch(repo, base, ["tests/test_base.py"])
    assert "tests/test_base.py" in changed
    assert tampered is True


# (5) grade_instance
REQUIRED_KEYS = {"status", "f2p_passed", "f2p_total", "f2p_ok", "p2p_ok", "p2p_passed",
                 "p2p_total", "tests_tampered", "patch_bytes", "error_kind"}


def _grade(ad, repo, patch, spec=None):
    return ad.grade_instance(_instance(repo), repo, sys.executable, patch,
                             spec or {"p2p_mode": "nodeids", "env": {}}, test_timeout=60)


@needs_git
def test_grade_resolved(ad, repo):
    r = _grade(ad, repo, FIX)
    assert REQUIRED_KEYS <= set(r)
    assert r["status"] == "resolved", r
    assert r["f2p_ok"] and r["p2p_ok"] and not r["tests_tampered"]
    assert r["f2p_passed"] == r["f2p_total"] == 1
    assert r["patch_bytes"] == len(FIX.encode())
    blob = json.dumps(r)
    for s in (SENT_GOLD, "diff --git", "return a + b", "assert add"):
        assert s not in blob


@needs_git
def test_grade_files_mode_resolved(ad, repo):
    r = _grade(ad, repo, FIX, {"p2p_mode": "files", "env": {}})
    assert r["status"] == "resolved", r
    assert r["p2p_mode"] == "files"


@needs_git
def test_grade_unresolved_wrong_and_baseline(ad, repo):
    for patch in (WRONG, ""):
        r = _grade(ad, repo, patch)
        assert r["status"] == "unresolved"
        assert r["f2p_ok"] is False
        assert r["error_kind"] == "f2p_failed"
    assert _grade(ad, repo, FIX)["status"] == "resolved"


@needs_git
def test_grade_bad_patch_apply(ad, repo):
    bad = "diff --git a/nope.py b/nope.py\n--- a/nope.py\n+++ b/nope.py\n@@ -1 +1 @@\n-a\n+b\n"
    r = _grade(ad, repo, bad)
    assert r["status"] == "unresolved"
    assert r["error_kind"] == "patch_apply_failed"


@needs_git
def test_grade_tampered_tests_restored(ad, repo):
    weaken = ("diff --git a/tests/test_new.py b/tests/test_new.py\n"
              "new file mode 100644\n--- /dev/null\n+++ b/tests/test_new.py\n"
              "@@ -0,0 +1,2 @@\n+def test_add():\n+    assert True\n")
    r = _grade(ad, repo, weaken)
    assert r["tests_tampered"] is True
    assert r["status"] == "unresolved"


@needs_git
def test_grade_monkeypatched_run_pytest(ad, repo, monkeypatch):
    calls = []

    def fake(venv, rd, ids, env=None, timeout=1):
        calls.append(list(ids))
        return {"rc": 0, "passed": len(ids), "failed": 0, "errors": 0,
                "timeout": False, "out_tail": "SECRET_OUT"}
    monkeypatch.setattr(ad, "run_pytest", fake)
    r = _grade(ad, repo, FIX)
    assert r["status"] == "resolved"
    assert calls[0] == ["tests/test_new.py::test_add"]
    assert "SECRET_OUT" not in json.dumps(r)


# (6) CLI / sanitizer
def test_sanitize_argv(ad):
    out = ad._sanitize_argv(["--live", "--token", "SECRETTOK", "--token=SECRETTOK2",
                             "--only", "a__b-1", "--url", "http://127.0.0.1:1"])
    blob = " ".join(out)
    assert "SECRETTOK" not in blob
    assert "--live" in out and "a__b-1" in out
    assert "--token=[REDACTED]" in out


def _manifest(tmp_path):
    inst = {
        "instance_id": "proj__repo-1", "repo": "proj/repo", "base_commit": "a" * 40,
        "problem_statement": "p", "test_patch": "diff --git a/t.py b/t.py\n+x\n", "patch": "g",
        "FAIL_TO_PASS": ["t.py::a"], "PASS_TO_PASS": [],
    }
    p = tmp_path / "m.json"
    p.write_text(json.dumps({"dataset": "d", "split": "s", "instances": [inst]}))
    return p


def test_cli_errors_and_offline_modes(ad, tmp_path, capsys):
    m = _manifest(tmp_path)
    assert ad.main(["--manifest", str(tmp_path / "missing.json"), "--dry-run"]) == 2
    assert ad.main(["--manifest", str(m), "--dry-run", "--only", "nope__x-1"]) == 2
    capsys.readouterr()
    assert ad.main(["--manifest", str(m), "--list"]) == 0
    assert "proj__repo-1" in capsys.readouterr().out
    assert ad.main(["--manifest", str(m), "--dry-run"]) == 0
    assert json.loads(capsys.readouterr().out)["mode"] == "dry-run"
    assert ad.main(["--manifest", str(m)]) == 2
    assert ad.main(["--manifest", str(m), "--live", "--only", "nope__x-1"]) == 2
    bad_specs = tmp_path / "bad.json"
    bad_specs.write_text("{")
    assert ad.main(["--manifest", str(m), "--live", "--specs", str(bad_specs)]) == 2


def test_cli_live_rejects_remote_url(ad, tmp_path):
    m = _manifest(tmp_path)
    rc = ad.main(["--manifest", str(m), "--live", "--url", "http://203.0.113.5:7125",
                  "--token", "tok", "--workdir", str(tmp_path / "w")])
    assert rc == 2
