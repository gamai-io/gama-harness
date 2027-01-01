"""Extracted from gama_harness (_conv_mem_score) into gama_core.memory.conv_mem_score; live harness context resolved at call time."""


def _conv_mem_score(harness, it, toks):
    h = harness
    if not toks:
        return 0
    try:
        u = str(it.get("u") or "").lower()
        a = str(it.get("a") or "").lower()
        sc = 0
        for t in set(toks):
            if t in u:
                sc += 3 if len(t) >= 5 else 2
            if t in a:
                sc += 2 if len(t) >= 5 else 1
        return sc
    except Exception:
        return 0

