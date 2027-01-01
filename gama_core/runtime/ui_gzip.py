"""Extracted from gama_harness (_ui_gzip) into gama_core.runtime.ui_gzip; live harness context resolved at call time."""


def _ui_gzip(harness, name, data):
    """UI_GZIP_V1: compress UI asset (cache by mtime/size); only if the client sends gzip."""
    h = harness
    _UI_DIR = h._UI_DIR
    _UI_GZ_CACHE = h._UI_GZ_CACHE
    os = h.os
    try:
        import gzip as _gz
        _p = os.path.join(_UI_DIR, str(name or ""))
        _st = os.stat(_p)
        _key = (str(name or ""), int(_st.st_mtime_ns), int(_st.st_size))
        _b = _UI_GZ_CACHE.get(_key)
        if _b is None:
            if len(_UI_GZ_CACHE) > 96:
                _UI_GZ_CACHE.clear()
            _b = _gz.compress(data, compresslevel=6)
            _UI_GZ_CACHE[_key] = _b
        return _b
    except Exception:
        return None

