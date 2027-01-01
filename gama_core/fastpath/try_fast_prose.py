"""Extracted from gama_harness (gama_try_fast_prose); live harness context resolved at call time."""


def try_fast_prose(harness, text, hist=None):
    """PROSE_FAST_V3 (2026-11-27): pure prose task -> ONE LLM call, no tools.

    Prevents a loop of 20+ LLM calls and a useless 'I have no tool' response to general questions.
    Respects constraints ('exactly N words') via checking and rewriting. Disable only: GAMA_FAST_PROSE=0.

    PROSE_HIST_GUARD_V1: a short follow-up ("how many pieces now") and conversation with business data
    (VPC/PDV/database/customer/piece) do NOT go the prose route — there history and deterministic tools decide.
    """
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _TL_FAST = h._TL_FAST
    _prose_prefer = h._prose_prefer
    _prose_task = h._prose_task
    _re = h._re
    _sane_model = h._sane_model
    _sc_is_time_date = h._sc_is_time_date
    _sc_try_time_date = h._sc_try_time_date
    _sess_deque = h._sess_deque
    _strip_count_annotation = h._strip_count_annotation
    _word_target = h._word_target
    emit_event = h.emit_event
    llm_chat = h.llm_chat
    llm_chat_stream = h.llm_chat_stream
    log = h.log
    os = h.os
    try:
        if str(os.environ.get("GAMA_FAST_PROSE", "1")).strip().lower() in ("0", "false", "off", "no"):
            return None
        if getattr(_TL_FAST, "off", None) not in (None, False, 0):
            return None
        t = str(text or "").strip()
        if not (5 <= len(t) <= 900):
            return None
        if _sc_is_time_date(t):
            _tdp = _sc_try_time_date(t)
            if isinstance(_tdp, dict) and _tdp.get("ok"):
                _tdp.setdefault("fastpath", "datetime")
                return _tdp
        if _re.search(r"(?i)(##|markdown|\bascii\b|dijagram|tabela|tabelu|sekcij|\b\d{1,4}\s*(?:do|–|—|-|i)\s*\d{1,4}\s*(?:rije[cč\u010d]i|reci|words?)\b)", t):
            return None  # PROSE_STRUCTURED_GUARD_V1 (CMP4 T15): strukturisani/dugi tekst ide kroz puni agent loop (bez truncation)
        if hist is None:  # PROSE_HIST_SELF_V1: always take the current session's history
            try:
                _hs = str(_CUR_SID_V.get() or "")
                hist = list(_sess_deque(_hs))[-6:] if _hs else []
            except Exception:
                hist = []
        _hist = [m for m in (hist or []) if isinstance(m, dict) and m.get("content")]
        if _hist:
            _htxt = " ".join(str(m.get("content") or "") for m in _hist[-6:]).lower()
            _biz_ctx = _re.search(r"(?i)(vpc|mpc|\bpdv\b|baz[aeu]|kupc\w*|komad\w*|ponud\w*|cijen\w*|"
                                  r"zalih\w*|\bsql\b|faktur\w*|sifra|\u0161ifra|budzet|bud\u017eet)", _htxt)
            if _biz_ctx:
                return None
            if len(t) < 45 and len(_hist) >= 2:
                return None
        try:
            import gama_turnplan as _TPp2
            _pp2 = _TPp2.classify(t)
            if _pp2.get("allow_write") and (_pp2.get("kind") in ("code_fix", "action") or _pp2.get("artifact") in ("app", "code", "doc", "mail", "ponuda")):
                return None
        except Exception:
            pass
        if not _prose_task(t):
            return None
        if not _prose_prefer(t):
            return None
        if _re.search(r"(?i)(koliko\s+(?:ima|je|iznosi|stanovnika)|popis\w*|census|stanovnik\w*|"
                      r"navedi\s+(?:izvor|link|referenc)|izvor\s*[:\-]|citiraj|doka[z\u017e]i\s+(?:cit|izvor)|"
                      r"https?://)", t):
            return None
        if _re.search(r"(?i)(pdf|docx|xlsx|word|excel|fajl|file|dokument|zakazi|zaka\u017ei|podsjetnik|"
                      r"posalji|po\u0161alji|mail|mejl|email|nacrt|\bsql\b|baz\w*|kupc\w*|cijen\w*|zalih\w*|"
                      r"ponud\w*|faktur\w*|konto|napravi\s+fajl|pokreni|popravi|memorij\w*|zapamti)", t):
            return None
        if (_re.search(r"(?i)(https?://|(?:^|\s)(?:/[\w.\-/]+|~/[\w.\-/]+)|\.(?:py|js|ts|tsx|jsx|json|md|txt|csv|sql|sh|html|css|ya?ml|toml)\b)", t)
                or _re.search(r"(?i)\b(procitaj|pro\u010ditaj|citaj|\u010ditaj|otvori|repo\w*|skript\w*|pytest\w*|dijagnost\w*|bug\w*|linij\w*)\b", t)):
            return None
        _sys = ("Ti si urednik. Ispuni zadatak TACNO kako pise, bez uvoda i bez komentara. "
                "Tekst mora biti SMISLEN i o zadatoj temi — nikad ne puni broj rijeci besmislenim "
                "rijecima (npr. 'we it is ok go do say' je zabranjeno). "
                "Ako je zadatak ogranicenje (npr. 'tacno 20 rijeci'), ispostuj ga smislenom recenicom. "
                "Bez alata, bez izmisljanja podataka.")
        _model = _sane_model(os.environ.get("GAMA_EXPLAIN_MODEL") or "deepseek/deepseek-flash")
        _msgs = [{"role": "system", "content": _sys}]
        for _hm in _hist[-6:]:
            _msgs.append({"role": str(_hm.get("role") or "user"), "content": str(_hm.get("content"))[:900]})
        _msgs.append({"role": "user", "content": t})
        _pr_streamed = [False]
        def _pr_on_content(_d):
            _pr_streamed[0] = True
            try: emit_event({"type": "gama_text", "text": _d})
            except Exception: pass
        def _pr_reset():
            if _pr_streamed[0]:
                _pr_streamed[0] = False
                try: emit_event({"type": "gama_reset"})
                except Exception: pass
        _r = llm_chat_stream(_msgs, tools=None, timeout=45, temperature=0.3, model=_model,
                             on_content=_pr_on_content,
                             on_reason=lambda _d: emit_event({"type": "gama_reason", "text": _d}))
        _say = str(((_r or {}).get("message") or {}).get("content") or "").strip()
        if not _say:
            _pr_reset()
            return None
        _say = _strip_count_annotation(_say)
        _prose_streamed = [bool(_say)]
        _is_translate = bool(_re.search(r"(?i)(prevedi|preve\w*|translate|prevod|prijevod)", t))
        if _is_translate and _say.strip():
            return {"ok": True, "say": _say[:3500], "steps": 1, "engine": "prose",
                    "fastpath": "prose_translate", "trajectory": [{"tool": "llm_prose", "ok": True}]}
        try:
            _stop = set(("tacno", "ta\u010dno", "rijeci", "rije\u010di", "reci", "re\u010di", "napisi", "napi\u0161i", "molim", "kratko",
                         "kratku", "kratke", "kratka", "pjesmu", "pjesma", "pjesmi", "kisu", "ki\u0161u", "kisi", "ki\u0161i",
                         "bez", "uvoda", "samo", "tekst", "o", "na", "za", "i", "je", "da", "sa", "koji",
                         "objasni", "kako", "zasto", "radi", "opisi", "kazi",
                         "explain", "describe", "tell", "write", "what", "how", "why", "does", "do",
                         "work", "works", "working", "about", "make", "create", "short", "text",
                         "article", "poem", "story", "words", "word", "please", "give", "show", "list",
                         "difference", "between", "function", "code", "python", "usage", "example",
                         "examples", "mean", "means", "define", "detail", "details", "simple", "brief",
                         "long", "answer", "this", "that", "these", "those", "with", "from", "into"))
            _top = [w for w in _re.findall(r"[A-Za-z\u010d\u0107\u0161\u017e\u0111]{4,}", t.lower())
                    if w not in _stop]
            if _top:
                _sl = _say.lower()
                def _topic_hit(w, sl):
                    if w[:5] in sl:
                        return True
                    if len(w) >= 4:
                        _root = w[:-1] if w[-1] in "aeiou" else w
                        if len(_root) >= 3 and _root[:4] in sl:
                            return True
                        if w[:4] in sl:
                            return True
                    return False
                _hit = any(_topic_hit(w, _sl) for w in _top)
                if not _hit:
                    log("PROSE_TOPIC_SANITY_V1: odgovor van teme (%s) -> retry" % ",".join(_top[:3]))
                    _r2 = llm_chat([{"role": "system", "content": _sys + " TEMA je obavezna."},
                                    {"role": "user", "content": "%s\n\nTema: %s" % (t, " ".join(_top[:4]))}],
                                   tools=None, timeout=45, temperature=0.2, model=_model)
                    _s3 = str(((_r2 or {}).get("message") or {}).get("content") or "").strip()
                    if _s3 and any(_topic_hit(w, _s3.lower()) for w in _top):
                        _say = _strip_count_annotation(_s3)
                        try:  # PROSE_RESTREAM_V1: show corrected text instead of draft
                            emit_event({"type": "gama_reset"})
                            for _pi in range(0, len(_say), 1024):
                                emit_event({"type": "gama_text", "text": _say[_pi:_pi + 1024]})
                        except Exception:
                            pass
                    else:
                        _pr_reset()
                        return None
        except Exception:
            pass
        _n = _word_target(t)
        if _n:
            for _try in range(2 if _n else 0):
                _say_chk = _strip_count_annotation(_say, _n)
                _wc = len(_re.findall(r"\S+", _say_chk))
                if _wc == _n:
                    _say = _say_chk
                    break
                _fb = ("Prethodni tekst je imao %d rijeci, a trazeno je TACNO %d. "
                       "Prepravi tako da ima tacno %d rijeci i vrati samo tekst." % (_wc, _n, _n))
                _r2 = llm_chat([{"role": "system", "content": _sys + " Tekst mora biti o istoj temi, smislen."},
                                {"role": "user", "content": t + "\n\n" + _fb}],
                               tools=None, timeout=45, temperature=0.2, model=_model)
                _s2 = _strip_count_annotation(str(((_r2 or {}).get("message") or {}).get("content") or "").strip(), _n)
                # COUNT_SANITY_V1: ne prihvataj besmislenu prepravku ("we it is ok go do say")
                if _s2:
                    _ow = set(w.lower() for w in _re.findall(r"[A-Za-z\u010d\u0107\u0161\u017e\u0111]{4,}", _say))
                    _nw = set(w.lower() for w in _re.findall(r"[A-Za-z\u010d\u0107\u0161\u017e\u0111]{4,}", _s2))
                    if _ow & _nw:
                        _say = _s2
                        try:  # PROSE_RESTREAM_V1: show corrected text instead of draft
                            emit_event({"type": "gama_reset"})
                            for _pi in range(0, len(_say), 1024):
                                emit_event({"type": "gama_text", "text": _say[_pi:_pi + 1024]})
                        except Exception:
                            pass
                    else:
                        log("COUNT_SANITY_V1: odbijena besmislena prepravka (%d rijeci)" % len(_re.findall(r"\S+", _s2)))
                        break
            if _n and len(_re.findall(r"\S+", _strip_count_annotation(_say, _n))) != _n:
                log("PROSE_COUNT_MISS_V1: n=%d got=%d -> reset" % (_n, len(_re.findall(r"\S+", _strip_count_annotation(_say, _n)))))
                _pr_reset()
                return None
        return {"ok": True, "say": _say[:12000], "steps": 1, "engine": "prose",
                "fastpath": "prose", "trajectory": [{"tool": "llm_prose", "ok": True}]}
    except Exception:
        return None


