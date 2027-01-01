"""Extracted from gama_harness (_effective_providers) into gama_core.llm.effective_providers; live harness context resolved at call time."""


def _effective_providers(harness, provs):
    """PAY_SWITCH_V1: all allowed providers dead (e.g. 402) -> alternatives with a key."""
    h = harness
    _PAY_NEED = h._PAY_NEED
    _prov_dead_remaining = h._prov_dead_remaining
    _provider_list = h._provider_list
    log = h.log
    os = h.os
    time = h.time
    try:
        _now = time.time()
        _ok = []
        for _p in (provs or []):
            if _prov_dead_remaining(_p, now=_now) <= 0:
                _ok.append(_p)
        if _ok:
            return provs
        try:
            _pf2 = [x.strip().lower() for x in str(os.environ.get("GAMA_PAYFALLBACK", "deepseek-pro,deepseek")).split(",") if x.strip()]
        except Exception:
            _pf2 = ["deepseek-pro", "deepseek"]
        _alt = [p for p in _provider_list("llm")
                if any(str(p.get("name") or "").lower().startswith(x) for x in _pf2)]
        try:
            _alt.sort(key=lambda _q: next((i for i, x in enumerate(_pf2)
                                           if str(_q.get("name") or "").lower().startswith(x)), 999))
        except Exception:
            pass
        if _alt:
            _PAY_NEED["ts"] = _now
            log("PAY_SWITCH_V1: svi dozvoljeni mrtvi -> alternative (%s)" %
                ",".join(str(x.get("name")) for x in _alt[:3]), "warn")
            return _alt
        return provs
    except Exception:
        return provs

