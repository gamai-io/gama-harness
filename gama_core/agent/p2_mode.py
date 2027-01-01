"""Extracted from gama_harness (_p2_mode) into gama_core.agent.p2_mode; live harness context resolved at call time."""


def _p2_mode(harness, text):
    """'write' | 'read' | None. Write = code/write; read = code/plan without writes."""
    h = harness
    _code_like = h._code_like
    _re = h._re
    try:
        import gama_turnplan as _TPp2
        _t = str(text or "")
        # HC_MONOLITH_V1 (2026-12-16): zadatak na drugom cvoru/GUI ide monolitom — P2 schema
        if _re.search(r"(?i)(\bhc\b|workstation|winlist|file_put|\bwindows\b|\bC:\\|\bserver\b)", _t):
            return None
        _forb = _TPp2.forbids_writes(_t)
        _p = _TPp2.classify(_t)
        if _re.search(r"(?i)(/tmp/|workspace/|/opt/|\.py\b|\bfajl\b|\bfile\b)", _t) and _re.search(
                r"(?i)(procitaj|pro\u010ditaj|provjeri|objasni|veli[cč]in|bajt|postoji|sadr[zž]aj|"
                r"read|check|explain|size)", _t) and not _p.get("allow_write"):
            return "read"
        _has_path2 = bool(_re.search(r"(?i)(/[\w./@+-]+\.[A-Za-z0-9]{1,8})", _t))
        _is_code = bool(_p.get("artifact") == "code" or _code_like(_t)
                        or (_has_path2 and _p.get("allow_write")))
        if (not _is_code and not _forb and _re.search(r"/[\w./-]+", _t)
                and _re.search(r"\b[\w-]+\.(?:sh|py|js|rb|pl|ps1)\b", _t)
                and _re.search(r"(?i)(pokreni|izvrsi|izvr\u0161i|run|execute|ejecuta|ausf\w*|lancia)", _t)):
            return "write"
        if _p.get("allow_write") and _is_code and not _forb:
            return "write"
        if _re.search(r"(?i)\b(plan|korak|koraka|koraci|migracij\w*|strategij\w*)\b", _t) \
                and str(_p.get("artifact") or "") != "code":
            return "plan"
        if not _is_code:
            return None
        if _p.get("kind") in ("question", "compare", "research", "code_read", "plan"):
            return "read"
        return None
    except Exception:
        return None

