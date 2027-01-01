"""Extracted from gama_harness (gama_numeric_claim_gate); live harness context resolved at call time."""


def numeric_claim_gate(harness, text, out):
    """NUMERIC_CLAIM_GATE_V1 (2026-11-27): a number without proof = fabrication.

    Small models readily invent "70 million inhabitants" for a made-up entity. If the question asks for
    a fact, the answer contains a large number, and no tool succeeded — we ask for a correction once;
    if it still fabricates, the answer gets a clear mark that it is not verified.
    """
    h = harness
    TOOLS = h.TOOLS
    _CUR_SID_V = h._CUR_SID_V
    _gate_fail = h._gate_fail
    _gate_weaker = h._gate_weaker
    _has_dsml = h._has_dsml
    _re = h._re
    _sane_model = h._sane_model
    _sess_deque = h._sess_deque
    _sid_fact_get = h._sid_fact_get
    json = h.json
    llm_chat = h.llm_chat
    log = h.log
    os = h.os
    try:
        if not isinstance(out, dict) or not str(out.get("say") or "").strip():
            return out
        t = str(text or "")
        if str(out.get("fastpath") or "") in ("recall", "recall_synth", "recall_local", "recall_owner", "recall_empty"):
            return out
        if _re.search(r"(?i)(iz\s+sje[cć]anj|iz\s+sjecanj|ove\s+sesije|u\s+ovoj\s+sesiji|prethodn|ranije|"
                      r"zapamti|memorij|historij|istorij|sje[cć]a[sš]|sjeca[sš]|ranije\s+izra[cč]unao|"
                      r"pytestu\s+za|koji\s+(?:si\s+)?(?:alat|tool)|koje\s+(?:si\s+)?alate|"
                      r"(?:šta|sta)\s+si\s+koristio|je\s+li\s+uspio|"
                      r"sam\s+ti\s+(?:rekao|dao|poslao|napisao)|rekao\s+sam|"
                      r"prvoj\s+poruci|na\s+po[cč]etku|u\s+ovom\s+razgovoru|po[cč]etku\s+razgovora|"
                      r"kontrolni\s+broj|bez\s+alata|kod\s+testa|testni\s+kod|zapam[cć]en)", t):
            return out
        # NUMERIC_SAY_DEFINED_V1 (2026-12-15, root-cause audit): _say was defined ONLY
        _say = str(out.get("say") or "")
        try:
            # numeric gate ih ne smije prepisati u "Nemam".
            _sfn = _sid_fact_get(str(_CUR_SID_V.get() or "")) or []
            _sfb = " ".join(str(x) for x in _sfn).lower()
            _nums_say = _re.findall(r"\d[\d.,]{2,}", _say)
            _codes_q = _re.findall(r"[A-Z]{2,}-?\d{2,}", str(t))
            if (_sfb and _nums_say
                    and (_codes_q or _re.search(r"(?i)(la[zž]n\w*|nepotvr[dđ]\w*|zapamtili|sje[cć]anj|"
                                                 r"ova\s+sesija|u\s+ovoj\s+sesiji|rezime|sa[zž]etak)", t))
                    and sum(1 for _n in _nums_say if _n in _sfb) >= max(1, len(_nums_say) // 2)):
                return out
        except Exception as _nfe:
            try:
                log("NUMERIC_FACTS_SOURCE_V1 skip: %s" % str(_nfe)[:120], "warn")
            except Exception:
                pass
        if not _re.search(r"(?i)\b(koji|koja|koje|koliko|kada|gdje|gde|ko je|sta je|\u0161ta je)\b", t):
            return out
        if ((not out.get("numeric_claim_fixed")) and (out.get("verified") or str(out.get("engine") or "") in (
                "sql_count", "db", "math", "pct", "file_io", "doc", "web", "memory", "deterministic")
                or str(out.get("fastpath") or "") in ("sql_count", "dbcount", "db"))):
            return out
        _big = _re.search(r"\b\d{1,3}(?:[.\s]\d{3})+\b|\b\d{4,}\b|"
                          r"\b\d+(?:[.,]\d+)?\s*(?:miliona|milijuna|milijardi|hiljada)\b", _say)
        if not _big:
            return out
        # SYSTEM_STATE_TRUSTED_V1: date/host/OS/tool count in SYSTEM_STATE_V1 are trusted facts, not fabrication
        try:
            import socket as _sks2, datetime as _dt2
            _now2 = _dt2.datetime.now()
            _trusted2 = {_now2.strftime("%d.%m.%Y."), _now2.strftime("%d.%m.%Y"), _now2.strftime("%Y-%m-%d"),
                         _now2.strftime("%d.%m."), _sks2.gethostname(), str(len(TOOLS))}
            _qsys2 = bool(_re.search(r"(?i)(datum|vreme|vrijeme|danas|host|ra[cč]unar|sistem|os\b|operativn|alata|\b alata|tool|alata)", t))
            if _qsys2 and any(str(_x) in _say for _x in _trusted2 if str(_x)):
                return out
        except Exception:
            pass
        # NUMERIC_NO_CLOBBER_V1: numericki gate (60) ne smije cijeli `say` zamijeniti
        if not _gate_weaker(out, 60):
            return out
        _tools_ok = any(isinstance(x, dict) and x.get("ok") for x in (out.get("trajectory") or []))
        if _tools_ok:
            return out
        _hist_msgs = []
        _hist_hit = False
        _hist_nums = set()
        try:
            _sidn = str(_CUR_SID_V.get() or "")
            if _sidn:
                _hist_msgs = [json.dumps(_m, ensure_ascii=False)
                              for _m in list(_sess_deque(_sidn))[-30:] if isinstance(_m, dict)]
                for _hm in _hist_msgs:
                    for _hx in _re.findall(r"\d[\d.,]{1,}", _hm):
                        _hist_nums.add(_hx.strip(".,"))
                _nums_n = [x.strip(".,") for x in _re.findall(r"\d[\d.,]{2,}", _say)]
                _hist_digits = {_re.sub(r"\D+", "", _x) for _x in _hist_nums}
                _num_digits = [_re.sub(r"\D+", "", _x) for _x in _nums_n]
                def _nhit(_tok, _dig):
                    return bool((_tok in _hist_nums) or (len(_dig) >= 4 and _dig in _hist_digits))
                _hist_hit = bool(_nums_n and any(_nhit(_n, _d) for _n, _d in zip(_nums_n[:12], _num_digits[:12])))
                if _nums_n and all(_nhit(_n, _d) for _n, _d in zip(_nums_n[:8], _num_digits[:8])):
                    return out
        except Exception:
            pass
        if out.get("numeric_claim_fixed"):
            out["say"] = ("_Nije provjereno (nema izvora u alatima)._<br><br>" + _say)[:3200]
            out["verified"] = False
            _gate_fail(out, "numeric_claim")
            return out
        _ctx_txt = "\n".join(x[:1200] for x in _hist_msgs[-8:]) if _hist_msgs else "(nema historije)"
        _r = llm_chat([{"role": "system", "content":
                        "Odgovori bez izmisljanja. Ako je odgovor/ broj doslovno naveden u KONTEKSTU SESIJE, "
                        "zadrži ga i ne mijenjaj. Ako broj/ime nije provjerljivo ni iz konteksta ni iz pouzdanog izvora, "
                        "reci 'Nemam taj podatak' i zasto. NIKAD ne izmisljaj brojeve stanovnika, godina ili imena."},
                       {"role": "user", "content": "PITANJE: %s\n\nKONTEKST SESIJE (pouzdan izvor):\n%s\n\nTRENUTNI ODGOVOR: %s" % (
                           t[:600], _ctx_txt[:4000], _say[:1200])}],
                      tools=None, timeout=30, temperature=0.1,
                      model=_sane_model(os.environ.get("GAMA_EXPLAIN_MODEL") or "deepseek/deepseek-flash"))
        _s2 = str(((_r or {}).get("message") or {}).get("content") or "").strip()
        if _s2 and not _has_dsml(_s2):
            if _hist_hit and _re.search(r"(?i)nemam\s+taj\s+podatak|ne\s+mogu\s+(?:potvrditi|navesti)", _s2):
                log("NUMERIC_CLAIM_GATE_V1: skip (context evidence present)")
                return out
            out["say"] = _s2[:3000]
            out["numeric_claim_fixed"] = True
            _gate_fail(out, "numeric_claim")
            # NUMERIC_NO_OK_RAISE_V1 (2026-12-15, root-cause audit): gate ne smije podici ok
            out["verified"] = False
            log("NUMERIC_CLAIM_GATE_V1: prepravljen odgovor bez dokaza")
    except Exception:
        pass
    return out


