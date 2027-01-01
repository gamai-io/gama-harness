"""Extracted from gama_harness (_fast_code_wanted) into gama_core.agent.fast_code_wanted; live harness context resolved at call time."""


def _fast_code_wanted(harness, text):
    """Return the preferred sister if the request is 'clean code' (code only / return code / no explanation)."""
    h = harness
    _FAST_CODE_ACT_RE = h._FAST_CODE_ACT_RE
    _FAST_CODE_ASK_RE = h._FAST_CODE_ASK_RE
    _FAST_CODE_EXPLICIT2_RE = h._FAST_CODE_EXPLICIT2_RE
    _FAST_CODE_EXPLICIT_RE = h._FAST_CODE_EXPLICIT_RE
    _FAST_CODE_HARD_ACT_RE = h._FAST_CODE_HARD_ACT_RE
    _FAST_CODE_HARD_STRONG_RE = h._FAST_CODE_HARD_STRONG_RE
    _FAST_CODE_NEG_RE = h._FAST_CODE_NEG_RE
    _FAST_CODE_PATH_RE = h._FAST_CODE_PATH_RE
    _FAST_CODE_PREDICT_RE = h._FAST_CODE_PREDICT_RE
    _FAST_CODE_TOPIC_RE = h._FAST_CODE_TOPIC_RE
    _re = h._re
    t = str(text or "")
    if not t.strip():
        return ""
    if _FAST_CODE_PREDICT_RE.search(t):  # FAST_CODE_NOT_PREDICT_V1: "predvidi šta ispisuje kod" nije generisanje koda
        return ""
    if _re.search(r"(?i)(/tmp/|/opt/|/home/|~/|u\s+direktoriju|u\s+fajl|upi[sš]i\s+u|\.json\b|\.txt\b|\.csv\b|\.tsv\b|\.md\b|\.sql\b|obra[cč]un|izra[cč]unaj\s+[^.\n]{0,30}obra[cč]un)", t):
        return ""  # FAST_CODE_DATA_EXCL_V1: data/file compute tasks (CMP3 M10) go straight to agent, not code-sister fallbacks
    # zabrane, ne akcije -> ne smiju blokirati fast_code.
    _tn = _FAST_CODE_NEG_RE.sub(" ", t)
    _hard = bool(_FAST_CODE_HARD_ACT_RE.search(_tn))
    _strong = bool(_FAST_CODE_HARD_STRONG_RE.search(_tn))
    _path = bool(_FAST_CODE_PATH_RE.search(_tn))
    if _FAST_CODE_EXPLICIT2_RE.search(t) and not _strong and not _path:
        return "qwen"
    if _FAST_CODE_EXPLICIT_RE.search(_tn) and not _strong:
        return "qwen"
    if _FAST_CODE_ASK_RE.search(_tn) and _FAST_CODE_TOPIC_RE.search(_tn) and not _FAST_CODE_ACT_RE.search(_tn):
        return "qwen"
    return ""

