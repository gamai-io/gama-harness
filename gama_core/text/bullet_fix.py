"""Extracted from gama_harness (_bullet_fix) into gama_core.text.bullet_fix; live harness context resolved at call time."""


def _bullet_fix(harness, text, out):
    """BULLET_FIX_V1: if the user asks for "N bullets", the answer MUST have N bullet lines.

    The model often returns a summary in a sentence (ignores format). This checks and, if needed,
    asks once more with explicit format. Returns out (modifies say).
    """
    h = harness
    _NUMW = h._NUMW
    _re = h._re
    _sane_model = h._sane_model
    llm_chat = h.llm_chat
    os = h.os
    try:
        if not isinstance(out, dict):
            return out
        t = str(text or "")
        m = _re.search(r"(?i)\b(\d{1,2})\s*bullet", t)
        n = int(m.group(1)) if m else 0
        if not n:
            m2 = _re.search(r"(?i)\b(dva|tri|\u010detiri|cetiri|pet|\u0161est|sest)\s*bullet", t)
            n = _NUMW.get((m2.group(1).lower() if m2 else ""), 0)
        if not n:
            return out
        _mm = _re.search(r"(?i)(?:max|najvi\u0161e|najvise)\s*(\d{1,3})\s*rije", t)
        maxw = int(_mm.group(1)) if _mm else 0

        def _count(s):
            return sum(1 for ln in str(s).splitlines()
                       if ln.strip().startswith(("-", "*", "\u2022")) or _re.match(r"^\s*\d+[.)]\s", ln))

        say = str(out.get("say") or "")
        if _count(say) == n:
            return out
        _sys = ("Vrati TACNO %d bulleta (svaki u svom redu, pocinje sa '- ')%s. "
                "Bez uvoda, bez zakljucka, bez numeracije." %
                (n, (", svaki najvise %d rijeci" % maxw) if maxw else ""))
        _r = llm_chat([{"role": "system", "content": _sys},
                       {"role": "user", "content": (t + "\n\n---\n" + say[:2500]) if say else t}],
                      tools=None, timeout=40, temperature=0.2,
                      model=_sane_model(os.environ.get("GAMA_EXPLAIN_MODEL") or "deepseek/deepseek-flash"))
        s2 = str(((_r or {}).get("message") or {}).get("content") or "").strip()
        if s2 and _count(s2) == n:
            out["say"] = s2[:3000]
            out["bullet_fix"] = n
    except Exception:
        pass
    return out

