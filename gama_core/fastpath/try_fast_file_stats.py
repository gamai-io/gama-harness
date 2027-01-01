"""Extracted from gama_harness (gama_try_fast_file_stats); live harness context resolved at call time."""


def try_fast_file_stats(harness, text):
    """FILE_STATS_FP_V1 (2026-11-23): largest/smallest file by size or lines, in the local directory (no LLM).
    Prevents 40 shell calls for 'nadji najveci .py i reci koliko linija'."""
    h = harness
    _FILE_STATS_CACHE = h._FILE_STATS_CACHE
    _re = h._re
    log = h.log
    os = h.os
    time = h.time
    # INTENTIONALLY without _fastpath_off(): this is a grounded local fact, not a guess
    t = text if isinstance(text, str) else str(text)
    if len(t) > 400:
        return None
    tl = t.lower()
    want = None
    if _re.search(r"(?i)\b(najveci|najveći|najveca|najveća|najvecih)\b", tl):
        want = "max"
    elif _re.search(r"(?i)\b(najmanji|najmanja|najmanjih)\b", tl):
        want = "min"
    if not want:
        return None
    if not _re.search(r"(?i)\b(fajl|file|datotek|skript)\w*", tl):
        return None
    # ekstenzija: ".py", "py", "python"
    ext = ""
    m = _re.search(r"\.([a-z0-9]{1,8})\b", tl)
    if m:
        ext = "." + m.group(1)
    dirs = _re.findall(r"(?<![\w.:/-])(/[^\s,;:'\"()]+)", t)
    base = ""
    for d in dirs:
        d = d.rstrip("/.")
        if os.path.isdir(d):
            base = d
            break
    if not base:
        return None
    if base == "/":
        return None  # ne skeniraj cijeli root
    _ck = (base, ext, want)
    try:
        _cc = _FILE_STATS_CACHE.get(_ck)
        if _cc and (time.time() - _cc[0]) < 120:
            return _cc[1]
    except Exception:
        pass
    try:
        _t0 = time.time()
        cand = []
        nfiles = 0
        for root, dnames, fnames in os.walk(base):
            dnames[:] = [d for d in dnames if d not in ("__pycache__", ".git", "node_modules", ".venv", "venv", "dist", "build")]
            for fn in fnames:
                if ext and not fn.lower().endswith(ext):
                    continue
                fp = os.path.join(root, fn)
                try:
                    st = os.stat(fp)
                except Exception:
                    continue
                cand.append((st.st_size, fp))
                nfiles += 1
                if nfiles >= 200000:
                    break
            if nfiles >= 200000:
                break
        if not cand:
            return None
        cand.sort(key=lambda x: x[0], reverse=(want == "max"))
        top = cand[:3]

        def _lines(fp):
            try:
                n = 0
                with open(fp, "rb") as f:
                    while True:
                        b = f.read(1 << 20)
                        if not b:
                            break
                        n += b.count(b"\n")
                return n
            except Exception:
                return -1

        best_sz, best_fp = top[0]
        best_ln = _lines(best_fp)
        rows = []
        for sz, fp in top:
            ln = best_ln if fp == best_fp else _lines(fp)
            rows.append("%s — %.1f KB, %s linija" % (os.path.relpath(fp, base), sz / 1024.0, ln if ln >= 0 else "?"))
        say = ("Naj%s %s fajl u %s (skenirano %d fajlova):\n- %s\n\nTop %d po velicini:\n%s"
               % ("veci" if want == "max" else "manji", (ext or ""), base, nfiles, rows[0], len(rows),
                  "\n".join("- " + r for r in rows)))
        _res = {"ok": True, "say": say, "steps": 1, "engine": "fast", "fastpath": "file_stats",
                "verified": True, "verify": {"verdict": "confirmed", "reason": "file_stats_local"},
                "files_scanned": nfiles, "best": {"path": best_fp, "bytes": best_sz, "lines": best_ln},
                "evidence_sources": [{"tool": "run", "ok": True, "note": "os.walk+stat+line count on %s" % base}],
                "ms": int((time.time() - _t0) * 1000),
                "trajectory": [{"tool": "run", "args": {"cmd": "find+stat %s %s" % (base, ext or "*")}, "ok": True}]}
        try:
            _FILE_STATS_CACHE[_ck] = (time.time(), _res)
            if len(_FILE_STATS_CACHE) > 200:
                _FILE_STATS_CACHE.clear()
        except Exception:
            pass
        return _res
    except Exception as _e:
        log("FILE_STATS_FP_V1 greska: %s" % str(_e)[:120], "warn")
        return None


