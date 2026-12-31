"""Extracted from gama_harness (gama_try_fast_math_check); live harness context resolved at call time."""


def try_fast_math_check(harness, text):
    """MATH_CHECK_FP_V1: "2+2=5" -> deterministic correction (no tools, no agent)."""
    h = harness
    try:
        import re as _rr
        t = str(text or "")
        # MATH_CHECK_SHORT_ONLY_V1 (CMP7): TASK.md/spec often contains literal equations like "10 + 4 = 14 > 13";
        # never hijack a long task/code prompt — only a short equation-check query.
        if len(t.strip()) > 220 or "```" in t or _rr.search(r"(?i)(TASK\.md|solution\.py|implementiraj|implement\b|entry modul|def\s+\w+\s*\()", t):
            return None
        m = _rr.search(r"(?<![\d.])(-?\d+(?:[.,]\d+)?)\s*([+\-*/])\s*(-?\d+(?:[.,]\d+)?)\s*=\s*(-?\d+(?:[.,]\d+)?)", t)
        if not m:
            return None
        def _n(x):
            return float(str(x).replace(",", "."))
        a, op, b, c = _n(m.group(1)), m.group(2), _n(m.group(3)), _n(m.group(4))
        if op == "+":
            r = a + b
        elif op == "-":
            r = a - b
        elif op == "*":
            r = a * b
        else:
            if b == 0:
                return None
            r = a / b
        def _fmt(x):
            return str(int(x)) if abs(x - int(x)) < 1e-9 else ("%.6f" % x).rstrip("0").rstrip(".")
        if abs(r - c) < 1e-9:
            return {"ok": True, "say": "Tačno: %s %s %s = %s." % (_fmt(a), op, _fmt(b), _fmt(c)),
                    "steps": 0, "engine": "fast-math-check", "fastpath": "math_check",
                    "trajectory": [{"tool": "math_check", "ok": True}]}
        return {"ok": True, "say": "Netačno: **%s %s %s = %s**, ne %s." % (_fmt(a), op, _fmt(b), _fmt(r), _fmt(c)),
                "steps": 0, "engine": "fast-math-check", "fastpath": "math_check",
                "trajectory": [{"tool": "math_check", "ok": True,
                                "args": {"expr": "%s%s%s" % (_fmt(a), op, _fmt(b)), "actual": _fmt(r)}}]}
    except Exception:
        return None


