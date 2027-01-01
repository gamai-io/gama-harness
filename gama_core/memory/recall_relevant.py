"""Extracted from gama_harness (_recall_relevant) into gama_core.memory.recall_relevant; live harness context resolved at call time."""


def _recall_relevant(harness, hit, query):
    """RECALL_RELEVANT_V1: a hit must share >=60% of the query's significant tokens (prevent noise)."""
    h = harness
    _folda = h._folda
    re = h.re
    try:
        q = [w for w in re.split(r"\s+", _folda(str(query or "").lower())) if len(w) >= 3]
        if not q:
            return True
        blob = _folda((str(hit.get("ref") or "") + " " + str(hit.get("text") or hit.get("content") or "")).lower())
        got = sum(1 for w in q if w in blob)
        need = 1 if len(q) <= 1 else max(2, int(round(len(q) * 0.6)))
        return got >= need
    except Exception:
        return True

