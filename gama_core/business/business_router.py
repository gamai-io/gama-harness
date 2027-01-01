"""Extracted from gama_harness (business_router) into gama_core.business.business_router; live harness context resolved at call time."""


def business_router(harness, text):
    """BUSINESS_ROUTER_V1: a single entry point for business determinism; each function checks the signal itself."""
    h = harness
    _TL_FAST = h._TL_FAST
    _business_signal = h._business_signal
    _profile_business = h._profile_business
    log = h.log
    try_fast_baze = h.try_fast_baze
    try_fast_cijena = h.try_fast_cijena
    try_fast_kontiraj = h.try_fast_kontiraj
    try_fast_kupac = h.try_fast_kupac
    try_fast_kupac_fakture = h.try_fast_kupac_fakture
    try_fast_ponuda = h.try_fast_ponuda
    try_fast_prodaja_sazetak = h.try_fast_prodaja_sazetak
    try_fast_stock = h.try_fast_stock
    try:
        if not _business_signal(text):
            return None
        try: log("BUSINESS_ROUTER_V1: poziv, profile_biz=%s" % bool(_profile_business()))
        except Exception: pass
        # BUSINESS_IGNORE_FASTOFF_V1: these are grounded SQL facts, must not depend on agent_first.
        # _TL_FAST is threading.local -> attribute, NOT .set(); None means "fallback to agent_first".
        _prev_off = getattr(_TL_FAST, "off", None)
        try:
            _TL_FAST.off = False
        except Exception:
            pass
        try:
            for _fn in (try_fast_kontiraj, try_fast_kupac_fakture, try_fast_cijena, try_fast_stock,
                        try_fast_ponuda, try_fast_baze, try_fast_prodaja_sazetak, try_fast_kupac):
                try:
                    _r = _fn(text)
                except Exception:
                    _r = None
                if _r:
                    try:
                        log("BUSINESS_ROUTER_V1: %s" % getattr(_fn, "__name__", "?"))
                    except Exception:
                        pass
                    return _r
        finally:
            try:
                _TL_FAST.off = _prev_off
            except Exception:
                pass
    except Exception:
        return None
    return None

