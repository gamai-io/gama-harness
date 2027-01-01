"""Extracted from gama_harness (_compact_summary_text) into gama_core.text.compact_summary_text; live harness context resolved at call time."""


def _compact_summary_text(harness, msgs):
    """COMPACT_STRUCT_V1: LLM summary (Goal/State/Decisions/Files/Next); heuristic as fallback."""
    h = harness
    _compact_heur_summary = h._compact_heur_summary
    _has_dsml = h._has_dsml
    llm_chat = h.llm_chat
    _blob = []
    for _m in msgs:
        if not isinstance(_m, dict):
            continue
        _role = str(_m.get("role") or "")
        if _role not in ("user", "assistant", "system"):
            continue
        _c = str(_m.get("content") or "").strip()
        if _c:
            _blob.append("%s: %s" % (_role, _c[:1500]))
    if not _blob:
        return "(prazna istorija)", "fallback"
    _txt = "\n".join(_blob)[:24000]
    _fallback = _compact_heur_summary(_blob)
    try:
        _r = llm_chat([
            {"role": "system", "content": (
                "Sazmi razgovor u najvise 400 rijeci, TACNO u ovim sekcijama (svaka u svom redu): "
                "Cilj: ...\nStanje: ...\nCINJENICE (imena, datumi, brojevi, iznosi — prepisi TACNO "
                "kako pise, nista ne izostavljaj): ...\nOdluke: ...\nDatoteke: ...\nSljedece: ... "
                "Zadrzi brojeve, imena, putanje i otvorene zadatke. Bez uvoda i pozdrava.")},
            {"role": "user", "content": _txt},
        ], timeout=45)
        if isinstance(_r, dict) and _r.get("ok"):
            _c = str(((_r.get("message") or {}).get("content")) or "").strip()
            if _c and not _has_dsml(_c):
                return _c[:6000], "llm"
    except Exception:
        pass
    return _fallback, "fallback"

