"""Extracted from gama_harness (_perm_read_fs) into gama_core.security.perm_read_fs; live harness context resolved at call time."""


def _perm_read_fs(harness):
    """Load permissions.json (no leak if corrupt -> empty)."""
    h = harness
    _PERM_FILE = h._PERM_FILE
    json = h.json
    try:
        with open(_PERM_FILE, "r", encoding="utf-8") as _f:
            _d = json.load(_f)
        if not isinstance(_d, dict):
            return {"version": 1, "projects": {}}
        _d.setdefault("version", 1)
        if not isinstance(_d.get("projects"), dict):
            _d["projects"] = {}
        return _d
    except Exception:
        return {"version": 1, "projects": {}}

