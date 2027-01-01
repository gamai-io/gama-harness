"""Extracted from gama_harness (gama_mem_answer); live harness context resolved at call time."""


def mem_answer(harness, q, limit=8):
    """MEM_ANSWER_V1: ranks hits, cleans Markdown, returns facts with source (cap 2500)."""
    _h = harness
    _mem_hits = _h._mem_hits
    _re = _h._re
    try:
        q = str(q or "").strip()
        if not q:
            return ""
        hits = _mem_hits(q, limit)
        if not hits:
            return ""

        def _score(h):
            txt = str(h.get("text") or "")
            low = txt.lower()
            pth = str(h.get("path") or "").replace("\\", "/")
            sc = 0.0
            if "/gama/" in pth:
                sc += 4.0
            if len(txt) >= 80:
                sc += 1.0
            if len(txt) >= 200:
                sc += 1.0
            for w in ("verified", "fakt", "radi", "fix"):
                if w in low:
                    sc += 2.0
            return sc

        hits = sorted(hits, key=_score, reverse=True)[:5]
        out_lines = []
        used = 0
        for h in hits:
            txt = str(h.get("text") or "")
            txt = _re.sub(r"^\s*[-*+]\s+", "", txt)
            txt = _re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", txt)
            txt = txt.replace("|", " ")
            txt = _re.sub(r"\s+", " ", txt).strip()
            try:
                if q and len(q) >= 3:
                    txt = _re.sub(_re.escape(q.strip()), "…", txt, flags=_re.I)
            except Exception:
                pass
            if not txt:
                continue
            item = "- %s (izvor: %s:%s)" % (txt[:400], h.get("file"), h.get("line"))
            if out_lines and used + len(item) > 2200:
                break
            out_lines.append(item)
            used += len(item) + 1
        if not out_lines:
            return ""
        out = "Iz na\u0161e memorije (upit \u201e%s\u201c):\n%s" % (q[:120], "\n".join(out_lines))
        return out[:2500]
    except Exception:
        return ""


