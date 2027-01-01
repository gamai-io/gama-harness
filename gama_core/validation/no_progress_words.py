"""Extracted from gama_harness (_no_progress_words) into gama_core.validation.no_progress_words; live harness context resolved at call time."""


def _no_progress_words(harness, result):
    """Semantic fingerprint of the result: lowercase, no punctuation, set of words."""
    h = harness
    _NO_PROGRESS_META_KEYS = h._NO_PROGRESS_META_KEYS
    _re = h._re
    json = h.json
    try:
        if isinstance(result, dict):
            parts = []
            for k, v in result.items():
                if k in _NO_PROGRESS_META_KEYS:
                    continue
                if isinstance(v, str):
                    parts.append(v)
                elif isinstance(v, bool):
                    continue
                elif isinstance(v, (int, float)):
                    parts.append(str(v))
                elif isinstance(v, (list, tuple, dict)):
                    try:
                        parts.append(json.dumps(v, ensure_ascii=False, sort_keys=True, default=str))
                    except Exception:
                        parts.append(str(v))
            txt = " ".join(parts)
        elif isinstance(result, (list, tuple)):
            txt = json.dumps(result, ensure_ascii=False, sort_keys=True, default=str)
        else:
            txt = str(result or "")
        txt = _re.sub(r"[^\w\s]", " ", txt.lower(), flags=_re.UNICODE)
        return frozenset(w for w in txt.split() if w)
    except Exception:
        return frozenset()

