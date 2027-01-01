"""Extracted from gama_harness (_sc_p5_news) into gama_core.sessions.sc_p5_news; live harness context resolved at call time."""


def _sc_p5_news(harness, t, raw=None):
    h = harness
    _SC_P5_RE = h._SC_P5_RE
    _re = h._re
    _sc_news_changelog = h._sc_news_changelog
    try_fast_recap = h.try_fast_recap
    if not _SC_P5_RE.search(t):
        return None
    if _re.search(r"\b(?:istrazi|research|objasni|uporedi|napisi|analiziraj)\b", t):
        return None
    try:
        _r = try_fast_recap(raw or t)
        if isinstance(_r, dict) and _r.get("ok") and _r.get("say"):
            return {"say": _r.get("say"), "source": "recap"}
    except Exception:
        pass
    return _sc_news_changelog(t)

