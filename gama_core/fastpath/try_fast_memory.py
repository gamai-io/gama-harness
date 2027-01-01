"""Extracted from gama_harness (try_fast_memory) into gama_core.fastpath.try_fast_memory; live harness context resolved at call time."""


def try_fast_memory(harness, text):
    """MEMORY_FP_V1: 'pretrazi (nasu) memoriju za X' / 'sjecas se X' -> memory_search (<1s)."""
    h = harness
    _brain_recall = h._brain_recall
    _folda = h._folda
    _mem_answer = h._mem_answer
    _re = h._re
    _redact_secrets = h._redact_secrets
    t = _folda(str(text or "").lower())
    if _re.search(r"(?i)\bpo\s+memorij|memorij\w*\s+(procesa|rama|zauze)|(ram|proces|systemd|top)\w*.*memorij", t):
        return None
    if not _re.search(r'memorij|sjecas se|sjeti se|sjecanj|pamcenj', t):
        return None
    if not _re.search(r'pretrazi|nadji|trazi|reci|pokazi|navedi|izlistaj|sta znas', t):
        return None
    m = _re.search(r'(?:za|o)\s+([A-Za-z0-9_\-]{3,})', text or "")
    q = (m.group(1) if m else "")
    if not q:
        _w = _re.findall(r'\b([A-Z][A-Za-z0-9_\-]{2,})\b', text or "")
        q = _w[0] if _w else ""
    if not q:
        return None
    try:
        rec = _brain_recall(q, 5)
    except Exception:
        return None
    if not rec:
        _ma = _mem_answer(q, 5)
        if not _ma:
            return None
        try:
            _ma = _redact_secrets(_ma)
        except Exception:
            pass
        return {"ok": True, "say": _ma[:2500], "steps": 1, "engine": "memory", "fastpath": "memory"}

