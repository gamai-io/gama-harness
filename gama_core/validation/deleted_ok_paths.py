"""Extracted from gama_harness (_deleted_ok_paths) into gama_core.validation.deleted_ok_paths; live harness context resolved at call time."""


def _deleted_ok_paths(harness, text, sid):
    """Return paths from session artifacts that were intentionally deleted (no longer exist).
    Only when the request is delete/rm and the path is mentioned in the text."""
    h = harness
    _artifacts_for = h._artifacts_for
    _delete_intent = h._delete_intent
    _path_in_text = h._path_in_text
    _re = h._re
    os = h.os
    try:
        if not _delete_intent(text):
            return []
        out = []
        _explicit = bool(_re.search(r"/", str(text or "")))
        for _tp in _re.findall(r"(/[^\s,;:()\[\]'\"]+)", str(text or ""))[:8]:
            _tp2 = _tp.rstrip("?.,;:!")
            if len(_tp2) > 3 and (not os.path.exists(_tp2)) and _tp2 not in out:
                out.append(_tp2)
        for _a in _artifacts_for(sid):
            _p = str((_a or {}).get("path") or "")
            if _p and (not os.path.isfile(_p)) and (not _explicit or _path_in_text(text, _p)) and _p not in out:
                out.append(_p)
        return out
    except Exception:
        return []

