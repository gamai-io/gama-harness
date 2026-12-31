"""Extracted from gama_harness (gama_infer_reasoning_levels); live harness context resolved at call time."""


def infer_reasoning_levels(harness, mid):
    """Best-effort per-model effort levels using boundary-aware family tokens."""
    h = harness
    _re = h._re
    try:
        _m = str(mid or "").lower().strip()
        if not _m:
            return []
        _has = lambda pat: bool(_re.search(pat, _m))
        _max = False
        _any = False
        if _has(r"(?:^|[/_.-])deepseek(?:$|[/_.-])"):
            _any = True
            if _has(r"reasoner|(?:^|[/_.-])r1(?:$|[/_.-])|v4|v3\.2|3\.2"):
                _max = True
        if _has(r"(?:^|[/_.-])claude(?:$|[/_.-])"):
            _any = True
            _max = True
        if _has(r"(?:^|[/_.-])gpt-?5(?:\.\d+)?(?:$|[/_.-])"):
            _any = True
            _max = True
        if _has(r"(?:^|[/_.-])o[134](?:$|[/_.-])"):
            _any = True
            _max = True
        if _has(r"(?:^|[/_.-])grok(?:$|[/_.-])"):
            _any = True
            _max = True
        if _has(r"(?:^|[/_.-])glm-?5(?:$|[/_.-])"):
            _any = True
            _max = True
        if _has(r"(?:^|[/_.-])(?:reasoner|thinking|qwen3|qwq|kimi|magistral|r1)(?:$|[/_.-])"):
            _any = True
        if _has(r"gemini-?(?:2\.5|3)(?:$|[/_.-])"):
            _any = True
        if not _any:
            return []
        return ["low", "medium", "high", "max"] if _max else ["low", "medium", "high"]
    except Exception:
        pass
    return []


