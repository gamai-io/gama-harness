"""Extracted from gama_harness (_plan_n_wanted) into gama_core.agent.plan_n_wanted; live harness context resolved at call time."""


def _plan_n_wanted(harness, txt):
    """The number of steps the user REQUESTS (exactly N / N steps / N numbered steps)."""
    h = harness
    _folda = h._folda
    _re = h._re
    try:
        t = _folda(str(txt or "").lower())
        n = None
        for _rx in (r"\b(?:tacno|exactly)\s+(\d{1,2})\s+(?:(?:numerisan\w*|numbered)\s+)?(?:koraka|koraci|steps?|stavk[ie])\b",
                    r"\b(?:u|in)\s+(\d{1,2})\s+(?:koraka|steps?)\b",
                    r"\b(\d{1,2})\s+(?:(?:numerisan\w*|numbered)\s+)?(?:koraka|koraci|steps?)\b"):
            m = _re.search(_rx, t)
            if m:
                n = int(m.group(1)); break
        if n is None or n < 2 or n > 20:
            return None
        return n
    except Exception:
        return None

