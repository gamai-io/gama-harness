"""Extracted from gama_harness (_requested_json_keys) into gama_core.text.requested_json_keys; live harness context resolved at call time."""


def _requested_json_keys(harness, text):
    """Return the requested field names (verbatim, in order) when the user lists them comma-separated, e.g. 'konto,naziv,promet'."""
    h = harness
    _JSON_FIELD_LIST_RE = h._JSON_FIELD_LIST_RE
    _JSON_FIELD_SYN = h._JSON_FIELD_SYN
    _re = h._re
    try:
        m = _JSON_FIELD_LIST_RE.search(str(text or ""))
        if not m:
            return []
        out = []
        for tok in _re.split(r'[,]', m.group(1)):
            w = _re.sub(r'[^A-Za-z\u010c\u0106\u017d\u0160\u0110\u010d\u0107\u017e\u0161\u0111]', '', tok).strip().lower()
            k = _JSON_FIELD_SYN.get(w)
            if k and k not in out:
                out.append(k)
        return out if len(out) >= 2 else []
    except Exception:
        return []

