"""Extracted from gama_harness (gama_mem_hits); live harness context resolved at call time."""


def mem_hits(harness, q, limit=8):
    """MEM_HITS_V2: scans memory (without INDEX.md), returns [{file,line,text}] without duplicates."""
    h = harness
    _mem_files = h._mem_files
    _mem_root = h._mem_root
    os = h.os
    time = h.time
    try:
        import glob as _gl
        ql = str(q or "").strip().lower()
        if not ql:
            return []
        root = _mem_root()
        try:
            cap = max(1, int(limit))
        except Exception:
            cap = 8
        seen = set()
        hits = []
        try:
            _budget = float(os.environ.get("GAMA_MEM_GREP_BUDGET", "0.4"))
        except Exception:
            _budget = 0.4
        _t0b = time.time()
        for fp in _mem_files(root):
            if (time.time() - _t0b) > _budget:
                break
            bn = os.path.basename(fp)
            if bn.upper() == "INDEX.MD":
                continue
            try:
                fh = open(fp, encoding="utf-8", errors="ignore")
            except Exception:
                continue
            try:
                for i, ln in enumerate(fh, 1):
                    s = str(ln or "").strip()
                    if not s or ql not in s.lower():
                        continue
                    _sl = s.lower()
                    if any(_mk in _sl for _mk in ("iz nase memorije", "iz na\u0161e memorije",
                                                  "q: ", "gama_eval", "eval_full", "golden_set",
                                                  "eval_recheck")):
                        continue
                    key = (bn, s)
                    if key in seen:
                        continue
                    seen.add(key)
                    hits.append({"file": bn, "path": fp, "line": i, "text": s})
                    if len(hits) >= cap:
                        return hits
            except Exception:
                continue
            finally:
                try:
                    fh.close()
                except Exception:
                    pass
        return hits
    except Exception:
        return []


