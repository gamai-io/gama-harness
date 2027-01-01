"""Extracted from gama_harness (gama_conv_mem_recall_hits); live harness context resolved at call time."""


def conv_mem_recall_hits(harness, query, sid_filter, limit, tok=None, cur_sid=""):
    """Search the durable conversation archive (used by session_recall for old/pruned sessions)."""
    h = harness
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _conv_mem_visible = h._conv_mem_visible
    _re = h._re
    time = h.time
    try:
        _tok = str(tok if tok is not None else (_CUR_TOKEN_V.get() or ""))
        _vis = _conv_mem_visible(_tok, exclude_sid="")
        _q = str(query or "").strip()
        _toks = [t for t in _re.split(r"[^0-9A-Za-z\u00C0-\u024F]+", _q.lower()) if len(t) >= 2]
        if not _toks:
            _toks = [_q.lower()]
        _sid_f = str(sid_filter or "")
        _out = []
        for _it in _vis:
            _sid = str(_it.get("sid") or "")
            if _sid_f and _sid_f not in _sid:
                continue
            for _role, _txt in (("user", _it.get("u")), ("assistant", _it.get("a"))):
                _c = str(_txt or "")
                if not _c:
                    continue
                _low = _c.lower()
                _score = sum(1 for _t in _toks if _t in _low)
                if not _score:
                    continue
                _pos = -1
                for _t in _toks:
                    _pos = _low.find(_t)
                    if _pos >= 0:
                        break
                _a0 = max(0, _pos - 90)
                _snip = _re.sub(r"\s+", " ", _c[_a0:_a0 + 320]).strip()
                if _a0 > 0:
                    _snip = "..." + _snip
                if _a0 + 320 < len(_c):
                    _snip = _snip + "..."
                try:
                    _ts = time.strftime("%Y-%m-%d %H:%M", time.localtime(float(_it.get("ts") or 0)))
                except Exception:
                    _ts = ""
                _out.append({"sid": _sid, "ts": _ts, "role": _role, "score": _score,
                             "snippet": _snip[:400], "source": "conversation_archive"})
                if len(_out) >= max(1, int(limit or 5)) * 4:
                    break
        _out.sort(key=lambda x: (-int(x.get("score") or 0), str(x.get("ts") or "")), reverse=False)
        return _out[:max(1, int(limit or 5))]
    except Exception:
        return []


