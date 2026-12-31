"""Offline characterization tests for gama_dev_cmd.dev_cmd and the harness wrapper."""
import os as _real_os
import sys
import types

import pytest

sys.path.insert(0, _real_os.path.dirname(_real_os.path.dirname(_real_os.path.dirname(_real_os.path.abspath(__file__)))))

from gama_dev_cmd import dev_cmd  # noqa: E402


def make_h(have=(), npx_has=(), scripts=None, bins=None, py_files=None, repo_py="PY"):
    calls = {"py_files": [], "bin": []}
    bins = bins or {}

    def _dev_bin(cwd, name):
        calls["bin"].append((cwd, name))
        return list(bins.get(name, []))

    def _dev_py_files(cwd, limit=None):
        calls["py_files"].append((cwd, limit))
        files = list(py_files or [])
        return files[:limit] if limit else files

    h = types.SimpleNamespace(
        _dev_bin=_dev_bin,
        _dev_have=lambda n: n in have,
        _dev_npx_has=lambda n: n in npx_has,
        _dev_pkg_scripts=lambda cwd: dict(scripts or {}),
        _dev_py_files=_dev_py_files,
        _repo_py=lambda cwd: repo_py,
        os=_real_os,
    )
    h.calls = calls
    return h


# ---------- python ----------
def test_py_lint_ruff_fix_and_nofix(tmp_path):
    h = make_h(have=("ruff", "flake8"))
    assert dev_cmd(h, "python", "lint", str(tmp_path), True) == {"argv": ["ruff", "check", "--fix", "."], "tool": "ruff"}
    assert dev_cmd(h, "python", "lint", str(tmp_path), False) == {"argv": ["ruff", "check", "."], "tool": "ruff"}


def test_py_lint_flake8_fallback_and_missing(tmp_path):
    assert dev_cmd(make_h(have=("flake8",)), "python", "lint", str(tmp_path), True) == {"argv": ["flake8", "."], "tool": "flake8"}
    r = dev_cmd(make_h(), "python", "lint", str(tmp_path), False)
    assert set(r) == {"err"} and "lint" in r["err"]


def test_py_format(tmp_path):
    c = str(tmp_path)
    h = make_h(have=("ruff", "black"))
    assert dev_cmd(h, "python", "format", c, True)["argv"] == ["ruff", "format", "."]
    assert dev_cmd(h, "python", "format", c, False)["argv"] == ["ruff", "format", "--check", "."]
    h = make_h(have=("black",))
    assert dev_cmd(h, "python", "format", c, True) == {"argv": ["black", "."], "tool": "black"}
    assert dev_cmd(h, "python", "format", c, False) == {"argv": ["black", "--check", "."], "tool": "black"}
    assert "err" in dev_cmd(make_h(), "python", "format", c, False)


def test_py_typecheck_chain(tmp_path):
    c = str(tmp_path)
    assert dev_cmd(make_h(have=("mypy", "pyright")), "python", "typecheck", c, False) == {
        "argv": ["mypy", "--no-error-summary", "."], "tool": "mypy"}
    assert dev_cmd(make_h(have=("pyright",)), "python", "typecheck", c, False) == {"argv": ["pyright"], "tool": "pyright"}
    r = dev_cmd(make_h(have=("npx", "ruff"), npx_has=("pyright",)), "python", "typecheck", c, False)
    assert r["argv"] == ["npx", "--no-install", "pyright"] and r["tool"] == "pyright" and "npx" in r["note"]
    # npx present but without pyright -> ruff fallback
    r = dev_cmd(make_h(have=("npx", "ruff")), "python", "typecheck", c, False)
    assert r["argv"] == ["ruff", "check", "--select", "E9,F63,F7,F82", "."]
    assert r["tool"] == "ruff" and "note" in r
    # npx_has true but npx missing
    r = dev_cmd(make_h(npx_has=("pyright",)), "python", "typecheck", c, False)
    assert set(r) == {"err"}


def test_py_test_tests_dir(tmp_path):
    (tmp_path / "tests").mkdir()
    r = dev_cmd(make_h(repo_py="/venv/py"), "python", "test", str(tmp_path), False)
    assert r["argv"] == ["/venv/py", "-m", "pytest", "-q", "tests/"]
    assert r["tool"] == "pytest" and "tests/" in r["note"]


