"""Extracted from gama_harness (_claude_mem_recall) into gama_core.memory.claude_mem_recall; live harness context resolved at call time."""


def _claude_mem_recall(harness, q, k=4):
    """CLAUDE_MEM_V1: our persistent brain (claude-mem :37777) — as the main agent."""
    h = harness
    _is_synth = h._is_synth
    requests = h.requests
    if requests is None or not q:
        return ""
    try:
        r = requests.get("http://127.0.0.1:37777/api/observations", params={"q": str(q)[:200], "limit": int(k)}, timeout=4)
        items = (r.json() or {}).get("items") or []
        out = []
        for it in items[:int(k)]:
            t = str(it.get("title") or "").strip()
            sub = str(it.get("subtitle") or "").strip()[:140]
            if t and not _is_synth(t + " " + sub):
                out.append("- %s%s" % (t, (": " + sub) if sub else ""))
        return "\n".join(out)
    except Exception:
        return ""

