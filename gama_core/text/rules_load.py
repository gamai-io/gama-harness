"""Extracted from gama_harness (gama_rules_load); live harness context resolved at call time."""


def rules_load(harness, force=False):
    """Ucitaj rules fajlove (cap RULES_MAX_CHARS, precedence user->project->team)."""
    h = harness
    RULES_MAX_CHARS = h.RULES_MAX_CHARS
    _RULES_CACHE = h._RULES_CACHE
    _rules_sources = h._rules_sources
    _safe_mode_on = h._safe_mode_on
    os = h.os
    time = h.time
    if _safe_mode_on():
        return {"items": [], "text": ""}
    src = _rules_sources()
    sig = []
    for _s, _p in src:
        try:
            sig.append((_s, _p, os.path.getmtime(_p), os.path.getsize(_p)))
        except Exception:
            sig.append((_s, _p, 0, 0))
    sig = tuple(sig)
    if not force and _RULES_CACHE.get("sig") == sig:
        return {"items": _RULES_CACHE["items"], "text": _RULES_CACHE["text"]}
    items = []
    parts = []
    used = 0
    for s, p in src:
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                body = f.read()
        except Exception as e:
            items.append({"source": s, "path": p, "chars": 0, "error": str(e)[:120]})
            continue
        body = str(body or "").strip()
        head = ""
        for ln in body.splitlines():
            if ln.strip() and not ln.strip().startswith("---"):
                head = ln.strip()[:120]
                break
        items.append({"source": s, "path": p, "chars": len(body), "head": head})
        if not body:
            continue
        remaining = max(0, RULES_MAX_CHARS - used)
        if remaining <= 0:
            continue
        chunk = body[:remaining]
        used += len(chunk)
        parts.append("### RULES [%s] %s\n%s" % (s, os.path.basename(p), chunk))
    text = "\n\n".join(parts)[:RULES_MAX_CHARS]
    _RULES_CACHE.update({"sig": sig, "items": items, "text": text, "ts": time.time()})
    return {"items": items, "text": text}