def test_py_test_tests_file_not_dir(tmp_path):
    (tmp_path / "tests").write_text("x")
    r = dev_cmd(make_h(), "python", "test", str(tmp_path), False)
    assert r == {"err": "no pytest or .py files"}


def test_py_test_pytest_have_or_config(tmp_path):
    c = str(tmp_path)
    r = dev_cmd(make_h(have=("pytest",)), "python", "test", c, False)
    assert r == {"argv": ["PY", "-m", "pytest", "-q"], "tool": "pytest"}
    for name in ("pytest.ini", "pyproject.toml", "setup.cfg", "tox.ini"):
        d = tmp_path / name.replace(".", "_")
        d.mkdir()
        (d / name).write_text("")
        assert dev_cmd(make_h(), "python", "test", str(d), False)["argv"] == ["PY", "-m", "pytest", "-q"]


def test_py_test_py_compile_fallback_and_none(tmp_path):
    r = dev_cmd(make_h(py_files=["a.py", "b.py"]), "python", "test", str(tmp_path), False)
    assert r["argv"] == ["python3", "-m", "py_compile", "a.py", "b.py"]
    assert r["tool"] == "py_compile" and r["note"] == "fallback py_compile"
    assert dev_cmd(make_h(), "python", "test", str(tmp_path), False) == {"err": "no pytest or .py files"}


def test_py_build(tmp_path):
    h = make_h(py_files=["a.py", "b.py"])
    r = dev_cmd(h, "python", "build", str(tmp_path), False)
    assert r["argv"] == ["python3", "-m", "compileall", "-q", "."] and r["tool"] == "compileall" and "note" in r
    assert h.calls["py_files"] == [(str(tmp_path), 1)]
    assert dev_cmd(make_h(), "python", "build", str(tmp_path), False) == {"err": "no .py files for build"}


def test_py_unsupported_action_falls_to_unknown(tmp_path):
    r = dev_cmd(make_h(), "python", "install", str(tmp_path), False)
    assert r == {"err": "unknown project type: python"}


# ---------- node ----------
@pytest.mark.parametrize("action,scripts,key", [
    ("lint", {"lint": "x"}, "lint"),
    ("format", {"format": "x"}, "format"),
    ("build", {"build": "x"}, "build"),
    ("test", {"test": "x"}, "test"),
    ("typecheck", {"typecheck": "x", "tsc": "y"}, "typecheck"),
    ("typecheck", {"type-check": "x", "tsc": "y"}, "type-check"),
    ("typecheck", {"tsc": "y"}, "tsc"),
])
def test_node_scripts(tmp_path, action, scripts, key):
    h = make_h(scripts=scripts)
    assert dev_cmd(h, "node", action, str(tmp_path), True) == {"argv": ["npm", "run", key], "tool": "npm:" + key}
    assert dev_cmd(h, "node", action, str(tmp_path), False) == {"argv": ["npm", "run", key, "--silent"], "tool": "npm:" + key}
    assert h.calls["bin"] == []


def test_node_format_prettier(tmp_path):
    h = make_h(bins={"prettier": ["npx", "--no-install", "prettier"]})
    assert dev_cmd(h, "node", "format", str(tmp_path), True) == {
        "argv": ["npx", "--no-install", "prettier", "--write", "."], "tool": "prettier"}
    assert dev_cmd(h, "node", "format", str(tmp_path), False)["argv"][-2:] == ["--check", "."]
    assert dev_cmd(make_h(), "node", "format", str(tmp_path), False) == {"err": "no package.json format script or prettier"}


def test_node_typecheck_build_tsc(tmp_path):
    h = make_h(bins={"tsc": ["/n/tsc"]})
    r = dev_cmd(h, "node", "typecheck", str(tmp_path), False)
    assert r == {"argv": ["/n/tsc", "--noEmit"], "tool": "tsc", "note": ""}
    r = dev_cmd(h, "node", "build", str(tmp_path), False)
    assert r["note"] == "build fallback = tsc --noEmit" and r["argv"] == ["/n/tsc", "--noEmit"]
    for a in ("typecheck", "build"):
        assert dev_cmd(make_h(), "node", a, str(tmp_path), False) == {"err": "no script or tsc"}


