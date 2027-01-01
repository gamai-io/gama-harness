"""Extracted from gama_harness (gama_math_answer); live harness context resolved at call time."""


def math_answer_core(harness, text):
    """MATH_EXACT_V1 core."""
    h = harness
    _agent_first = h._agent_first
    _f2 = h._f2
    _fmtnum = h._fmtnum
    _is_code_task = h._is_code_task
    _num = h._num
    _re = h._re
    _sc_math_ok = h._sc_math_ok
    _sc_numeric_ok = h._sc_numeric_ok
    _turn_route = h._turn_route
    try:
        _rr = _turn_route(str(text or ""))
        if not (_rr.get("allow_fastpath") and str(_rr.get("owner") or "").startswith("math.")):
            return None
    except Exception:
        pass
    try:
        _mt = str(text or "")
        if (_re.search(r"(?i)\b(koji je|koja je|koje je|gdje je|gde je|kako se zove|ko je|\u0161ta je|sta je|"
                       r"what is|who is|where is)\b", _mt)
                and _re.search(r"(?i)\b(i|te|a)\b", _mt)
                and _re.search(r"\d", _mt)):
            return None
    except Exception:
        pass
    try:
        if _is_code_task(text):
            return None
        if _agent_first() and not (_sc_math_ok(text) or _sc_numeric_ok(text)):
            return None
    except Exception:
        pass
    t=(text or "").strip().lower()
    t=_re.sub(r"[?!]+\s*$", "", t)
    t=_re.sub(r"(?<!\d)\.\s*$", "", t).strip()
    t=_re.sub(r"(?<=\d)\s*(?:puta|krat|pomnozeno)\s*(?=\d)", " * ", t)
    t=_re.sub(r"(?<=\d)\s*plus\s*(?=\d)", " + ", t)
    t=_re.sub(r"(?<=\d)\s*minus\s*(?=\d)", " - ", t)
    t=_re.sub(r"(?<=\d)\s*(?:podijeljeno|podjeljeno)\s*(?:sa)?\s*(?=\d)", " / ", t)
    if not _re.search(r"\d", t):
        return None
    try:  # MATH_NESTED_PCT_V1: "A% od (B + C% od D)"
        _mn = _re.search(r"(\d+(?:[.,]\d+)?)\s*%\s*(?:od|of)\s*\(([^()]+)\)", t)
        if _mn and "%" in _mn.group(2):
            _inner = _re.sub(r"(\d+(?:[.,]\d+)?)\s*%\s*(?:od|of)\s*(\d+(?:[.,]\d+)?)",
                             lambda z: "(%s/100*%s)" % (z.group(1).replace(",", "."), z.group(2).replace(",", ".")),
                             _mn.group(2))
            if _re.match(r"^[0-9+\-*/().\s]+$", _inner):
                _v = float(eval(_inner, {"__builtins__": {}}, {}))
                _out = float(_mn.group(1).replace(",", ".")) / 100.0 * _v
                return {"ok": True, "say": "%s%% od (%s) = **%.2f**" % (_mn.group(1), _mn.group(2), _out),
                        "engine": "math", "fastpath": "math_nested"}
    except Exception:
        pass
    if ((len(_re.findall(r"\d+(?:[.,]\d+)?\s*%", t)) >= 2
         and not _re.search(r"rabat\w*|popust\w*|discount|skonto|snizenj\w*", t))
            or ("%" in t and _re.search(r"[()]", t))):
        return None
    try:
        _pm = _re.search(r'(\d+(?:[.,]\d+)?)\s*%\s*(?:od|of)\s*(\d+(?:[.,]\d+)?)', t)
        if _pm and not any(w in t for w in ("ponud", "predracun", "faktur", "otpremnic")) and not _re.search(r"\+|\bplus\b|\bdodaj\w*\b|\bminus\b|\bumanji\w*\b|\*|/", t):
            from decimal import Decimal as _D, ROUND_HALF_UP as _RH
            _pc = _D(_pm.group(1).replace(",", ".")); _am = _D(_pm.group(2).replace(",", "."))
            _r = (_am * _pc / _D(100)).quantize(_D("0.01"), rounding=_RH)
            return {"ok": True, "say": "%s%% od %s = **%s**" % (_pm.group(1), _pm.group(2), _r),
                    "steps": 0, "engine": "math", "fastpath": "math_pct"}
    except Exception:
        pass
    if any(w in t for w in ("ponud", "predracun", "faktur", "otpremnic", "napravi racun", "napravi ra\u010dun")):
        return None
    # A2) RABAT_PDV_V1 (V15 2026-10-10): "<base> with discount <r>% (+ VAT <p>%)" -> net = base*(1-r/100)*(1+p/100)
    if _re.search(r"rabat\w*|popust\w*|discount|skonto|snizenj\w*|snizhenj\w*", t):
        _rm = _re.search(r"(?:rabat\w*|popust\w*|discount|skonto|snizenj\w*)\s*(?:od\s*)?(?:\w+\s*){0,2}?(\d[\d\.,]*)\s*%", t)
        if not _rm:
            _rm = _re.search(r"(\d[\d\.,]*)\s*%\s*(?:rabat\w*|popust\w*|discount|skonto|snizenj)", t)
        _rate = _num(_rm.group(1)) if _rm else None
        _bmm = _re.search(r"(\d[\d\.,]*)\s*(?:km)?\s*(?:sa|s|minus|\-|uz)?\s*(?:rabat\w*|popust\w*|discount|skonto)", t)
        _base = _num(_bmm.group(1)) if _bmm else None
        if _base is None:
            _price_ctx = bool(_re.search(r"\b(km|cijena|cijenu|osnovic\w*|vrijednost|vpc|nabavn\w*)\b", t))
            for _nn in _re.findall(r"\d[\d\.,]*", t):
                if _rate is not None and abs(_num(_nn) - _rate) <= 1e-9:
                    continue
                _cand = _num(_nn)
                if _cand >= 1000 or _price_ctx:
                    _base = _cand
                    break
        if _base is not None and _rate is not None:
            from decimal import Decimal as _D
            _B = _D(str(_base)); _R = _D(str(_rate))
            _neto = _B * (_D(1) - _R/_D(100))
            _pm = _re.search(r"pdv(?:-?a)?\s*(?:od\s*)?(\d[\d\.,]*)\s*%", t) or _re.search(r"(\d[\d\.,]*)\s*%\s*pdv", t)
            if _pm:
                _P = _D(str(_num(_pm.group(1))))
                _val = _neto * (_D(1) + _P/_D(100))
                _say = ("**Rabat + PDV:**\n"
                        "- Osnovna cijena: %s\n- Rabat %s%%: -%s\n- Neto (nakon rabata): %s\n"
                        "- PDV %s%%: +%s\n- **Ukupno sa PDV: %s**"
                        % (_f2(_B), _f2(_R), _f2(_B-_neto), _f2(_neto), _f2(_P), _f2(_val-_neto), _f2(_val)))
            else:
                _val = _neto
                _say = ("**Rabat:**\n- Osnovna cijena: %s\n- Rabat %s%%: -%s\n- **Cijena nakon rabata: %s**"
                        % (_f2(_B), _f2(_R), _f2(_B-_neto), _f2(_neto)))
            return {"ok": True, "say": _say, "engine": "math", "fastpath": "math"}
    # A3) MARZA_V1 (V15 2026-10-10): "marza ... VPC <a> ... MPC <b>"
    if _re.search(r"marz|mar\u017e", t) and _re.search(r"vpc|nabavn", t) and _re.search(r"mpc|prodajn", t):
        _vm = _re.search(r"(?:vpc|nabavn\w*)(?:\s+\w+){0,2}?\s*(\d[\d\.,]*)", t)
        _mm = _re.search(r"(?:mpc|prodajn\w*)(?:\s+\w+){0,2}?\s*(\d[\d\.,]*)", t)
        if _vm and _mm:
            from decimal import Decimal as _D2
            _V = _D2(str(_num(_vm.group(1)))); _M = _D2(str(_num(_mm.group(1))))
            _diff = _M - _V
            _pv = (_diff/_V*_D2(100)) if _V else _D2(0)
            _pm2 = (_diff/_M*_D2(100)) if _M else _D2(0)
            _kf = (_M/_V) if _V else _D2(0)
            _say = ("**Mar\u017ea (VPC %s / MPC %s):**\n- Razlika (bruto mar\u017ea): **%s KM**\n"
                    "- Mar\u017ea na nabavnu (VPC): **%s%%**\n- Mar\u017ea na prodajnu (MPC): **%s%%**\n- Koeficijent: **%.4f**"
                    % (_f2(_V), _f2(_M), _f2(_diff), _f2(_pv), _f2(_pm2), float(_kf)))
            return {"ok": True, "say": _say, "engine": "math", "fastpath": "math"}
    # A) "<num> with VAT <p>%" / "<num> + VAT <p>"
    m=_re.search(r"(\d[\d\.,]*)\s*(?:km)?\s*(?:sa|s|plus|\+|bez)?\s*pdv(?:-?a)?\s*(\d[\d\.,]*)?", t)
    if ("pdv" in t) and m and not _re.search(r"od |popust|rabat|vpc|nabavn|marz|marž", t):
        base=_num(m.group(1)); rate=_num(m.group(2)) if m.group(2) else 17.0
        # PDV_BEZ_FIX_V1 (2026-11-15): "without VAT" = amount is WITH VAT -> extract VAT (divide)
        if _re.search(r"\bbez\s*pdv|pdv(?:-?a)?\s*bez|osnovic", t):
            _neto = base/(1+rate/100.0)
            return {"ok":True,"say":"%s bez PDV %s%% = **%.2f** (PDV %.2f)" % (base, _fmtnum(rate), _neto, base-_neto),
                    "engine":"math","fastpath":"math_bez_pdv"}
        val=base*(1+rate/100.0)
        return {"ok":True,"say":"%.2f + PDV %s%% = **%.2f**" % (base, _fmtnum(rate), val), "engine":"math","fastpath":"math"}
    # B) "X% od Y" | "X posto od Y" | "X procenata od Y" | "X percent of Y" (MJERA_POSTO_V1)
    m=_re.search(r"(\d[\d\.,]*)\s*(?:%|posto|procen(?:at|ata|t)|percent|pct)\s*(?:od|of)\s*(\d[\d\.,]*)", t)
    if m and not _re.search(r"\+|\bplus\b|\bdodaj\w*\b|\bminus\b|\bumanji\w*\b|\bputa\b|\bkrat\b|\*|/", t):
        val=_num(m.group(1))/100.0*_num(m.group(2))
        return {"ok":True,"say":"%s%% od %s = **%.2f**" % (m.group(1), m.group(2), val), "engine":"math","fastpath":"math"}
    mm=_re.search(r"(?:koliko je|izracunaj|izračunaj|sracunaj|sračunaj|calculate|koliko)\s*:?\s*([0-9\.,\s+\-*/()x×%]+)$", t)
    expr=mm.group(1) if mm else (t if _re.fullmatch(r"[\d\.,\s+\-*/()x×%]+", t) else None)
    if expr:
        e=expr.replace("x","*").replace("×","*").replace(" ","")
        # normalize numbers with dot-as-thousands
        e=_re.sub(r"(\d)\.(?=\d{3}\b)", r"\1", e)
        if _re.fullmatch(r"[0-9+\-*/().,%]+", e):
            try:
                import ast
                node=ast.parse(e, mode="eval")
                for n in ast.walk(node):
                    if not isinstance(n,(ast.Expression,ast.BinOp,ast.UnaryOp,ast.Constant,ast.Add,ast.Sub,ast.Mult,ast.Div,ast.USub,ast.UAdd,ast.Load,ast.Pow,ast.Mod)):
                        return None
                val=eval(compile(node,"<m>","eval"), {"__builtins__":{}}, {})
                return {"ok":True,"say":"%s = **%s**" % (expr.strip(), _fmtnum(val)), "engine":"math","fastpath":"math"}
            except Exception:
                return None
    return None


