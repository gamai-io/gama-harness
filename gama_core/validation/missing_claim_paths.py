"""Extracted from gama_harness (_missing_claim_paths) into gama_core.validation.missing_claim_paths; live harness context resolved at call time."""


def _missing_claim_paths(harness, user_text, answer):
    """PATH_CLAIM_GATE_V2 (2026-10-21): gate ONLY when the response CLAIMS the file was created and names
    a concrete path with an extension. Paths in a list/backtick without a claim verb (e.g. a news
    report that merely lists files) are IGNORED — no false "Proof: no file"."""
    h = harness
    _CLAIM_PATH_RE = h._CLAIM_PATH_RE
    _CLAIM_VERB_RE = h._CLAIM_VERB_RE
    _iter_local_claim_paths = h._iter_local_claim_paths
    _re = h._re
    node_hits = h.node_hits
    os = h.os
    try:
        _ans = str(answer or "")
        _usr = str(user_text or "")
        if not _CLAIM_VERB_RE.search(_ans):
            return []
        _ans = _re.sub(r"https?://[^\s`\"\'<>)]+", " ", _ans)
        _ans = _re.sub(r"//(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?:/[^\s`\"\'<>)]*)?", " ", _ans)
        _usr = _re.sub(r"https?://[^\s`\"\'<>)]+", " ", _usr)
        _want = []
        for _p in _iter_local_claim_paths(_ans, _CLAIM_PATH_RE):
            _p = _p.rstrip('.,;:)!?`"\'')
            if not _p or _p in _want:
                continue
            _i = _ans.find(_p)
            _line_pre = _ans[_ans.rfind("\n", 0, _i) + 1:_i]
            _is_list = bool(_re.match(r'\s*(?:[-*\u2022]|\d+[.)])\s*$', _line_pre))
            _is_bt = _line_pre.rstrip().endswith('`') or _ans[_i + len(_p):_i + len(_p) + 1] == '`'
            if (_is_list or _is_bt) and not _CLAIM_VERB_RE.search(_line_pre):
                continue
            _want.append(_p)
        if not _want:
            for _p in _iter_local_claim_paths(_usr, _CLAIM_PATH_RE):
                _p = _p.rstrip('.,;:)!?`"\'')
                if _p and _p not in _want and not os.path.exists(_p) and not any(n != "localnode" for _ln in _usr.splitlines() if _p in _ln for n in node_hits(_ln)):
                    _want.append(_p)
            return _want
        return [_p for _p in _want if not os.path.exists(_p) and not any(n != "localnode" for _ln in _ans.splitlines() if _p in _ln for n in node_hits(_ln))]
    except Exception:
        return []

