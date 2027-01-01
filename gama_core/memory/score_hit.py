"""Extracted from gama_harness (_score_hit) into gama_core.memory.score_hit; live harness context resolved at call time."""


def _score_hit(harness, it, terms):
    """WEB_SCORE_V1: weight title/url matches over snippet, require a distinctive term there."""
    h = harness
    if not terms:
        return 1
    title = str(it.get("title") or "").lower()
    url = str(it.get("url") or "").lower()
    snip = str(it.get("snippet") or "").lower()
    tu = title + " " + url
    alltxt = tu + " " + snip
    distinct = [t for t in terms if not t.isdigit() and t not in ("latest", "new", "best", "top", "free")]
    if distinct and not any(t in tu for t in distinct):
        return 0
    return (3 * sum(1 for t in terms if t in title)
            + sum(1 for t in terms if t in url)
            + sum(1 for t in terms if t in snip))

