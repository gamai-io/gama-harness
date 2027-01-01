"""Extracted from gama_harness (_ponuda_last_put) into gama_core.business.ponuda_last_put; live harness context resolved at call time."""


def _ponuda_last_put(harness, sid, cust, items, extra=None):
    """PONUDA_LAST_V1: last successful offer by sid (for discount from context, survives restart).
    PONUDA_LAST_EXTRA_V1 (2026-10-21, T2_b2b): also stores PDF/sha/number/amounts —
    'provjeri ponudu' and 'Word iz te ponude' read FROM HERE (without a new offer)."""
    h = harness
    WORKDIR = h.WORKDIR
    _PONUDA_LAST = h._PONUDA_LAST
    _PONUDA_LAST_LOCK = h._PONUDA_LAST_LOCK
    _ponuda_hist_put = h._ponuda_hist_put
    json = h.json
    os = h.os
    time = h.time
    try:
        _sid = str(sid or "")
        if not _sid:
            return
        rec = {"ts": time.time(), "kupac": cust, "items": items}
        if isinstance(extra, dict):
            for _k, _v in extra.items():
                if _v is not None:
                    rec[_k] = _v
        with _PONUDA_LAST_LOCK:
            _PONUDA_LAST[_sid] = rec; _ponuda_hist_put(_sid, rec)
            try:
                _all = dict(list(_PONUDA_LAST.items())[-50:])
                with open(os.path.join(WORKDIR, "_ponuda_last.json"), "w", encoding="utf-8") as _f:
                    json.dump(_all, _f, ensure_ascii=False)
            except Exception:
                pass
    except Exception:
        pass

