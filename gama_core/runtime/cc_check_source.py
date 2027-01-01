"""Extracted from gama_harness (gama_cc_check_source); live harness context resolved at call time."""


def cc_check_source(harness, old_src, new_src, text, wants):
    h = harness
    _cc_funcs = h._cc_funcs
    _cc_has_hints = h._cc_has_hints
    _cc_named_targets = h._cc_named_targets
    _cc_self_calls = h._cc_self_calls
    import ast as _ast
    _problems, _warns = [], []
    try:
        _new_tree = _ast.parse(str(new_src or ""))
    except Exception as _e:
        return [], ["kod se ne moze parsirati (%s) — provjera preskocena." % str(_e)[:80]]
    _old_tree = None
    if old_src is not None:
        try:
            _old_tree = _ast.parse(str(old_src or ""))
        except Exception:
            _warns.append("original se ne moze parsirati — poredjenje potpisa preskoceno.")
            _old_tree = None
    _new_f = _cc_funcs(_new_tree)
    _old_f = _cc_funcs(_old_tree) if _old_tree is not None else {}
    _named = _cc_named_targets(_new_f, text)
    if _named:
        _targets = set(_named)
    elif _old_f:
        _targets = set()
        for _n, _r in _new_f.items():
            if _n not in _old_f or _old_f[_n]["sig"] != _r["sig"] or _old_f[_n]["dump"] != _r["dump"]:
                _targets.add(_n)
        if not _targets:
            _targets = set(_new_f)
    else:
        _targets = set(_new_f)
    _nodes = [_new_f[_n]["node"] for _n in _targets if _n in _new_f]
    _scan = _nodes if _nodes else [_new_tree]
    _sure = bool(_named or _old_tree is not None or len(_new_f) <= 1)

    if "list comprehension" in wants:
        _lc = any(isinstance(x, _ast.ListComp) for _nd in _scan for x in _ast.walk(_nd))
        _ge = any(isinstance(x, _ast.GeneratorExp) for _nd in _scan for x in _ast.walk(_nd))
        if not _lc:
            _problems.append("trazeno list comprehension nije ispunjeno (nadeno: %s)."
                             % ("generator expression" if _ge else "nema list comprehension"))
    if "dict comprehension" in wants:
        _dc = any(isinstance(x, _ast.DictComp) for _nd in _scan for x in _ast.walk(_nd))
        if not _dc:
            _problems.append("trazeno dict comprehension nije ispunjeno (nadeno: nema dict comprehension).")
    if "sacuvaj potpis" in wants:
        if _old_tree is None:
            _warns.append("potpis nije moguce uporediti (original nije poznat).")
        else:
            _bad = []
            _scope = set(_old_f) if not _named else set(_named)
            for _n in sorted(_scope):
                if _n not in _new_f:
                    _bad.append("%s (uklonjena)" % _n)
                elif _old_f[_n]["sig"] != _new_f[_n]["sig"]:
                    _bad.append("%s (promijenjen)" % _n)
            if _bad:
                _problems.append("trazeno sacuvaj potpis nije ispunjeno (nadeno: %s)." % ", ".join(_bad[:4]))
    if "bez type hints" in wants:
        if _old_tree is None and not _named:
            _warns.append("type hints nije moguce provjeriti bez originala/ciljne funkcije.")
        else:
            _h = [_n for _n in _targets if _n in _new_f and _cc_has_hints(_new_f[_n]["node"])]
            if _h:
                _problems.append("trazeno bez type hints nije ispunjeno (nadeno: type hints u %s)." % ", ".join(_h[:4]))
    if "iterativno" in wants:
        _scope = _targets if (_old_tree is not None or _named) else set()
        if not _scope:
            _warns.append("iterativno: ciljna funkcija nije odredjena (original nije poznat).")
        else:
            _r = [_n for _n in _scope if _n in _new_f and _cc_self_calls(_new_f[_n]["node"], _n.split(".")[-1])]
            if _r:
                _problems.append("trazeno iterativno nije ispunjeno (nadeno: rekurzija u %s)." % ", ".join(_r[:4]))
    if "rekurzivno" in wants:
        _scope = _targets if (_old_tree is not None or _named) else set()
        if not _scope:
            _warns.append("rekurzivno: ciljna funkcija nije odredjena (original nije poznat).")
        elif not any(_cc_self_calls(_new_f[_n]["node"], _n.split(".")[-1]) for _n in _scope if _n in _new_f):
            _problems.append("trazeno rekurzivno nije ispunjeno (nadeno: nema rekurzivnog poziva).")

    if _problems and not _sure:
        _warns.extend(_problems)
        _warns.append("ciljna funkcija nije pouzdano odredjena — samo upozorenje (bez ok=false).")
        _problems = []
    return _problems, _warns


