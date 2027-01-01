"""Extracted from gama_harness (_local_mem_grep) into gama_core.memory.local_mem_grep; live harness context resolved at call time."""


def _local_mem_grep(harness, q, limit=5, budget_s=None):
    """MEM_LOCAL_FALLBACK_V1: if brain recall returns nothing, search in ~/.agents/memory.
    MEM_SCAN_V2: only curated .md files + time budget (default 0.4 s)."""
    h = harness
    _mem_files = h._mem_files
    _mem_root = h._mem_root
    log = h.log
    os = h.os
    time = h.time
    try:
        root = _mem_root()
        hits = []
        ql = str(q or "").lower()
        if not ql:
            return ""
        try:
            _budget = float(budget_s if budget_s is not None else os.environ.get("GAMA_MEM_GREP_BUDGET", "0.4"))
        except Exception:
            _budget = 0.4
        _t0 = time.time()
        for fp in _mem_files(root):
            if (time.time() - _t0) > _budget:
                try:
                    log("MEM_SCAN_V2: budzet %.2fs dostignut (%d fajlova)" % (_budget, len(hits)))
                except Exception:
                    pass
                break
            try:
                if os.path.getsize(fp) > 2_000_000:
                    continue
            except Exception:
                continue
            try:
                for i, ln in enumerate(open(fp, encoding="utf-8", errors="ignore"), 1):
                    if ql in ln.lower():
                        hits.append("%s:%d: %s" % (os.path.basename(fp), i, ln.strip()[:220]))
                        if len(hits) >= limit:
                            return "\n".join(hits)
            except Exception:
                continue
        return "\n".join(hits)
    except Exception:
        return ""

