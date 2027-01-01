"""Extracted from gama_harness (_mem_scope) into gama_core.memory.mem_scope; live harness context resolved at call time."""


def _mem_scope(harness):
    """MEM_SCOPE_V1 (2026-11-23): owner -> global; drugi token -> privatni scope user/<id>.
    Vraca (is_owner, uid, scope)."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _SCOPE_BY_SID = h._SCOPE_BY_SID
    _is_owner_token = h._is_owner_token
    hashlib = h.hashlib
    try:
        if _is_owner_token(_CUR_TOKEN_V.get()):
            return True, "", "global"
        _t = str(_CUR_TOKEN_V.get() or "")
        if not _t:
            try:
                _su = _SCOPE_BY_SID.get(str(_CUR_SID_V.get() or ""))
                if _su:
                    return False, str(_su), "user"
            except Exception:
                pass
            return True, "", "global"
        _uid = hashlib.sha256(_t.encode("utf-8", "replace")).hexdigest()[:12]
        return False, _uid, "user"
    except Exception:
        return True, "", "global"

