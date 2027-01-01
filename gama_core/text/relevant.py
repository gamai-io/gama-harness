"""Extracted from gama_harness (_relevant) into gama_core.text.relevant; live harness context resolved at call time."""


def _relevant(harness, it, terms):
    """WEB_RELEVANCE_V1: drop obvious search-engine spam (e.g. random TikTok/Baidu hits)."""
    h = harness
    if not terms:
        return True
    s = (str(it.get("title") or "") + " " + str(it.get("url") or "") + " " + str(it.get("snippet") or "")).lower()
    return any(t in s for t in terms)

