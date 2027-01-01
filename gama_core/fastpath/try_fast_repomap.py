"""Extracted from gama_harness (try_fast_repomap) into gama_core.fastpath.try_fast_repomap; live harness context resolved at call time."""


def try_fast_repomap(harness, text):
    """REPOMAP_FP_V1: 'mapa koda foldera X' / repomap -> deterministicki (<0.1s)."""
    h = harness
    WORKDIR = h.WORKDIR
    _folda = h._folda
    _re = h._re
    repomap = h.repomap
    t = _folda(str(text or "").lower())
    if "repomap" not in t and not _re.search(r'(\bmap|mapa|mape|struktura|pregled)\b', t):
        return None
    if not _re.search(r'(kod|code|fajl|file|folder|direktorij|projekt|repo)', t):
        return None
    m = _re.search(r'(/[A-Za-z0-9_./-]{2,})', text or "")
    path = (m.group(1).rstrip('.,') if m else WORKDIR)
    try:
        r = repomap(path, "", 20)
    except Exception:
        return None
    if not (isinstance(r, dict) and r.get("ok")):
        return None
    return {"ok": True, "say": "**Code map: %s** (%s files)\n\n```\n%s\n```" % (r.get("root"), r.get("files"), str(r.get("map"))[:6000]), "steps": 1, "engine": "code", "fastpath": "repomap"}

