"""Extracted from gama_harness (gama_vision_text); live harness context resolved at call time."""


def vision_text(harness, j):
    """VISION_TEXT_V1 (2026-10-21, T2_sys P6): extract text from VARIOUS response formats:
    choices[0].message.content (str OR list of parts), choices[0].text, top-level content/opis/text."""
    h = harness
    try:
        if not isinstance(j, dict):
            return ""
        cands = []
        ch = j.get("choices")
        if isinstance(ch, list) and ch and isinstance(ch[0], dict):
            c0 = ch[0]
            m = c0.get("message") if isinstance(c0.get("message"), dict) else {}
            cands.append(m.get("content"))
            cands.append(c0.get("text"))
        m2 = j.get("message") if isinstance(j.get("message"), dict) else {}
        cands.append(m2.get("content"))
        cands.append(j.get("content"))
        cands.append(j.get("description"))
        cands.append(j.get("text"))
        cands.append(j.get("answer"))
        for c in cands:
            if isinstance(c, str) and c.strip():
                return c.strip()
            if isinstance(c, list):
                parts = []
                for it in c:
                    if isinstance(it, str):
                        parts.append(it)
                    elif isinstance(it, dict):
                        parts.append(str(it.get("text") or it.get("content") or ""))
                t = "\n".join(x for x in parts if x).strip()
                if t:
                    return t
        return ""
    except Exception:
        return ""


