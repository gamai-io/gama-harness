"""Extracted from gama_harness (repomap) into gama_core.tools.repomap; live harness context resolved at call time."""


def repomap(harness, path=None, query="", max_files=20, budget=4000):
    h = harness
    WORKDIR = h.WORKDIR
    _repomap2 = h._repomap2
    _repomap_mod = h._repomap_mod
    os = h.os
    time = h.time
    _r2 = _repomap2(path, query, budget=budget)
    if _r2:
        return _r2
    _t0 = time.time()
    m=_repomap_mod()
    if not m: return {"ok":False,"err":"gama_repomap nedostupan"}
    root=str(path or os.path.join(WORKDIR))
    r = m.build_map(root, query or "", int(max_files or 20))
    if isinstance(r, dict):
        r.setdefault("ok", True)
        r.setdefault("top", r.get("top_symbols") or r.get("top") or [])
        r.setdefault("tokens", max(1, len(str(r.get("map") or "")) // 4))
        r.setdefault("ms", int((time.time() - _t0) * 1000))
        r.setdefault("engine", "repomap1")
        if "files" not in r:
            r["files"] = len(r.get("included") or [])
    return r

