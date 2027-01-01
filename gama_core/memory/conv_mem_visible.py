"""Extracted from gama_harness (_conv_mem_visible) into gama_core.memory.conv_mem_visible; live harness context resolved at call time."""


def _conv_mem_visible(harness, tok, exclude_sid=""):
    h = harness
    _CONV_MEM_LOCK = h._CONV_MEM_LOCK
    _CONV_MEM_TURNS = h._CONV_MEM_TURNS
    _conv_mem_ensure = h._conv_mem_ensure
    _is_owner_token = h._is_owner_token
    _sess_can_access = h._sess_can_access
    _token_admin_ok = h._token_admin_ok
    os = h.os
    _conv_mem_ensure()
    with _CONV_MEM_LOCK:
        _items = list(_CONV_MEM_TURNS.values())
    _tok = str(tok or "")
    try:
        _all = bool(_token_admin_ok(_tok) or _is_owner_token(_tok)
                    or str(os.environ.get("GAMA_CONV_MEMORY_ALL", "0")).strip().lower() in ("1", "true", "on", "yes"))
    except Exception:
        _all = False
    _ex = str(exclude_sid or "")
    _out = []
    for _it in _items:
        _s = str(_it.get("sid") or "")
        if not _s or (_ex and _s == _ex):
            continue
        if not _all:
            try:
                if not _sess_can_access(_s, _tok, False):
                    continue
            except Exception:
                continue
        _out.append(_it)
    return _out

