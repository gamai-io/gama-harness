"""Extracted from gama_harness (_rewind_fs_paths) into gama_core.storage.rewind_fs_paths; live harness context resolved at call time."""


def _rewind_fs_paths(harness, sid):
    """RW_FILES_V1: paths for fsundo checkpoint (env GAMA_REWIND_FS_PATHS or files from CHANGES_V1 for sid)."""
    h = harness
    _ct_index_load = h._ct_index_load
    _re = h._re
    log = h.log
    os = h.os
    time = h.time
    _raw = os.environ.get("GAMA_REWIND_FS_PATHS", "")
    if _raw:
        _out = []
        for _p in _re.split(r"[,\n]", _raw):
            _p = _p.strip()
            if _p and os.path.exists(_p) and _p not in _out:
                _out.append(_p)
        return _out
    try:
        _out = []
        _idx = _ct_index_load()
        _mine = [it for it in _idx if str(it.get("sid") or "") == str(sid or "") and str(sid or "")]
        # REWIND_FS_FALLBACK_V1: tool thread ne nosi sid -> nedavne NEATRIBUTRANE izmjene
        if (not _mine) and str(sid or ""):
            _now = time.time()
            _mine = [it for it in _idx
                     if not str(it.get("sid") or "") and (float(it.get("ts") or 0) > _now - 180)]
            if _mine:
                log("REWIND_FS_FALLBACK_V1 sid=%s preuzeto %d neatribuiranih izmjena" % (
                    str(sid)[:30], len(_mine)))
        for _it in _mine:
            for _f in (_it.get("files") or []):
                _p = _f.get("path") if isinstance(_f, dict) else None
                if isinstance(_p, str) and _p and os.path.exists(_p) and _p not in _out:
                    _out.append(_p)
        return _out[-200:]
    except Exception:
        return []

