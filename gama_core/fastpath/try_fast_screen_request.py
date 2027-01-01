"""Extracted from gama_harness (try_fast_screen_request) into gama_core.fastpath.try_fast_screen_request; live harness context resolved at call time."""


def try_fast_screen_request(harness, text):
    """SCREEN_SHOT_FP_V1 (2026-11-24): 'screenshot/daj sliku ekrana/displej' -> real capture + [FILE:]."""
    h = harness
    _capture_hc_shot = h._capture_hc_shot
    _local_shot_file = h._local_shot_file
    _re = h._re
    node_hits = h.node_hits
    try:
        t = str(text or "")
        tl = t.lower()
        if len(t) > 200:
            return None
        if not _re.search(r"(?i)(screenshot|snimak ekrana|snimak displej|slika ekrana|sliku ekrana|daj ekran|pogledaj ekran|sta je na ekranu|šta je na ekranu|displej)", tl):
            return None
        if _re.search(r"(?i)(kako|zasto|zašto|objasni|kod|skript|implement)", tl):
            return None
        _hits = node_hits(t)
        _node = _hits[0] if _hits else "localnode"
        if not _hits:
            _lp = _local_shot_file()
            if _lp:
                return {"ok": True, "say": "Here is the screenshot:\n[FILE: %s]" % _lp,
                        "file": _lp, "files": [_lp], "verified": True, "engine": "screen",
                        "fastpath": "screen_shot", "node": "localnode",
                        "trajectory": [{"tool": "hc", "args": {"host": "localnode", "cmd": "shot_region"}, "ok": True, "file": _lp}]}
        _r = _capture_hc_shot(_node, timeout=45)
        if _r.get("ok"):
            _fp = _r.get("path") or _r.get("png")
            return {"ok": True, "say": "Here is the screenshot (%s):\n[FILE: %s]" % (_node, _fp),
                    "file": _fp, "files": [_fp], "verified": True, "engine": "screen",
                    "fastpath": "screen_shot", "node": _node,
                    "trajectory": [{"tool": "hc", "args": {"host": _node, "cmd": "shot_scaled"}, "ok": True, "file": _fp}]}
        return {"ok": False, "say": "Screenshot failed (%s): %s" % (_node, str(_r.get("err"))[:120]),
                "engine": "screen", "fastpath": "screen_shot", "verified": False}
    except Exception:
        return None

