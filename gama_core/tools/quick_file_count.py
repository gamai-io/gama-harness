"""Extracted from gama_harness (_quick_file_count) into gama_core.tools.quick_file_count; live harness context resolved at call time."""


def _quick_file_count(harness, text):
    """QUICK_COUNT_V1: deterministic file count for BS + EN phrasing (0 LLM)."""
    h = harness
    _lang_of_text = h._lang_of_text
    _re = h._re
    _turn_allows = h._turn_allows
    os = h.os
    try:
        if not _turn_allows("fs.count", text):
            return None
        t = str(text or "").strip()
        if not (8 <= len(t) <= 200):
            return None
        if not _re.search(r"(?i)(koliko\s+(?:ima\s+)?fajlova|broj\s+fajlova|koliko\s+fajlova|how\s+many\s+files|number\s+of\s+files)", t):
            return None
        _paths = list(dict.fromkeys(_re.findall(r"(/[\w./@+-]+)", t)))
        if len(_paths) > 1 or _re.search(r"(?i)(oba\s+foldera|uporedi|listu\s+imena|nijedan\s+fajl|bez\s+cache|"
                                         r"potvrdi|nemoj\s+mijenjati|nemoj\s+pokretati)", t):
            return None
        m = _re.search(r"(/[\w./@+-]+)", t)
        if not m:
            return None
        _d = m.group(1).rstrip(".,;:?!")
        if not os.path.isdir(_d):
            return None
        _n = sum(1 for _f in os.listdir(_d) if os.path.isfile(os.path.join(_d, _f)))
        _say = ("**%d** files in `%s`." % (_n, _d)) if _lang_of_text(t) == "en" else ("**%d** fajlova u `%s`." % (_n, _d))
        return {"ok": True, "engine": "file_io", "fastpath": "quick_file_count", "steps": 1,
                "verified": True, "count": _n, "say": _say,
                "trajectory": [{"tool": "fs_glob", "args": {"path": _d, "pattern": "*"}, "ok": True}]}
    except Exception:
        return None

