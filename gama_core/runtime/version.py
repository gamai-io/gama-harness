"""Extracted from gama_harness (_version) into gama_core.runtime.version; live harness context resolved at call time."""


def _version(harness):
    """Return contents of VERSION file (e.g. '1.1.0') or old constant as fallback."""
    h = harness
    _VERSION_CACHE = h._VERSION_CACHE
    _VERSION_FALLBACK = h._VERSION_FALLBACK
    _VERSION_FILE = h._VERSION_FILE
    os = h.os
    try:
        _mt = os.path.getmtime(_VERSION_FILE)
    except Exception:
        _mt = None
    if _mt is not None and _mt == _VERSION_CACHE["mtime"] and _VERSION_CACHE["val"]:
        return _VERSION_CACHE["val"]
    _val = ""
    if _mt is not None:
        try:
            with open(_VERSION_FILE, "r", encoding="utf-8", errors="replace") as _fh:
                _val = str(_fh.readline() or "").strip()
        except Exception:
            _val = ""
    if not _val:
        try:
            from importlib.metadata import version as _pkgver
            _val = str(_pkgver("gama-harness") or "").strip()
        except Exception:
            _val = ""
    _val = _val or _VERSION_FALLBACK
    _VERSION_CACHE["mtime"] = _mt
    _VERSION_CACHE["val"] = _val
    return _val

