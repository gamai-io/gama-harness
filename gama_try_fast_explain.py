"""Extracted from gama_harness (gama_try_fast_explain); live harness context resolved at call time."""


def try_fast_explain(harness, text, sid=None):
    """EXPLAIN_FAST_V1: pure explanation ('how does X work', 'what is Y') -> 1 LLM without tools.

    EXPLAIN_CTX_V1 (2026-12-14, proof T_MEMORY: "What is the name of the man from FabLab and when was the
    meeting?" went to explain WITHOUT history -> "I don't know." even though the harness had said it earlier).
    """
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _fastpath_off = h._fastpath_off
    _glossary_for = h._glossary_for
    _hist_for_model = h._hist_for_model
    _ms_recall_answer = h._ms_recall_answer
    _re = h._re
    _sane_model = h._sane_model
    _truncate = h._truncate
    emit_event = h.emit_event
    llm_chat = h.llm_chat
    llm_chat_stream = h.llm_chat_stream
    log = h.log
    os = h.os
    try:
        if _fastpath_off():  # OPENCODE_TOOL_FIRST_V1: kako/zasto/objasni bira model+alati (bez slijepog LLM-only skretanja)
            return None
        t = str(text or "").strip()
        if not (6 <= len(t) <= 300):
            return None
        if _re.search(r"(?i)(u\s+ovoj\s+sesiji|u\s+ovom\s+razgovoru|ranije|maloprije|gore\s+(si|je|sam)|"
                      r"pro[sš]l[io]?\s+put|sastanak|rekao\s+si|sam\s+rekao|spomenuo|pomenuo|"
                      r"onaj|ono\s+[sš]to|taj\s+\w+|tog\s+\w+|kad\s+je\s+bio|kada\s+je\s+bio|"
                      r"gdje\s+je\s+bio|gde\s+je\s+bio|zaklju[cč]ili|dogovorili|"
                      r"\b(?:moj|moja|moje|mojim|mojeg|mojega|tvoj|tvoja|tvoje)\b|"
                      r"kako\s+se\s+zovem|moje\s+ime|moj\s+broj)", t):
            return None
        _multi_q = ((t.count("?") >= 2) or bool(_re.search(r"(?m)^\s*[123]\)", t))
                    or bool(_re.search(r"(?:^|\s)\(\s*[123]\s*\)", t))
                    or bool(_re.search(r"(?<![A-Za-z0-9(])[123]\)", t)))
        _general = bool(_re.search(r"(?i)(glavni\s+grad|prijestonica|prijestolnic|hemijski\s+simbol|hemijski\s+element|"
                                   r"\d+\s*[*/+\-]\s*\d+|definicij\w*|formul\w*)", t))
        if _general and (t.count(",") >= 2 or t.count("?") >= 1) and len(t) <= 280:
            _multi_q = True
        if not _multi_q:
            if not _re.match(r"(?i)^\s*(kako|zasto|za[sš]to|objasni|obja[sš]nji|sta\s+je|[sš]ta\s+je|kakav|kakva|koji\s+je)\b", t):
                return None
        elif not _general:
            return None
        # "Objasni PACELC ... izvor cs.umd.edu/~abadi/papers/abadi-pacelc.pdf" smije ici u explain.
        _t_local = _re.sub(r"https?://\S+", " ", t)
        _t_local = _re.sub(r"(?i)\b(?:[a-z0-9-]+\.)+[a-z]{2,}/\S+", " ", _t_local)
        if _re.search(r"(?i)((?:^|\s)/[\w.~-]|\.py\b|\.js\b|\bfajl\b|\bfile\b|\brepo\b|\bkod\b|popravi|napravi|pokreni|posalji|instaliraj|"
                      r"servis|digni|uklju[cč]i|isklju[cč]i|memorij|kupac|cijen|ponud|faktur|zalih|\bsql\b|\bbaza\b|"
                      r"\b(?:subagent\w*|web_search|web_fetch|fs_read|fs_write|fs_edit|memory_search|memory_write|todo_write)\b|"
                      r"koristi\b.{0,40}\balat)", _t_local):
            return None
        try:  # EXPLAIN_MS_RECALL_V1: "what was last done ..." first check one memory (MS recall)
            _sid_ex = sid if sid is not None else (_CUR_SID_V.get() or "")
            _ms_ex = _ms_recall_answer(t, sid=str(_sid_ex or ""))
            if _ms_ex:
                log("EXPLAIN_MS_RECALL_V1: %s" % _truncate(t, 60))
                return _ms_ex
        except Exception:
            pass
        _sys = ("Odgovori direktno i kratko, bez alata i bez najave koraka. "
                "Ako ne znas, reci 'ne znam'." + _glossary_for(t))
        _msgs_e = [{"role": "system", "content": _sys}]
        try:
            _sid_e = sid if sid is not None else (_CUR_SID_V.get() or "")
            if _sid_e:
                _he = _hist_for_model(str(_sid_e), keep=None, max_chars=4000)
                if _he:
                    _msgs_e.extend(_he)
        except Exception:
            pass
        _msgs_e.append({"role": "user", "content": t})
        _ex_streamed = [False]
        def _ex_on(_d):
            _ex_streamed[0] = True
            try: emit_event({"type": "gama_text", "text": _d})
            except Exception: pass
        try:
            _r = llm_chat_stream(_msgs_e, tools=None, timeout=45, temperature=0.3,
                                 model=_sane_model(os.environ.get("GAMA_EXPLAIN_MODEL") or "deepseek/deepseek-flash"),
                                 on_content=_ex_on,
                                 on_reason=lambda _d: emit_event({"type": "gama_reason", "text": _d}))
        except Exception:
            _r = llm_chat(_msgs_e, tools=None, timeout=45, temperature=0.3,
                          model=_sane_model(os.environ.get("GAMA_EXPLAIN_MODEL") or "deepseek/deepseek-flash"))
        _txt = ((_r or {}).get("message") or {}).get("content") or ""
        if not str(_txt).strip():
            if _ex_streamed[0]:
                try: emit_event({"type": "gama_reset"})
                except Exception: pass
            return None
        return {"ok": True, "say": str(_txt).strip(), "steps": 1, "engine": "explain", "fastpath": "explain",
                "trajectory": [{"tool": "llm_explain", "ok": True}]}
    except Exception:
        return None


