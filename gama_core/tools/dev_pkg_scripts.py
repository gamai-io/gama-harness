"""Extracted from gama_harness (_dev_pkg_scripts) into gama_core.tools.dev_pkg_scripts; live harness context resolved at call time."""


def _dev_pkg_scripts(harness, cwd):
    h = harness
    json = h.json
    os = h.os
    try:
        with open(os.path.join(cwd, "package.json"), encoding="utf-8") as _f:
            _d = json.load(_f) or {}
        _s = _d.get("scripts") or {}
        return _s if isinstance(_s, dict) else {}
    except Exception:
        return {}

