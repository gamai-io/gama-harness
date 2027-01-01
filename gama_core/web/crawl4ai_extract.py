"""Extracted from gama_harness (_crawl4ai_extract) into gama_core.web.crawl4ai_extract; live harness context resolved at call time."""


def _crawl4ai_extract(harness, url, limit=6000):
    """CRAWL4AI_FIT_V1: main page content (fit_markdown) via an isolated venv.
    Returns cleaned text or '' (no exception). Safe if venv/script do not exist."""
    h = harness
    _C4AI_BIN = h._C4AI_BIN
    _C4AI_CACHE = h._C4AI_CACHE
    _C4AI_SCRIPT = h._C4AI_SCRIPT
    _crawl4ai_on = h._crawl4ai_on
    os = h.os
    if not _crawl4ai_on():
        return ""
    _ck = (str(url), int(limit))
    if _ck in _C4AI_CACHE:
        return _C4AI_CACHE[_ck]
    out = ""
    try:
        import subprocess
        p = subprocess.run([_C4AI_BIN, _C4AI_SCRIPT, str(url), str(int(limit))],
                           capture_output=True, timeout=float(os.environ.get("GAMA_CRAWL4AI_TIMEOUT", "50")))
        out = (p.stdout or b"").decode("utf-8", "replace").strip()
        if len(out) < 80:
            out = ""
    except Exception:
        out = ""
    if out:
        if len(_C4AI_CACHE) > 128:
            _C4AI_CACHE.clear()
        _C4AI_CACHE[_ck] = out
    return out

