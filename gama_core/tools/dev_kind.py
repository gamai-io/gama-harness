"""Extracted from gama_harness (_dev_kind) into gama_core.tools.dev_kind; live harness context resolved at call time."""


def _dev_kind(harness, cwd):
    h = harness
    os = h.os
    _has = lambda *ns: any(os.path.exists(os.path.join(cwd, n)) for n in ns)
    if _has("package.json"):
        return "node"
    if _has("Cargo.toml"):
        return "rust"
    if _has("go.mod"):
        return "go"
    if _has("pyproject.toml", "setup.py", "setup.cfg", "pytest.ini", "tox.ini", "requirements.txt"):
        return "python"
    if os.path.isdir(os.path.join(cwd, "tests")):
        return "python"
    try:
        for _dp, _dn, _fn in os.walk(cwd):
            _dn[:] = [d for d in _dn if d not in (".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", "target")]
            for _f in _fn:
                if _f.endswith(".py"):
                    return "python"
                if _f.endswith((".ts", ".tsx")):
                    return "node"
                if _f.endswith(".go"):
                    return "go"
                if _f.endswith(".rs"):
                    return "rust"
    except Exception:
        pass
    return "python"

