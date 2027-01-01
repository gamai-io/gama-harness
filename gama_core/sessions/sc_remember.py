"""Extracted from gama_harness (_sc_remember) into gama_core.sessions.sc_remember; live harness context resolved at call time."""


def _sc_remember(harness, sid, pattern, text, extra=None):
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _SC_LAST_SID = h._SC_LAST_SID
    _SC_LOCK = h._SC_LOCK
    _calc_ctx_set = h._calc_ctx_set
    _llm_ctx_get = h._llm_ctx_get
    _re = h._re
    _sess_deque = h._sess_deque
    log = h.log
    time = h.time
    try:
        _s = str(sid or "")
        if not _s:
            try:
                _s = str(_llm_ctx_get("sid") or _CUR_SID_V.get() or "")
            except Exception:
                _s = ""
        if not _s:
            return
        _p = str(pattern or "")
        if _p == "continue_retry" and isinstance(extra, dict):
            _p = str(extra.get("resumed") or _p)
        try:  # FASTPATH_HIST_V1: deterministic response MUST enter session history
            if isinstance(extra, dict) and extra.get("say") and _p in ("math", "math_pct", "math_nested", "math_bez_pdv"):
                _d = _sess_deque(_s)
                _lastu = None
                for _m in reversed(list(_d)):
                    if _m.get("role") == "user":
                        _lastu = str(_m.get("content") or "")
                        break
                if _lastu != str(text or ""):
                    _d.append({"role": "user", "content": str(text or "")})
                _d.append({"role": "assistant", "content": str(extra.get("say"))[:800]})
                log("FASTPATH_HIST_V1 sid=%s msgs=%d" % (_s[:20], len(_d)))
        except Exception:
            pass
        try:
            if _p == "math" and isinstance(extra, dict) and extra.get("say"):
                _nn = _re.findall(r"\*\*([0-9]+(?:[.,][0-9]+)?)\*\*", str(extra.get("say")))
                if _nn:
                    _calc_ctx_set(_s, float(_nn[-1].replace(",", ".")))
        except Exception:
            pass
        with _SC_LOCK:
            _SC_LAST_SID[_s] = {"pattern": _p, "text": str(text or "")[:500], "ts": time.time()}
            if len(_SC_LAST_SID) > 500:
                for _k in sorted(_SC_LAST_SID, key=lambda k: _SC_LAST_SID[k].get("ts") or 0)[:200]:
                    _SC_LAST_SID.pop(_k, None)
    except Exception:
        pass

