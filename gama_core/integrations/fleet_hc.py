"""Extracted from gama_harness (fleet_hc) into gama_core.integrations.fleet_hc; live harness context resolved at call time."""


def fleet_hc(harness, node, hccmd, timeout=120):
    h = harness
    _emit_change = h._emit_change
    _fleet_hc_inner = h._fleet_hc_inner
    _hc_smart_cmd = h._hc_smart_cmd
    _node_hc_lock = h._node_hc_lock
    try: _emit_change("HC %s: %s" % (node, str(hccmd)[:160]), where=node, topic="hc")
    except Exception: pass
    """Posalji HC komandu jednom cvoru. Za LOKALNI cvor (localnode/self) direktni hc(); 'kuca' je REMOTE (fleet most :7200).
    KUCA_REMOTE_FIX_V1: "kuca"/"kuća" NE ide na lokalni HC (bilo je: vracalo localnode ekran)."""
    _sm = _hc_smart_cmd(node, hccmd)
    if _sm:
        hccmd = _sm
    # NODE_HC_SERIAL_V1: jedan zahtjev po cvoru (single-thread HC daemon na Windowsu)
    _nlk = _node_hc_lock(node)
    if _nlk is not None:
        try:
            _nlk.acquire(timeout=max(5, int(timeout)))
        except Exception:
            _nlk = None
    try:
        return _fleet_hc_inner(node, hccmd, timeout)
    finally:
        if _nlk is not None:
            try:
                _nlk.release()
            except Exception:
                pass

