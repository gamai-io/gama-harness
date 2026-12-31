"""Extracted from gama_harness (gama_zbroj); live harness context resolved at call time."""


def zbroj(harness, expr):
    """KALKULATOR_V1: safe deterministic calculator (AST, no eval/exec)."""
    h = harness
    _re = h._re
    # CALC_PATTERNS_V1 (2026-11-16): procenti/PDV/EUR-KM u prirodnom jeziku.
    try:
        from decimal import Decimal as _D, ROUND_HALF_UP as _RH
        def _q(x):
            return str(_D(str(x)).quantize(_D("0.01"), rounding=_RH))
        def _n(x):
            return _D(str(x).replace(" ", "").replace(",", "."))
        _t = str(expr or "").strip().lower().replace("€", " eur ")
        _t = _re.sub(r"\s+", " ", _t).strip()
        _m = _re.search(r"(\d+(?:[.,]\d+)?)\s*(?:%|posto|procenata)\s*od\s*(\d+(?:[.,]\d+)?)", _t)
        if _m:
            _v = _n(_m.group(1)) * _n(_m.group(2)) / _D(100)
            return {"ok": True, "expr": str(expr), "value": float(_v), "say": "%s%% od %s = %s" % (_m.group(1), _m.group(2), _q(_v))}
        _m = _re.search(r"(\d+(?:[.,]\d+)?)\s*(?:bez\s*pdv|pdv\s*bez)", _t)
        if _m:
            _b = _n(_m.group(1)); _nett = _b / _D("1.17")
            return {"ok": True, "expr": str(expr), "value": float(_nett), "say": "%s bez PDV = %s (PDV %s)" % (_q(_b), _q(_nett), _q(_b - _nett))}
        if "pdv" in _t and "bez" not in _t:
            _m = _re.search(r"(\d+(?:[.,]\d+)?)", _t)
            if _m:
                _b = _n(_m.group(1)); _v = _b * _D("1.17")
                return {"ok": True, "expr": str(expr), "value": float(_v), "say": "%s + PDV 17%% = %s" % (_q(_b), _q(_v))}
        _m = _re.search(r"(\d+(?:[.,]\d+)?)\s*eur\w*\s*(?:u|na|->|=>)\s*km", _t)
        if _m:
            _v = _n(_m.group(1)) * _D("1.95583")
            return {"ok": True, "expr": str(expr), "value": float(_v), "say": "%s EUR = %s KM (1 EUR = 1,95583 KM)" % (_q(_n(_m.group(1))), _q(_v))}
        _m = _re.search(r"(\d+(?:[.,]\d+)?)\s*km\s*(?:u|na|->|=>)\s*eur", _t)
        if _m:
            _v = _n(_m.group(1)) / _D("1.95583")
            return {"ok": True, "expr": str(expr), "value": float(_v), "say": "%s KM = %s EUR (1 EUR = 1,95583 KM)" % (_q(_n(_m.group(1))), _q(_v))}
    except Exception:
        pass
    import ast as _ast, operator as _op
    _ops = {_ast.Add: _op.add, _ast.Sub: _op.sub, _ast.Mult: _op.mul,
            _ast.Div: _op.truediv, _ast.FloorDiv: _op.floordiv,
            _ast.Mod: _op.mod, _ast.Pow: _op.pow}
    def _ev(n):
        if isinstance(n, _ast.Expression): return _ev(n.body)
        if isinstance(n, _ast.Constant) and isinstance(n.value, (int, float)): return n.value
        if isinstance(n, _ast.BinOp) and type(n.op) in _ops: return _ops[type(n.op)](_ev(n.left), _ev(n.right))
        if isinstance(n, _ast.UnaryOp) and isinstance(n.op, (_ast.UAdd, _ast.USub)):
            v = _ev(n.operand); return v if isinstance(n.op, _ast.UAdd) else -v
        raise ValueError("nedozvoljen izraz")
    try:
        v = _ev(_ast.parse(str(expr).replace(",", "."), mode="eval"))
        if isinstance(v, float) and v.is_integer(): v = int(v)
        return {"ok": True, "expr": str(expr), "value": v}
    except Exception as e:
        return {"ok": False, "err": "zbroj: %s" % str(e)[:150]}


