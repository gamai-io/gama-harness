"""Extracted from gama_harness (gama_shot_describe); live harness context resolved at call time."""


def shot_describe_fast(harness, text, cap_s=90.0):
    """SHOT_DESC_CAP_V1: screenshot + opis u jednom pozivu; tvrdi rok (default 45s)."""
    h = harness
    DATA_DIR = h.DATA_DIR
    _deep_b64 = h._deep_b64
    _extract_b64 = h._extract_b64
    _named_remote_node = h._named_remote_node
    _shrink_b64 = h._shrink_b64
    _vision_text = h._vision_text
    _vision_vast = h._vision_vast
    fleet_hc = h.fleet_hc
    log = h.log
    os = h.os
    time = h.time
    vision_ask = h.vision_ask
    import threading as _th
    _t0 = time.time()
    try:
        _node = _named_remote_node(text) or "workstation"
    except Exception:
        _node = "workstation"
    _b64 = ""
    try:
        _box = {}

        def _grab():
            try:
                _box["r"] = fleet_hc(_node, "screenshot_b64", timeout=120)
            except Exception as _e:
                _box["r"] = {"ok": False, "err": str(_e)[:120]}

        _gt = _th.Thread(target=_grab, daemon=True)
        _gt.start()
        _gt.join(30.5)
        if _gt.is_alive():
            return {"ok": False, "say": "Screenshot did not arrive within 30s (node **%s** is not responding)." % _node,
                    "err": "screenshot timeout", "steps": 0, "fastpath": "shot_desc",
                    "trajectory": [{"tool": "hc", "args": {"host": _node, "cmd": "screenshot_b64"}, "ok": False}]}
        _rd = _box.get("r") or {}
        _b64 = ""
        try:
            _od = _rd.get("out") if isinstance(_rd, dict) else None
            if isinstance(_od, dict):
                _b64 = _extract_b64(_od) or ""
        except Exception:
            _b64 = ""
        if not _b64:
            _b64 = _deep_b64(_rd) or _extract_b64(_rd) or ""
    except Exception:
        _b64 = ""
    if not _b64:
        return {"ok": False, "say": "Screenshot failed on **%s** (no image)." % _node,
                "err": "screenshot timeout", "steps": 0, "fastpath": "shot_desc",
                "trajectory": [{"tool": "hc", "args": {"host": _node, "cmd": "screenshot_b64"}, "ok": False}]}
    _fp = ""
    try:
        import base64 as _b
        _dir = os.path.join(DATA_DIR, "out")
        os.makedirs(_dir, exist_ok=True)
        _fp = os.path.join(_dir, "shot_%s_%s.png" % (_node, time.strftime("%H%M%S")))
        with open(_fp, "wb") as _f:
            _f.write(_b.b64decode(_b64))
        if os.path.getsize(_fp) < 1000:
            _fp = ""
    except Exception:
        _fp = ""
    _left = max(5.0, float(cap_s) - (time.time() - _t0))
    _v = {}
    try:
        _b64v = _shrink_b64(_b64, 640)
    except Exception:
        _b64v = _b64
    try:
        _vbox = {}

        def _vis():
            try:
                # GEMINI_FIRST_V1: direct Gemini OpenAI endpoint (~5s) is now primary; Vast is fallback.
                # VISION_PROVIDER_FIRST_V1 (2026-10-21): Google provider (with key from env) is
                # pouzdan ~5s; direktni Gemini zna read-timeout 6s -> preskoci ga za screenshot.
                _vr0 = vision_ask("Kratko opisi sta je na ekranu (2-4 recenice, bosanski).", _b64v, skip_gemini=True)
                if _vr0 and _vr0.get("ok"):
                    _vbox["r"] = _vr0
                else:
                    _vr1 = _vision_vast("Kratko opisi sta je na ekranu (2-4 recenice, bosanski).", _b64v, timeout=10)
                    _vbox["r"] = _vr1 or _vr0 or {"ok": False, "err": "vision nedostupan"}
            except Exception as _e:
                _vbox["r"] = {"ok": False, "err": str(_e)[:120]}

        _vt = _th.Thread(target=_vis, daemon=True)
        _vt.start()
        # VISION_JOIN_40_V1 (2026-10-21, T2_sys P6): 20s was too tight (direct Gemini takes 6-15s,
        _vcap = min(60.0, _left)
        _vt.join(_vcap)
        if _vt.is_alive():
            _v = {"ok": False, "err": "vision timeout %.0fs" % _vcap}
        else:
            _v = _vbox.get("r") or {}
    except Exception:
        _v = {}
    _desc = _vision_text(_v) if isinstance(_v, dict) else ""
    log("SHOT_DESC_CAP_V1: node=%s img=%dKB small=%dKB vision_ok=%s dt=%.1fs err=%s"
        % (_node, len(_b64) * 3 // 4000, len(_b64v or "") * 3 // 4000, bool(_desc),
           time.time() - _t0, str((_v or {}).get("err") or "")[:100]))
    if _desc:
        _say = "**Ekran — %s**\n%s" % (_node, _desc.strip())
        if _fp:
            _say += "\n\n[FILE: %s]" % _fp
        return {"ok": True, "say": _say, "steps": 1, "fastpath": "shot_desc", "file": _fp or None,
                "trajectory": [{"tool": "hc", "args": {"host": _node, "cmd": "screenshot_b64"}, "ok": True},
                               {"tool": "vision", "args": {"path": _fp}, "ok": True}]}
    _verr = str(((_v or {}).get("err")) or "nepoznata greska")[:160]
    if _fp:
        return {"ok": True, "say": "**Screen — %s**\nScreenshot taken; description unavailable (%s).\n\n[FILE: %s]" % (_node, _verr, _fp),
                "steps": 1, "fastpath": "shot_desc", "file": _fp,
                "trajectory": [{"tool": "hc", "args": {"host": _node, "cmd": "screenshot_b64"}, "ok": True},
                               {"tool": "vision", "args": {"path": _fp}, "ok": False, "err": _verr}]}
    return {"ok": False, "err": "vision failed: %s" % _verr,
            "say": "Screenshot was taken%s, but vision analysis failed: %s." % (
                (" [FILE: %s]" % _fp) if _fp else "", _verr),
            "steps": 1, "fastpath": "shot_desc", "file": _fp or None,
            "trajectory": [{"tool": "hc", "args": {"host": _node, "cmd": "screenshot_b64"}, "ok": True},
                           {"tool": "vision", "args": {"path": _fp}, "ok": False, "err": _verr}]}


