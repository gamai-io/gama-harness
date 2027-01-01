"""Batch 158: static checks for the minimal mypy gate in pyproject.toml / CI."""
import ast
import os

import pytest

try:
    import tomllib
except ModuleNotFoundError:  # py3.10
    tomllib = pytest.importorskip("tomli")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

NEW_MODULES = [
    "harness_paths", "startup_wiring", "wiring_types", "small_helpers",
    "optional_modules", "mcp_bridge_wiring", "prompt_wiring",
    "requests_keepalive", "public_profile_overrides", "tool_catalog",
    "tool_catalog_late", "handler_paths",
]


def _pyproject():
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as f:
        return tomllib.load(f)


def _ci_text():
    with open(os.path.join(ROOT, ".github", "workflows", "ci.yml"), encoding="utf-8") as f:
        return f.read()


def _mypy_files():
    files = _pyproject()["tool"]["mypy"]["files"]
    if isinstance(files, str):
        files = [x.strip() for x in files.split(",") if x.strip()]
    return list(files)


def test_dev_extra_includes_mypy():
    dev = _pyproject()["project"]["optional-dependencies"]["dev"]
    assert "mypy>=1.10" in dev


def test_mypy_config():
    m = _pyproject()["tool"]["mypy"]
    assert m["python_version"] == "3.10"
    assert m["ignore_missing_imports"] is True
    assert m["follow_imports"] == "silent"


def test_mypy_files_cover_targets():
    norm = [f.replace("\\", "/").rstrip("/") for f in _mypy_files()]
    assert any(f == "gama_core/security" or f.startswith("gama_core/security/") for f in norm)
    stems = {os.path.splitext(os.path.basename(f))[0] for f in norm}
    missing = [m for m in NEW_MODULES if m not in stems]
    assert not missing, missing


def test_mypy_targets_exist_and_parse():
    for f in _mypy_files():
        p = os.path.join(ROOT, f)
        assert os.path.exists(p), f
        if os.path.isdir(p):
            paths = []
            for d, _, names in os.walk(p):
                paths += [os.path.join(d, n) for n in names if n.endswith(".py")]
            assert paths, f
        else:
            paths = [p]
        for py in paths:
            with open(py, encoding="utf-8") as fh:
                ast.parse(fh.read(), filename=py)


def test_ruff_select():
    sel = _pyproject()["tool"]["ruff"]["lint"]["select"]
    for code in ("E9", "F63", "F7", "F82"):
        assert code in sel


def test_ci_steps():
    ci = _ci_text()
    assert "python3 scripts/check_status_counts.py" in ci
    assert "ruff check ." in ci
    run_lines = [l.strip() for l in ci.splitlines() if l.strip().startswith(("run:", "- run:"))]
    assert any("mypy" in l and "pip install" not in l for l in run_lines), "mypy run step missing"
    assert any("pip install" in l and "mypy" in l for l in run_lines), "mypy not installed"
