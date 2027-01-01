"""Extracted from gama_harness (_claimed_output_paths) into gama_core.validation.claimed_output_paths; live harness context resolved at call time."""


def _claimed_output_paths(harness, say):
    """PATH_CLAIM_GATE_V2: return output files that the response CLAIMS it created.
    Without a claim verb -> []. Path in a list/backtick without a verb nearby -> ignore."""
    h = harness
    _CLAIM_OUT_EXT_RE = h._CLAIM_OUT_EXT_RE
    _CLAIM_VERB_RE = h._CLAIM_VERB_RE
    _re = h._re
    try:
        _say = str(say or "")
        if not _CLAIM_VERB_RE.search(_say):
            return []
        _out = []
        for _m in _CLAIM_OUT_EXT_RE.finditer(_say):
            _p = _m.group(1).strip('`"\'')
            _i = _m.start()
            _line_pre = _say[_say.rfind("\n", 0, _i) + 1:_i]
            _is_list = bool(_re.match(r'\s*(?:[-*\u2022]|\d+[.)])\s*$', _line_pre))
            _is_bt = _line_pre.rstrip().endswith('`') or _say[_m.end():_m.end() + 1] == '`'
            if (_is_list or _is_bt) and not _CLAIM_VERB_RE.search(_line_pre):
                continue
            if _p not in _out:
                _out.append(_p)
        return _out
    except Exception:
        return []

