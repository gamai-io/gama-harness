"""Extracted from gama_harness (gama_conv_memory_block); live harness context resolved at call time."""


def conv_memory_block(harness, text, sid=None):
    """CROSS_SESSION_CONV_MEMORY_V1: compact recent + query-relevant facts from OTHER sessions."""
    h = harness
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _conv_mem_enabled = h._conv_mem_enabled
    _conv_mem_line = h._conv_mem_line
    _conv_mem_score = h._conv_mem_score
    _conv_mem_tokens = h._conv_mem_tokens
    _conv_mem_visible = h._conv_mem_visible
    os = h.os
    try:
        if not _conv_mem_enabled():
            return ""
        _tok = str(_CUR_TOKEN_V.get() or "")
        _cur = str(sid or "")
        _items = _conv_mem_visible(_tok, exclude_sid=_cur)
        if not _items:
            return ""
        _items.sort(key=lambda x: (float(x.get("ts") or 0), int(x.get("seq") or 0)), reverse=True)
        try:
            _nrec = max(0, min(int(os.environ.get("GAMA_CONV_MEMORY_RECENT", "6") or 6), 20))
        except Exception:
            _nrec = 6
        try:
            _nhit = max(0, min(int(os.environ.get("GAMA_CONV_MEMORY_HITS", "5") or 5), 20))
        except Exception:
            _nhit = 5
        try:
            _budget = max(800, min(int(os.environ.get("GAMA_CONV_MEMORY_CHARS", "3200") or 3200), 12000))
        except Exception:
            _budget = 3200
        _recent = []
        _seen_sids = set()
        for _it in _items:
            if len(_recent) >= _nrec:
                break
            _s = str(_it.get("sid") or "")
            if _s not in _seen_sids:
                _recent.append(_it)
                _seen_sids.add(_s)
        for _it in _items:
            if len(_recent) >= _nrec:
                break
            if _it not in _recent:
                _recent.append(_it)
        _rkeys = set(str(x.get("key") or "") for x in _recent)
        _toks = _conv_mem_tokens(text)
        _scored = []
        if _nhit and _toks:
            for _it in _items:
                if str(_it.get("key") or "") in _rkeys:
                    continue
                _sc = _conv_mem_score(_it, _toks)
                if _sc > 0:
                    _scored.append((_sc, float(_it.get("ts") or 0), _it))
            _scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
        _hits = [x[2] for x in _scored[:_nhit]]
        _head = ("CROSS-SESSION CONVERSATION MEMORY (harness; earlier conversations from OTHER sessions of the same user/harness. "
                 "Use it to remember agreements, facts, decisions and prior context; do not invent anything outside it; "
                 "if the user asks what you remember, rely on these entries. K=user, A=assistant):")
        _lines = [_head]
        _used = len(_head)
        if _recent:
            _sec = "Recent conversations (other sessions):"
            if _used + len(_sec) <= _budget:
                _lines.append(_sec)
                _used += len(_sec)
            for _it in _recent:
                _ln = _conv_mem_line(_it)
                if _used + len(_ln) + 1 > _budget:
                    break
                _lines.append(_ln)
                _used += len(_ln) + 1
        if _hits:
            _sec2 = "Relevant to this request:"
            if _used + len(_sec2) <= _budget:
                _lines.append(_sec2)
                _used += len(_sec2)
            for _it in _hits:
                _ln = _conv_mem_line(_it)
                if _used + len(_ln) + 1 > _budget:
                    break
                _lines.append(_ln)
                _used += len(_ln) + 1
        if len(_lines) <= 1:
            return ""
        return "\n".join(_lines)
    except Exception:
        return ""


