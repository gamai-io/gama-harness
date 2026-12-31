"""Extracted from gama_harness (gama_nt7_diagnostics); live harness context resolved at call time."""


def nt7_diagnostics(harness, args):
    """NATIVE_TOOLS_7_V1: pyright/mypy/ruff, tsc, cargo check, go vet -> lista dijagnostika."""
    h = harness
    _default_tool_cwd = h._default_tool_cwd
    _dev_bin = h._dev_bin
    _dev_have = h._dev_have
    _dev_kind = h._dev_kind
    _dev_missing = h._dev_missing
    _dev_npx_has = h._dev_npx_has
    _dev_parse_diags = h._dev_parse_diags
    _dev_root = h._dev_root
    _nt_run = h._nt_run
    os = h.os
    _a = args if isinstance(args, dict) else {}
    _cwd_in = str(_a.get("cwd") or _default_tool_cwd()).strip()
    _cwd = _dev_root(_cwd_in)
    if not _cwd or not os.path.isdir(_cwd):
        return {"ok": False, "code": 403, "err": "cwd not allowed or does not exist: %s" % _cwd_in}
    _file = str(_a.get("file") or "").strip()
    _fp = ""
    if _file:
        _cand = _file if os.path.isabs(_file) else os.path.join(_cwd, _file)
        _fp = _dev_root(_cand)
        if not _fp or not os.path.isfile(_fp):
            return {"ok": False, "code": 403, "err": "file is not allowed or does not exist: %s" % _file}
    _kind = _dev_kind(_cwd)
    if _fp:
        _ext = os.path.splitext(_fp)[1].lower()
        _kind = {".py": "python", ".ts": "node", ".tsx": "node",
                 ".js": "node", ".jsx": "node", ".rs": "rust", ".go": "go"}.get(_ext, _kind)
    _target = _fp or _cwd
    _specs = []
    if _kind == "python":
        if _dev_have("pyright"):
            _specs = [(["pyright", _target], "pyright")]
        elif _dev_have("mypy"):
            _specs = [(["mypy", "--no-error-summary", _target], "mypy")]
        elif _dev_have("ruff"):
            _specs = [(["ruff", "check", "--output-format=concise", _target], "ruff")]
        elif _dev_have("npx") and _dev_npx_has("pyright"):
            _specs = [(["npx", "--no-install", "pyright", _target], "pyright")]
        else:
            return {"ok": False, "kind": _kind, "err": "no pyright/mypy/ruff for diagnostics"}
    elif _kind == "node":
        _b = _dev_bin(_cwd, "tsc")
        if _b and _b[0] == "npx" and not _dev_npx_has("tsc"):
            _b = []
        if not _b:
            return {"ok": False, "kind": _kind, "err": "tsc is not available (npx --no-install)"}
        _specs = [(_b + ["--noEmit", "--pretty", "false"] + ([_target] if _fp else []), "tsc")]
    elif _kind == "rust":
        if not _dev_have("cargo"):
            return {"ok": False, "kind": _kind, "err": "cargo is not installed"}
        _specs = [(["cargo", "check", "--message-format=short", "--quiet"], "cargo")]
    else:
        if not _dev_have("go"):
            return {"ok": False, "kind": _kind, "err": "go is not installed"}
        _specs = [(["go", "vet", "./..."], "go")]
    _r = None
    for _argv, _tool in _specs:
        _r = _nt_run(_argv, _cwd, 120)
        if _r.get("rc") is not None:
            break
    if not _r or _r.get("rc") is None:
        return {"ok": False, "kind": _kind, "err": str((_r or {}).get("err") or "dijagnostika nije pokrenuta")[:200],
                "cmd": str((_r or {}).get("cmd") or "")}
    _diags = _dev_parse_diags(_r.get("out", ""), _specs[-1][1])
    if _dev_missing(_r.get("out") or "") or (not _diags and _r.get("rc") not in (0, 1)):
        return {"ok": False, "kind": _kind, "tool": _specs[-1][1], "count": 0,
                "clean": False, "diagnostics": [], "cmd": _r.get("cmd"), "rc": _r.get("rc"),
                "ms": int(_r.get("ms") or 0), "cwd": _cwd, "target": _target,
                "err": "diagnostic tool is unavailable or returned no output",
                "out": (str(_r.get("out") or "")[-500:])}
    return {"ok": True, "kind": _kind, "tool": _specs[-1][1], "count": len(_diags),
            "clean": (len(_diags) == 0 and _r.get("rc") == 0), "diagnostics": _diags,
            "cmd": _r.get("cmd"), "rc": _r.get("rc"), "ms": int(_r.get("ms") or 0),
            "cwd": _cwd, "target": _target}


