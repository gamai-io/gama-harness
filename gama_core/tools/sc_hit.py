"""Extracted from gama_harness (gama_sc_hit); live harness context resolved at call time."""


def sc_hit(harness, pattern, extra):
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _SC_COUNTER = h._SC_COUNTER
    _SC_LOCK = h._SC_LOCK
    _calc_ctx_set = h._calc_ctx_set
    _get_cur_decision = h._get_cur_decision
    _llm_ctx_get = h._llm_ctx_get
    _re = h._re
    _sc_saved_tokens_est = h._sc_saved_tokens_est
    _token_ledger_record = h._token_ledger_record
    log = h.log
    _saved = _sc_saved_tokens_est()
    try:
        with _SC_LOCK:
            _SC_COUNTER["shortcircuits"] += 1
            _SC_COUNTER["saved_tokens_est"] += _saved
            _b = _SC_COUNTER.setdefault("by_pattern", {})
            _b[pattern] = int(_b.get(pattern) or 0) + 1
    except Exception:
        pass
    try:  # TOKEN_LEDGER_V1: short-circuit = 0 LLM tokena (ustupljen cijeli prompt)
        _tsid = str(_llm_ctx_get("sid") or _CUR_SID_V.get() or "default")
        _tld = _get_cur_decision() or {}
        _token_ledger_record(
            sid=_tsid, engine="deterministic",
            tier=str(_tld.get("tier") or ""), route=str(_tld.get("route") or ""),
            tools_sent=0, schema_bytes=0, prompt_tokens=0, completion_tokens=0,
            model="shortcircuit:%s" % str(pattern), shortcircuit=1, cache_hit=0)
    except Exception:
        pass
    _out = {"ok": True, "engine": "deterministic", "shortcircuit": pattern,
            "saved_tokens_est": _saved, "steps": 1,
            "trajectory": [{"tool": pattern, "ok": True}]}
    try:  # CTX_CALC_STORE_SC_V1: deterministicki math -> osnovica za sljedeci turn
        if str(pattern) == "math" and isinstance(extra, dict) and extra.get("say"):
            _nn = _re.findall(r"\*\*([0-9]+(?:[.,][0-9]+)?)\*\*", str(extra.get("say")))
            _sid0 = str(_llm_ctx_get("sid") or _CUR_SID_V.get() or "")
            if _nn and _sid0:
                _calc_ctx_set(_sid0, float(_nn[-1].replace(",", ".")))
                log("CTX_STORE_SC_V1 sid=%s val=%s" % (_sid0[:24], _nn[-1]))
    except Exception:
        pass
    if isinstance(extra, dict):
        _out.update(extra)
        try:
            _q = str(extra.get("query") or "")
            if _q and (str(pattern).startswith("sql") or extra.get("db")):
                _rows = extra.get("rows") if isinstance(extra.get("rows"), list) else []
                _db = str(extra.get("db") or "appdb")
                _out["trajectory"] = [{"tool": "sql", "args": {"query": _q, "db": _db},
                                       "ok": True, "rows": len(_rows)}]
                _out["evidence_sources"] = [{"type": "sql", "db": _db, "query": _q,
                                             "rows": len(_rows)}]
                _out["verified"] = True
                _out["verified_by"] = "db"
        except Exception:
            pass
    try:
        log("STRUCTURED_SHORTCIRCUIT_V1: %s saved_tokens_est=%d" % (pattern, _saved))
    except Exception:
        pass
    return _out


