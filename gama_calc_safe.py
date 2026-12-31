"""Extracted from gama_harness (gama_calc_safe); live harness context resolved at call time."""


def calc_safe(harness, expr):
    """CALC_SAFE_V1: safe calculation from a string (no eval). Supports "N% of M" and arithmetic."""
    h = harness
    _re = h._re
    import ast as _ast
    t = str(expr or "").strip().replace(",", ".")
    m = _re.match(r"(?i)^\s*(\d+(?:\.\d+)?)\s*%\s*(?:od|of)\s*(\d+(?:\.\d+)?)\s*$", t)
    if m:
        return float(m.group(1)) * float(m.group(2)) / 100.0
    m = _re.match(r"(?i)^\s*(\d+(?:\.\d+)?)\s*(?:posto|posto)\s+od\s*(\d+(?:\.\d+)?)\s*$", t)
    if m:
        return float(m.group(1)) * float(m.group(2)) / 100.0
    node = _ast.parse(t, mode="eval")

    def _ev(n):
        if isinstance(n, _ast.Expression):
            return _ev(n.body)
        if isinstance(n, _ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, _ast.UnaryOp) and isinstance(n.op, (_ast.UAdd, _ast.USub)):
            v = _ev(n.operand)
            return v if isinstance(n.op, _ast.UAdd) else -v
        if isinstance(n, _ast.BinOp):
            a1, b1 = _ev(n.left), _ev(n.right)
            if isinstance(n.op, _ast.Add):
                return a1 + b1
            if isinstance(n.op, _ast.Sub):
                return a1 - b1
            if isinstance(n.op, _ast.Mult):
                return a1 * b1
            if isinstance(n.op, _ast.Div):
                return a1 / b1
            if isinstance(n.op, _ast.Mod):
                return a1 % b1
            if isinstance(n.op, _ast.Pow):
                if abs(b1) > 64:
                    raise ValueError("eksponent prevelik")
                return a1 ** b1
        raise ValueError("nedozvoljen izraz")
    return _ev(node)


