"""Extracted from gama_harness (_rewind_fs_create) into gama_core.storage.rewind_fs_create; live harness context resolved at call time."""


def _rewind_fs_create(harness, sid, paths=None):
    """RW_FILES_V1: fsundo checkpoint BEFORE the prompt. Returns {id,files} or None if unavailable."""
    h = harness
    _rewind_fs_paths = h._rewind_fs_paths
    os = h.os
    try:
        if str(os.environ.get("GAMA_REWIND_FS", "1")).strip().lower() in ("0", "false", "off", "no"):
            return None
        _paths = list(paths if paths is not None else _rewind_fs_paths(sid))
        if not _paths:
            return None
        import gama_fsundo as _fu
        try:
            _mb = float(os.environ.get("GAMA_REWIND_FS_MAX_MB", "20"))
        except Exception:
            _mb = 20.0
        _res = _fu.create(str(sid or "default"), _paths, max_mb=_mb)
        if not isinstance(_res, dict) or not _res.get("ok"):
            return None
        return {"id": str(_res.get("id") or ""), "files": list(_res.get("files") or [])}
    except Exception:
        return None

