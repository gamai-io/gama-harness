"""Extracted from gama_harness (_repeat_key) into gama_core.runtime.repeat_key; live harness context resolved at call time."""


def _repeat_key(harness, text, sid):
    h = harness
    _cur_user = h._cur_user
    _profile = h._profile
    _re = h._re
    import hashlib
    n = _re.sub(r'\s+', ' ', str(text or '').strip().lower())
    try:
        _pk = _profile()
    except Exception:
        _pk = "code"
    try:
        _u = _cur_user() or ""
    except Exception:
        _u = ""
    return hashlib.sha256((n + '|' + str(sid or '') + '|p:' + _pk + '|u:' + _u).encode('utf-8', 'replace')).hexdigest()

