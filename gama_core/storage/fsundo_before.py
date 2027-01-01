"""Extracted from gama_harness (_fsundo_before) into gama_core.storage.fsundo_before; live harness context resolved at call time."""


def _fsundo_before(harness, name, args):
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _fsundo_enabled = h._fsundo_enabled
    _fsundo_paths = h._fsundo_paths
    try:
        if not _fsundo_enabled():
            return
        if name not in ("fs_write", "fs_edit", "multi_file_edit", "apply_patch", "file_put"):
            return
        _p = _fsundo_paths(args or {})
        if not _p:
            return
        _sid = None
        try:
            _sid = _CUR_SID_V.get()
        except Exception:
            _sid = None
        import gama_fsundo as _fu
        _fu.create(_sid or "anon", _p, max_mb=5)
    except Exception:
        pass

