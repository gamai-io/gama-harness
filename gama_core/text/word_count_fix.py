"""Extracted from gama_harness (_word_count_fix) into gama_core.text.word_count_fix; live harness context resolved at call time."""


def _word_count_fix(harness, text, out):
    """WORD_COUNT_FIX_V1: if the user asks for EXACTLY N words and the answer does not match, rewrite it (1 LLM, no tools)."""
    h = harness
    _re = h._re
    _sane_model = h._sane_model
    _word_target = h._word_target
    llm_chat = h.llm_chat
    log = h.log
    os = h.os
    re = h.re
    try:
        if not isinstance(out, dict):
            return out
        t = str(text or "")
        n = _word_target(t)
        if not n:
            return out
        say = str(out.get("say") or "")
        if len(re.findall(r"\S+", say)) == n:
            return out
        _r = llm_chat([{"role": "system", "content": "Prepravi tekst tako da ima TACNO %d rijeci. Vrati samo tekst, bez uvoda." % n},
                       {"role": "user", "content": say[:3000]}], tools=None, timeout=40, temperature=0.2,
                      model=_sane_model(os.environ.get("GAMA_EXPLAIN_MODEL") or "deepseek/deepseek-flash"))
        _s2 = str(((_r or {}).get("message") or {}).get("content") or "").strip()
        if _s2:
            # WORD_FIX_SANITY_V1: the rewrite must stay on topic (shares >=1 content word with the original)
            try:
                _ow = set(w.lower() for w in _re.findall(r"[A-Za-z\u010d\u0107\u0161\u017e\u0111]{4,}", say))
                _nw = set(w.lower() for w in _re.findall(r"[A-Za-z\u010d\u0107\u0161\u017e\u0111]{4,}", _s2))
                _share = len(_ow & _nw)
            except Exception:
                _share = 1
            if _share >= 1:
                out["say"] = _s2[:3000]
                out["word_fix"] = n
            else:
                log("WORD_FIX_SANITY_V1: odbijena besmislena prepravka")
    except Exception:
        pass
    return out

