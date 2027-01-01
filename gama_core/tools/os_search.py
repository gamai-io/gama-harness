"""Extracted from gama_harness (os_search) into gama_core.tools.os_search; live harness context resolved at call time."""


def os_search(harness, q, k=5):
    """KB_OPENSEARCH_V1: full-text via Vast OpenSearch (13.9k documents: skills + code)."""
    _h = harness
    try:
        import requests as _rq
        body = {"size": k, "query": {"multi_match": {"query": str(q)[:200], "fields": ["title^2", "content", "path"]}}}
        r = _rq.post("http://127.0.0.1:9200/gama,gama-docs/_search", json=body, timeout=8)
        hits = ((r.json() or {}).get("hits") or {}).get("hits") or []
        return [{"ref": h.get("_source", {}).get("path"), "score": h.get("_score"),
                 "text": str(h.get("_source", {}).get("content") or "")[:600]} for h in hits]
    except Exception:
        return []

