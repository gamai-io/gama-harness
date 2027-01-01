"""Extracted from gama_harness (_constraint_fix) into gama_core.text.constraint_fix; live harness context resolved at call time."""


def _constraint_fix(harness, c):
    h = harness
    _CONSTRAINT_POOL = h._CONSTRAINT_POOL
    n, letter, inc = c.get("n"), c.get("letter"), c.get("include")
    if n and not letter and not inc:
        return None
    if not n or int(n) < 1 or int(n) > 8:
        return None
    n = int(n)
    if inc and letter and str(letter).lower() in str(inc).lower():
        return None
    pool = [w for w in _CONSTRAINT_POOL
            if (not letter or str(letter).lower() not in w.lower())
            and (not inc or w.lower() != str(inc).lower())]
    pool = [w for w in pool if len(w) >= 2]
    if inc:
        if n == 1:
            return str(inc)
        need = n - 1
        if need > len(pool):
            return None
        return " ".join(pool[:need] + [str(inc)])
    if n > len(pool):
        return None
    return " ".join(pool[:n])

