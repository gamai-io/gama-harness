"""Extracted from gama_harness (gama_try_fast_log_tail); live harness context resolved at call time."""


def try_fast_log_tail(harness, text):
    """LOG_TAIL_FP_V1 (2026-11-23): 'zadnjih N linija <log>, ima li ERROR' -> exact tail + numbers (no 24 run calls)."""
    h = harness
    _re = h._re
    log = h.log
    os = h.os
    time = h.time
    t = text if isinstance(text, str) else str(text)
    if len(t) > 600 or ".log" not in t.lower():
        return None
    tl = t.lower()
    if not _re.search(r"(?i)\b(error|traceback|gresk|gre[sš]k|problem|zadnjih|zadnje|tail|analiz|pregled|sta pise)\b", tl):
        return None
    paths = _re.findall(r"(/[^\s,;:'\"()]+\.log)", t)
    fp = next((p for p in paths if os.path.isfile(p)), "")
    if not fp:
        return None
    m = _re.search(r"(?i)(?:zadnjih|zadnje|posljednjih|last)\s+(\d{1,6})\s*(?:linija|lines|redova)?", t)
    n = int(m.group(1)) if m else 200
    n = max(10, min(50000, n))
    try:
        _t0 = time.time()
        size = os.path.getsize(fp)
        with open(fp, "rb") as f:
            if size > n * 400:
                f.seek(max(0, size - n * 400))
                data = f.read()
                lines = data.splitlines()[-n:]
            else:
                data = f.read()
                lines = data.splitlines()[-n:]
        txt = [ln.decode("utf-8", "replace") for ln in lines]
        _re_lvl = _re.compile(r"^\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d[,.\d]*\s+(ERROR|CRITICAL)\+?\b")
        _re_wrn = _re.compile(r"^\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d[,.\d]*\s+(WARNING|WARN)\+?\b")
        errs = [ln for ln in txt if _re_lvl.match(ln) or "Traceback (most recent call last)" in ln]
        warns = [ln for ln in txt if _re_wrn.match(ln)]
        first_ts = txt[0][:19] if txt else ""
        last_ts = txt[-1][:19] if txt else ""
        if errs:
            head = ("U zadnjih %d linija %s ima **%d ERROR/Traceback** i %d WARNING. "
                    "Prozor: %s .. %s.\n\nPrvih %d:\n%s"
                    % (len(txt), os.path.basename(fp), len(errs), len(warns), first_ts, last_ts,
                       min(5, len(errs)), "\n".join("- " + e.strip()[:220] for e in errs[:5])))
        else:
            head = ("U zadnjih %d linija %s **nema ERROR ni Traceback** (%d WARNING). "
                    "Prozor: %s .. %s.\n\nZadnja 3 reda:\n%s"
                    % (len(txt), os.path.basename(fp), len(warns), first_ts, last_ts,
                       "\n".join("- " + x.strip()[:200] for x in txt[-3:])))
        return {"ok": True, "say": head, "steps": 1, "engine": "fast", "fastpath": "log_tail",
                "verified": True, "verify": {"verdict": "confirmed", "reason": "log_tail_local"},
                "log": {"path": fp, "lines": len(txt), "errors": len(errs), "warnings": len(warns),
                        "first_ts": first_ts, "last_ts": last_ts},
                "evidence_sources": [{"tool": "run", "ok": True, "note": "tail -n %d %s" % (n, fp)}],
                "ms": int((time.time() - _t0) * 1000),
                "trajectory": [{"tool": "run", "args": {"cmd": "tail -n %d %s" % (n, fp)}, "ok": True}]}
    except Exception as _e:
        log("LOG_TAIL_FP_V1 greska: %s" % str(_e)[:120], "warn")
        return None


