"""Extracted from gama_harness (_media_resolve) into gama_core.media.media_resolve; live harness context resolved at call time."""


def _media_resolve(harness, sid, raw):
    """MEDIA_RESOLVE_V3: only resolve files inside this session's uploads/<sid> directory.
    Prevents `/chat files:["/etc/passwd"]` / providers.json prompt-injection reads."""
    h = harness
    DATA_DIR = h.DATA_DIR
    _safe_filename = h._safe_filename
    _safe_sid = h._safe_sid
    os = h.os
    try:
        _raw = str(raw or "")
        if not _raw:
            return ""
        _sdir = os.path.realpath(os.path.join(DATA_DIR, "uploads", _safe_sid(sid)))
        _base = os.path.basename(_raw)
        if not _base or _base in (".", ".."):
            return ""
        _cands = [os.path.join(_sdir, _base),
                  os.path.join(_sdir, _safe_filename(_base)),
                  os.path.join(_sdir, _safe_sid(_base))]
        if os.path.isabs(_raw):
            _cands.insert(0, _raw)
        for _c in _cands:
            if not _c or not os.path.isfile(_c):
                continue
            _rp = os.path.realpath(_c)
            if not _rp.startswith(_sdir + os.sep):
                continue
            return _rp
    except Exception:
        pass
    return ""

