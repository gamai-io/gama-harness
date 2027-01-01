"""Extracted from gama_harness (_code_test_cmd) into gama_core.tools.code_test_cmd; live harness context resolved at call time."""


def _code_test_cmd(harness, proj):
    """CODE_TEST_CMD_V1: only when clear markers exist in the project; never randomly."""
    h = harness
    os = h.os
    sys = h.sys
    try:
        if not proj or not os.path.isdir(proj) or proj in ("/", "/opt", "~", "/tmp", "/usr"):
            return None
        _has = lambda n: os.path.exists(os.path.join(proj, n))
        if _has("pyproject.toml") or _has("pytest.ini") or _has("tox.ini") or _has("conftest.py") or _has("setup.py"):
            return [sys.executable, "-m", "pytest", "-q"]
        try:
            if any(f.startswith("test_") and f.endswith(".py") for f in os.listdir(proj)):
                return [sys.executable, "-m", "pytest", "-q"]
        except Exception:
            pass
        if os.path.isdir(os.path.join(proj, "tests")):
            return [sys.executable, "-m", "pytest", "-q"]
        if _has("package.json"):
            return ["npm", "test", "--silent"]
        if _has("go.mod"):
            return ["go", "test", "./..."]
        if _has("Cargo.toml"):
            return ["cargo", "test", "-q"]
    except Exception:
        pass
    return None

