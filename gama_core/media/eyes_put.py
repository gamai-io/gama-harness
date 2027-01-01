"""Extracted from gama_harness (_eyes_put) into gama_core.media.eyes_put; live harness context resolved at call time."""


def _eyes_put(harness, node, raw_bytes, meta=None):
    h = harness
    EYES_LATEST = h.EYES_LATEST
    EYES_LOCK = h.EYES_LOCK
    time = h.time
    node = str(node or "?").strip().lower()
    with EYES_LOCK:
        EYES_LATEST[node] = {"jpg": raw_bytes, "ts": time.time(),
                             "w": (meta or {}).get("w"), "h": (meta or {}).get("h"),
                             "bytes": len(raw_bytes or b""), "src": (meta or {}).get("src") or "push"}
        # EYES_EVICT_V1: izbaci cvorove starije od 5 min (sprijeci fantome tipa t4test)
        try:
            _now = time.time()
            for _k in [k for k, v in EYES_LATEST.items() if (_now - float(v.get("ts") or 0)) > 300]:
                EYES_LATEST.pop(_k, None)
        except Exception:
            pass

