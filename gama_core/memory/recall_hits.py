"""Extracted from gama_harness (_recall_hits) into gama_core.memory.recall_hits; live harness context resolved at call time."""


def _recall_hits(harness, r):
    """RECALL_UNWRAP_V1: memory_search through exec_tool returns {'ok','via','result':{'hits':[...]}} —
    unwrap to a LIST (previously the dict was treated as 'no hits')."""
    h = harness
    try:
        if not isinstance(r, dict):
            return []
        for key in ("hits", "result", "results"):
            v = r.get(key)
            if isinstance(v, list):
                return v
            if isinstance(v, dict):
                for k2 in ("hits", "result", "results"):
                    v2 = v.get(k2)
                    if isinstance(v2, list):
                        return v2
        tx = r.get("text") or r.get("say") or ""
        if isinstance(tx, str) and tx.strip():
            out = []
            for ln in tx.splitlines():
                ln = ln.strip()
                if not ln:
                    continue
                out.append({"text": ln[2:].strip() if ln.startswith("- ") else ln,
                            "ref": "memory_search", "score": None})
            return out
        return []
    except Exception:
        return []