def test_node_lint_fallbacks(tmp_path):
    c = str(tmp_path)
    h = make_h(bins={"eslint": ["/n/eslint"], "prettier": ["/n/prettier"]})
    assert dev_cmd(h, "node", "lint", c, False) == {"argv": ["/n/eslint", "."], "tool": "eslint"}
    h = make_h(bins={"prettier": ["/n/prettier"]})
    r = dev_cmd(h, "node", "lint", c, False)
    assert r["argv"] == ["/n/prettier", "--check", "."] and r["tool"] == "prettier" and "note" in r
    assert dev_cmd(make_h(), "node", "lint", c, False) == {"err": "no lint script, eslint, or prettier"}


def test_node_test_jest(tmp_path):
    c = str(tmp_path)
    assert dev_cmd(make_h(bins={"jest": ["/n/jest"]}), "node", "test", c, False) == {"argv": ["/n/jest", "--ci"], "tool": "jest"}
    assert dev_cmd(make_h(), "node", "test", c, False) == {"err": "no test script or jest"}


def test_node_unknown_action_keyerror(tmp_path):
    with pytest.raises(KeyError):
        dev_cmd(make_h(), "node", "install", str(tmp_path), False)


# ---------- rust / go / unknown ----------
def test_rust(tmp_path):
    c = str(tmp_path)
    assert dev_cmd(make_h(), "rust", "build", c, False) == {"err": "cargo is not installed"}
    h = make_h(have=("cargo",))
    assert dev_cmd(h, "rust", "lint", c, False) == {"argv": ["cargo", "clippy", "--quiet", "--", "-D", "warnings"], "tool": "cargo"}
    assert dev_cmd(h, "rust", "format", c, True)["argv"] == ["cargo", "fmt"]
    assert dev_cmd(h, "rust", "format", c, False)["argv"] == ["cargo", "fmt", "--", "--check"]
    assert dev_cmd(h, "rust", "build", c, False)["argv"] == ["cargo", "build"]
    assert dev_cmd(h, "rust", "typecheck", c, False)["argv"] == ["cargo", "check"]
    assert dev_cmd(h, "rust", "test", c, False) == {"argv": ["cargo", "test"], "tool": "cargo"}
    with pytest.raises(KeyError):
        dev_cmd(h, "rust", "install", c, False)


def test_go(tmp_path):
    c = str(tmp_path)
    assert dev_cmd(make_h(), "go", "test", c, False) == {"err": "go is not installed"}
    h = make_h(have=("go",))
    assert dev_cmd(h, "go", "format", c, True) == {"argv": ["gofmt", "-w", "."], "tool": "gofmt"}
    assert dev_cmd(h, "go", "format", c, False) == {"argv": ["gofmt", "-l", "."], "tool": "gofmt"}
    for a, argv in (("lint", ["go", "vet", "./..."]), ("typecheck", ["go", "vet", "./..."]),
                    ("build", ["go", "build", "./..."]), ("test", ["go", "test", "./..."])):
        assert dev_cmd(h, "go", a, c, False) == {"argv": argv, "tool": "go"}
    with pytest.raises(KeyError):
        dev_cmd(h, "go", "install", c, False)


def test_unknown_kind(tmp_path):
    assert dev_cmd(make_h(), "ruby", "lint", str(tmp_path), False) == {"err": "unknown project type: ruby"}


# ---------- wrapper ----------
def test_harness_wrapper_forwards(monkeypatch):
    gh = pytest.importorskip("gama_harness")
    seen = []

    def fake(harness, kind, action, cwd, fix):
        seen.append((harness, kind, action, cwd, fix))
        return {"argv": ["x"], "tool": "t"}

    monkeypatch.setattr(gh, "_dev_cmd_core", fake)
    assert gh._dev_cmd("python", "lint", "/tmp/x", True) == {"argv": ["x"], "tool": "t"}
    assert seen == [(sys.modules["gama_harness"], "python", "lint", "/tmp/x", True)]


def test_harness_wrapper_real_core_shape(tmp_path):
    gh = pytest.importorskip("gama_harness")
    r = gh._dev_cmd("ruby", "lint", str(tmp_path), False)
    assert r == {"err": "unknown project type: ruby"}
    assert gh._dev_cmd_core is dev_cmd
