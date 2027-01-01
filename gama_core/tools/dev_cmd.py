"""Extracted from gama_harness (gama_dev_cmd); live harness context resolved at call time."""


def dev_cmd(harness, kind, action, cwd, fix):
    """NATIVE_TOOLS_7_V1: deterministic command (argv, without shell operators)."""
    h = harness
    _dev_bin = h._dev_bin
    _dev_have = h._dev_have
    _dev_npx_has = h._dev_npx_has
    _dev_pkg_scripts = h._dev_pkg_scripts
    _dev_py_files = h._dev_py_files
    _repo_py = h._repo_py
    os = h.os
    _has = lambda *ns: any(os.path.exists(os.path.join(cwd, n)) for n in ns)
    if kind == "python":
        if action == "lint":
            if _dev_have("ruff"):
                _a = ["ruff", "check"] + (["--fix"] if fix else []) + ["."]
                return {"argv": _a, "tool": "ruff"}
            if _dev_have("flake8"):
                return {"argv": ["flake8", "."], "tool": "flake8"}
            return {"err": "ruff/flake8 is not installed (lint)"}
        if action == "format":
            if _dev_have("ruff"):
                _a = ["ruff", "format"] + ([] if fix else ["--check"]) + ["."]
                return {"argv": _a, "tool": "ruff"}
            if _dev_have("black"):
                _a = ["black", "."] if fix else ["black", "--check", "."]
                return {"argv": _a, "tool": "black"}
            return {"err": "ruff/black is not installed (format)"}
        if action == "typecheck":
            if _dev_have("mypy"):
                return {"argv": ["mypy", "--no-error-summary", "."], "tool": "mypy"}
            if _dev_have("pyright"):
                return {"argv": ["pyright"], "tool": "pyright"}
            if _dev_have("npx") and _dev_npx_has("pyright"):
                return {"argv": ["npx", "--no-install", "pyright"], "tool": "pyright", "note": "pyright via npx --no-install"}
            if _dev_have("ruff"):
                return {"argv": ["ruff", "check", "--select", "E9,F63,F7,F82", "."], "tool": "ruff",
                        "note": "mypy/pyright not installed; ruff syntax check"}
            return {"err": "mypy/pyright nisu instalirani (typecheck)"}
        if action == "test":
            # DEV_TEST_TESTS_DIR_V1 (2026-10-22): root pytest collection crashes on scripts with sys.exit
            if os.path.isdir(os.path.join(cwd, "tests")):
                return {"argv": [_repo_py(cwd), "-m", "pytest", "-q", "tests/"], "tool": "pytest",
                        "note": "root excluded: only tests/ are run"}
            if _dev_have("pytest") or _has("pytest.ini", "pyproject.toml", "setup.cfg", "tox.ini"):
                return {"argv": [_repo_py(cwd), "-m", "pytest", "-q"], "tool": "pytest"}
            _files = _dev_py_files(cwd)
            if _files:
                return {"argv": ["python3", "-m", "py_compile"] + _files, "tool": "py_compile", "note": "fallback py_compile"}
            return {"err": "no pytest or .py files"}
        if action == "build":
            if not _dev_py_files(cwd, 1):
                return {"err": "no .py files for build"}
            return {"argv": ["python3", "-m", "compileall", "-q", "."], "tool": "compileall",
                    "note": "python build = syntax/bytecode compileall"}
    if kind == "node":
        _sc = _dev_pkg_scripts(cwd)
        _keys = {"lint": ("lint",), "format": ("format",), "build": ("build",),
                 "typecheck": ("typecheck", "type-check", "tsc"), "test": ("test",)}[action]
        for _k in _keys:
            if _k in _sc:
                _a = ["npm", "run", _k] + ([] if fix else ["--silent"])
                return {"argv": _a, "tool": "npm:" + _k}
        if action == "format":
            _b = _dev_bin(cwd, "prettier")
            if _b:
                return {"argv": _b + (["--write", "."] if fix else ["--check", "."]), "tool": "prettier"}
            return {"err": "no package.json format script or prettier"}
        if action in ("typecheck", "build"):
            _b = _dev_bin(cwd, "tsc")
            if _b:
                return {"argv": _b + ["--noEmit"], "tool": "tsc",
                        "note": ("build fallback = tsc --noEmit" if action == "build" else "")}
            return {"err": "no script or tsc"}
        if action == "lint":
            _b = _dev_bin(cwd, "eslint")
            if _b:
                return {"argv": _b + ["."], "tool": "eslint"}
            _b = _dev_bin(cwd, "prettier")
            if _b:
                return {"argv": _b + ["--check", "."], "tool": "prettier", "note": "no eslint; prettier --check"}
            return {"err": "no lint script, eslint, or prettier"}
        if action == "test":
            _b = _dev_bin(cwd, "jest")
            if _b:
                return {"argv": _b + ["--ci"], "tool": "jest"}
            return {"err": "no test script or jest"}
    if kind == "rust":
        if not _dev_have("cargo"):
            return {"err": "cargo is not installed"}
        _m = {"lint": ["cargo", "clippy", "--quiet", "--", "-D", "warnings"],
              "format": ["cargo", "fmt"] + ([] if fix else ["--", "--check"]),
              "build": ["cargo", "build"], "typecheck": ["cargo", "check"], "test": ["cargo", "test"]}
        return {"argv": _m[action], "tool": "cargo"}
    if kind == "go":
        if not _dev_have("go"):
            return {"err": "go is not installed"}
        _m = {"lint": ["go", "vet", "./..."], "build": ["go", "build", "./..."],
              "typecheck": ["go", "vet", "./..."], "test": ["go", "test", "./..."]}
        if action == "format":
            _a = ["gofmt"] + (["-w"] if fix else ["-l"]) + ["."]
            return {"argv": _a, "tool": "gofmt"}
        return {"argv": _m[action], "tool": "go"}
    return {"err": "unknown project type: %s" % kind}


