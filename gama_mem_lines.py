"""Extracted from gama_harness (gama_mem_lines); live harness context resolved at call time."""


def mem_lines(harness):
    """Fuzzy memory: load all lines of our memory (gama + transactions) into cache."""
    h = harness
    _MEM_FUZZ_CACHE = h._MEM_FUZZ_CACHE
    _folda = h._folda
    _is_synth = h._is_synth
    _re = h._re
    log = h.log
    os = h.os
    import time as _t
    _now = _t.time()
    if _MEM_FUZZ_CACHE["lines"] is not None and _now - _MEM_FUZZ_CACHE["t"] < 300:
        return _MEM_FUZZ_CACHE["lines"]
    import glob as _gl
    base = os.path.expanduser("~/.agents/memory")
    files = _gl.glob(base + "/gama/*.md") + _gl.glob(base + "/transakcije/*.md")
    # MEM_LINES_CAP_V1 (2026-12-13, measured: 4214 files / 52 MB, one 27 MB -> first read
    try:
        _cap_n = int(os.environ.get("GAMA_MEM_FILES_MAX", "600") or 600)
        _cap_b = int(os.environ.get("GAMA_MEM_FILE_BYTES", str(512 * 1024)) or (512 * 1024))
        _cap_l = int(os.environ.get("GAMA_MEM_LINES_MAX", "40000") or 40000)
    except Exception:
        _cap_n, _cap_b, _cap_l = 600, 512 * 1024, 40000
    def _mt(fp):
        try:
            return os.path.getmtime(fp)
        except Exception:
            return 0
    files.sort(key=_mt, reverse=True)
    files = files[:_cap_n]
    lines = []
    _skipped_big = 0
    for fp in files:
        if len(lines) >= _cap_l:
            break
        try:
            if os.path.getsize(fp) > _cap_b:
                _skipped_big += 1
                continue
            c = open(fp, encoding="utf-8", errors="replace").read()
        except Exception:
            continue
        fn = os.path.basename(fp)
        for line in c.splitlines():
            if len(lines) >= _cap_l:
                break
            s = line.strip()
            if len(s) < 12 or len(s) > 400 or _is_synth(s):
                continue
            fl = _folda(s.lower())
            words = _re.findall(r"[a-z0-9]+", fl)
            if not words:
                continue
            lines.append((fn, s, fl, words))
    if _skipped_big:
        log("MEM_LINES_CAP_V1: preskoceno %d fajlova > %d B" % (_skipped_big, _cap_b), "warn")
    _MEM_FUZZ_CACHE["t"] = _now
    _MEM_FUZZ_CACHE["lines"] = lines
    return lines


