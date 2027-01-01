"""Extracted from gama_harness (eyes_loop) into gama_core.runtime.eyes_loop; live harness context resolved at call time."""


def eyes_loop(harness):
    _h = harness
    CONFIG = _h.CONFIG
    EYES_CTX = _h.EYES_CTX
    _external_profile = _h._external_profile
    _extract_b64 = _h._extract_b64
    hc = _h.hc
    time = _h.time
    vision_ask = _h.vision_ask
    if _external_profile():
        return
    import hashlib
    last = None
    interval = int(CONFIG.get("eyes_interval", 12) or 12)
    while True:
        try:
            b64 = _extract_b64(hc("screenshot_b64", timeout=30))
            if b64:
                h = hashlib.md5(b64[:3000].encode("utf-8", "replace")).hexdigest()
                if h != last:
                    last = h
                    v = vision_ask("Ukratko (1 recenica) na bosanskom: sta je na ekranu?", b64)
                    if v.get("ok"):
                        txt = (v.get("message") or {}).get("content") or ""
                        if txt:
                            open(EYES_CTX, "w", encoding="utf-8").write(txt.strip()[:400])
        except Exception:
            pass
        time.sleep(interval)

