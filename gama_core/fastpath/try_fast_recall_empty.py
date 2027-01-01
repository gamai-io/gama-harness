"""Extracted from gama_harness (try_fast_recall_empty) into gama_core.fastpath.try_fast_recall_empty; live harness context resolved at call time."""


def try_fast_recall_empty(harness, text):
    """RECALL_EMPTY_V1 (2026-11-27): "koji kod si zapamtio?" u praznoj sesiji -> odmah posteno.

    Dokaz problema: novi sid pita "Koji kod si zapamtio u ovoj sesiji?" -> agent loop 40 koraka
    (run/shell) i "Nisam zavrsio", umjesto "nemam zapisa". 0 tokena, tacan odgovor.
    """
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _TL_FAST = h._TL_FAST
    _re = h._re
    _sess_deque = h._sess_deque
    log = h.log
    if getattr(_TL_FAST, "off", None) is True:
        return None
    try:
        _t = str(text or "")
        if len(_t) > 200:
            return None
        if not _re.search(r"(?i)(koji\s+(?:kod|podatak|broj|fakt)|"
                          r"[sš]ta\s+si\s+zapamt|\b[čc]ega\s+se\s+sje[cć]a[sš]|"
                          r"koji\s+si\s+kod\s+zapamt)", _t):
            return None
        try:
            _hist = list(_sess_deque(_CUR_SID_V.get() or "default"))
        except Exception:
            _hist = []
        if _hist:
            return None  # has history -> normal recall path
        return {"ok": True, "say": "U ovoj sesiji nemam zapisan kod ni podatak. Reci mi sta da zapamtim.",
                "steps": 1, "engine": "recall_empty", "fastpath": "recall_empty",
                "verified": False,
                "proof": {"verified": False, "checks": [], "edited": [],
                          "note": "empty session (no history)"}}
    except Exception as _ree:
        try:
            log("RECALL_EMPTY_V1 greska: %s" % str(_ree)[:120])
        except Exception:
            pass
        return None

