"""Extracted from gama_harness (_artifact_note) into gama_core.text.artifact_note; live harness context resolved at call time."""


def _artifact_note(harness, path, tool=""):
    """Remember the file the tool ACTUALLY created (per-sid + SHA256 at creation time)."""
    h = harness
    _SESS_ARTIFACTS = h._SESS_ARTIFACTS
    _SESS_ARTIFACTS_LOCK = h._SESS_ARTIFACTS_LOCK
    _SESS_ARTIFACT_CAP = h._SESS_ARTIFACT_CAP
    _cur_sid_now = h._cur_sid_now
    _sha256_file = h._sha256_file
    os = h.os
    time = h.time
    try:
        _p = os.path.realpath(str(path))
        if not os.path.isfile(_p):
            return None
        _rec = {"path": _p, "size": os.path.getsize(_p), "sha256": _sha256_file(_p),
                "ts": time.time(), "tool": str(tool or "")}
        _s = _cur_sid_now()
        if _s:
            with _SESS_ARTIFACTS_LOCK:
                _lst = [x for x in (_SESS_ARTIFACTS.get(_s) or []) if x.get("path") != _p]
                _lst.append(_rec)
                _SESS_ARTIFACTS[_s] = _lst[-_SESS_ARTIFACT_CAP:]
        return _rec
    except Exception:
        return None

