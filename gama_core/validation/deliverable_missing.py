"""Extracted from gama_harness (gama_deliverable_missing); live harness context resolved at call time."""


def deliverable_missing(harness, text, proj=""):
    """DELIVERABLE_CHECK_V1: explicit output files from the request must exist and be non-empty."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _content_ok = h._content_ok
    _intent_allows = h._intent_allows
    _re = h._re
    _stub_unchanged = h._stub_unchanged
    os = h.os
    try:
        t = str(text or "")
        try:
            if not _intent_allows("write_force", text=t, sid=str(_CUR_SID_V.get() or "")):
                return []
            # DELIVERABLE_MOVE_SKIP_V1 (21.12.2026): premjestanje namjerno brise izvornu putanju.
            if _re.search(r"(?i)\b(?:premjest\w*|premest\w*|prebaci\w*|preimenuj\w*|rename\w*|move\b|mv\s)", t):
                return []
        except Exception:
            pass
        cands = []
        for m in _re.finditer(r"(?<![\w.-])((?:/?(?:[\w.-]+/)+)?[\w.-]+\.(?:py|ifc|json|csv|xlsx|docx|pdf|md|txt|yaml|yml))\b", t):
            p = m.group(1)
            if not p.lower().endswith((".py", ".ifc", ".json", ".csv", ".xlsx", ".docx", ".pdf", ".md", ".txt", ".yaml", ".yml")):
                continue
            _win_d = t[max(0, m.start() - 100):m.end() + 40]
            if not _re.search(r"(?i)(napravi|napisi|napi[sš]i|kreiraj|sacuvaj|sa[cč]uvaj|spremi|upisi|upi[sš]i|generi[sš]i|izvezi|export|report|rezultat|output|dodaj\s+fajl|u\s+fajl|u\s+putanju)", _win_d):
                continue
            cands.append(p)
        cands = [c for c in dict.fromkeys(cands) if not c.lower().endswith(("readme.md",))][:8]
        missing = []
        for c in cands:
            p = c if os.path.isabs(c) else os.path.join(proj or "", c)
            try:
                _okc, _whyc = _content_ok(p)
                if _okc and p.lower().endswith(".md"):
                    try:
                        _md_sz = os.path.getsize(p)
                        _md_txt = open(p, encoding="utf-8", errors="replace").read().strip()
                        _head_p = str(t or "").strip().split("\n", 1)[0][:80]
                        if _md_sz < 200 or (_head_p and _md_txt.lstrip("# ").startswith(_head_p[:50])):
                            _okc = False
                            _whyc = "report/markdown je prekratak ili je samo stub (prepisani naslov zadatka)"
                    except Exception:
                        pass
                if not _okc:
                    missing.append(p if "ne postoji" in _whyc else "%s (%s)" % (p, _whyc))
                else:
                    try:
                        _cur_sid = _CUR_SID_V.get() or ""
                    except Exception:
                        _cur_sid = ""
                    if _stub_unchanged(p, _cur_sid):
                        missing.append("%s (nepromijenjen stub — isti sha256 kao na startu)" % p)
            except Exception:
                missing.append(p)
        return missing
    except Exception:
        return []


