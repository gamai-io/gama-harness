"""Extracted from gama_harness (_slash_init_impl) into gama_core.sessions.slash_init_impl; live harness context resolved at call time."""


def _slash_init_impl(harness, cwd=""):
    h = harness
    _cwd_effective = h._cwd_effective
    os = h.os
    try:
        _d = str(cwd or "").strip() or _cwd_effective() or os.getcwd()
        _d = os.path.realpath(_d)
        if not os.path.isdir(_d):
            return {"ok": False, "say": "Folder does not exist: %s" % _d}
        _p = os.path.join(_d, "AGENTS.md")
        if os.path.isfile(_p):
            return {"ok": True, "say": "AGENTS.md already exists: %s" % _p, "path": _p}
        _files = []
        try:
            _files = sorted([x for x in os.listdir(_d) if not x.startswith(".")])[:40]
        except Exception:
            pass
        _body = "# AGENTS.md\n\n## Project\n- Path: %s\n- Files: %s\n\n## Guidance\n- Inspect files before editing; make minimal focused changes.\n- Run tests/build after changes and report real command output.\n" % (
            _d, ", ".join(_files[:20]) or "(empty)")
        with open(_p, "w", encoding="utf-8") as _f:
            _f.write(_body)
        return {"ok": True, "say": "Created %s" % _p, "path": _p}
    except Exception as _e:
        return {"ok": False, "say": "init error: %s" % str(_e)[:160]}

