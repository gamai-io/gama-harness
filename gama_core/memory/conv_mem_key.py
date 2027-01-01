"""Extracted from gama_harness (_conv_mem_key) into gama_core.memory.conv_mem_key; live harness context resolved at call time."""


def _conv_mem_key(harness, sid, u):
    h = harness
    _re = h._re
    try:
        import hashlib as _h
        _u = _re.sub(r"\s+", " ", str(u or "")).strip().lower()
        return "%s|%s" % (str(sid or ""), _h.sha1(_u.encode("utf-8", "replace")).hexdigest()[:16])
    except Exception:
        return "%s|%s" % (str(sid or ""), str(u or "")[:80])

