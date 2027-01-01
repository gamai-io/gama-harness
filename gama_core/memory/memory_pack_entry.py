"""Extracted from gama_harness (_memory_pack) into gama_core.memory.memory_pack_entry; live harness context resolved at call time."""


def _memory_pack(harness, text, sid=None):
    """MEMORY_SWR_V1 (stale-while-revalidate): return fresh cache IMMEDIATELY; otherwise return old (or '') and refresh in background. Main flow NEVER waits.
    X5: cache key INCLUDES sid -> one session's cache is NEVER served to another."""
    h = harness
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _PACK_CACHE = h._PACK_CACHE
    _PACK_INFLIGHT = h._PACK_INFLIGHT
    _PACK_LOCK = h._PACK_LOCK
    _PACK_TTL = h._PACK_TTL
    _PUBMEM = h._PUBMEM
    _cur_sid_now = h._cur_sid_now
    _cwd_effective = h._cwd_effective
    _external_profile = h._external_profile
    _mem_scope = h._mem_scope
    _memory_pack_build = h._memory_pack_build
    _ms_mem_allowed = h._ms_mem_allowed
    _x5_on = h._x5_on
    log = h.log
    os = h.os
    threading = h.threading
    time = h.time
    if _external_profile():
        try:
            if _PUBMEM is None:
                return ""
            return _PUBMEM.prompt_block(str(text or ""), sid=str(sid or _cur_sid_now() or ""), project=((_cwd_effective() if "_cwd_effective" in vars(harness) else None) or os.getcwd()))
        except Exception as _pme:
            try:
                log("PUBMEM_PACK_ERR: %s" % str(_pme)[:160], "warn")
            except Exception:
                pass
            return ""
    _tl = str(text or "").strip().lower()
    if len(_tl) < 8 or _tl in ("zdravo", "cao", "cao cao", "jesi tu", "hvala", "ok", "test"):
        return ""
    if not _ms_mem_allowed(text, sid):
        return ""  # MEMORY_SCOPE_GATE_V1: no memory in general/compare/research queries
    try:
        import hashlib as _hl
        _h = _hl.sha1(_tl.encode("utf-8", "replace")).hexdigest()
    except Exception:
        _h = _tl[:120]
    _pk = _h
    try:  # MEMORY_PACK_KEY_SCOPE_V1: never share cache across users/tokens
        _ownk, _uidk, _scpk = _mem_scope()
        _tkh = _hl.sha1(str(_CUR_TOKEN_V.get() or "").encode("utf-8", "replace")).hexdigest()[:10]
        _pk = "%s:%s:%s|%s|sid:%s|%s" % (_scpk, _uidk, _tkh, sid if (sid and _x5_on()) else "", sid or "", _h)
    except Exception:
        pass
    _pe = _PACK_CACHE.get(_pk)
    if _pe and (time.time() - _pe[0] < _PACK_TTL):
        return _pe[1]
    try:
        _go = False
        with _PACK_LOCK:
            if _pk not in _PACK_INFLIGHT:
                _PACK_INFLIGHT.add(_pk)
                _go = True
        if _go:
            try:  # MEMORY_PACK_CTX_V1: worker must inherit token/sid scope ContextVars
                import contextvars as _cvp
                _ctx_pack = _cvp.copy_context()
                threading.Thread(target=lambda: _ctx_pack.run(_memory_pack_build, text, _pk, sid), daemon=True).start()
            except Exception:
                threading.Thread(target=_memory_pack_build, args=(text, _pk, sid), daemon=True).start()
    except Exception:
        pass
    if not _pe:
        try:
            _wait_ms = int(os.environ.get("GAMA_MEM_PACK_WAIT_MS", "4000") or 4000)
        except Exception:
            _wait_ms = 4000
        _tries = max(10, min(200, _wait_ms // 25))
        for _ in range(_tries if _go else min(_tries, 80)):
            time.sleep(0.025)
            _pe2 = _PACK_CACHE.get(_pk)
            if _pe2:
                return _pe2[1]
    return (_pe[1] if _pe else "")

