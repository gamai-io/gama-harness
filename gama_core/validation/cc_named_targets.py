"""Extracted from gama_harness (_cc_named_targets) into gama_core.validation.cc_named_targets; live harness context resolved at call time."""


def _cc_named_targets(harness, funcs, text):
    h = harness
    _re = h._re
    _t = str(text or "")
    _n = set()
    for _q in funcs:
        _short = _q.split(".")[-1]
        if _short and _re.search(r'(?<![\w.])%s(?![\w])' % _re.escape(_short), _t, _re.I):
            _n.add(_q)
    return _n

