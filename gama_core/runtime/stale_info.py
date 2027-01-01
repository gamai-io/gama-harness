"""Extracted from gama_harness (_stale_info) into gama_core.runtime.stale_info; live harness context resolved at call time."""


def _stale_info(harness):
    h = harness
    _file_sha16 = h._file_sha16
    _run_ident = h._run_ident
    _version = h._version
    os = h.os
    __file__ = h.__file__
    _rid = _run_ident()
    try:
        import gama_build as _GB
        _cur = _GB.fingerprint(os.path.dirname(os.path.abspath(__file__)))
        _changed = _GB.changed_since(_rid.get("files") or {})
    except Exception:
        _cur = _file_sha16(os.path.abspath(__file__))
        _changed = []
    return {"running_ver": _rid["ver"], "running_build": _rid["sha"],
            "file_ver": _version(), "file_build": _cur,
            "started": int(_rid["started"] or 0),
            "changed": _changed,
            "stale": bool(_cur and _rid["sha"] and _cur != _rid["sha"])}

