"""Extracted from gama_harness (_tool_token_scope_ok) into gama_core.security.tool_token_scope_ok; live harness context resolved at call time."""


def _tool_token_scope_ok(harness, name, args=None, token=None, sid=None):
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _DANGER_TOOL_NAMES = h._DANGER_TOOL_NAMES
    _SCOPE_BY_SID = h._SCOPE_BY_SID
    _cur_sid_now = h._cur_sid_now
    _is_owner_token = h._is_owner_token
    _superadmin = h._superadmin
    _token_admin_ok = h._token_admin_ok
    _tool_canon = h._tool_canon
    try:
        _nm = str(name or "").strip().lower()
        try:
            _cn = str(_tool_canon(_nm) or _nm).lower()
        except Exception:
            _cn = _nm
        _danger = ((_nm in _DANGER_TOOL_NAMES) or (_cn in _DANGER_TOOL_NAMES)
                   or _nm.startswith(("subagent", "sister"))
                   or _cn.startswith(("subagent", "sister")))
        if not _danger:
            return True
        _tok = str(token if token is not None else (_CUR_TOKEN_V.get() or ""))
        if _tok:
            return bool(_token_admin_ok(_tok) or _is_owner_token(_tok))
        # non-owner/non-admin tokens (see _scope_uid_from_token).
        _sid = str(sid if sid is not None else "")
        if not _sid:
            try:
                _sid = str(_CUR_SID_V.get() or "")
            except Exception:
                _sid = ""
            if not _sid:
                try:
                    _sid = str(_cur_sid_now() or "")
                except Exception:
                    _sid = ""
        if _sid and _sid in _SCOPE_BY_SID:
            return bool(_superadmin(_sid))
        return True
    except Exception:
        return True

