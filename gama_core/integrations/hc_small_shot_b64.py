"""Extracted from gama_harness (_hc_small_shot_b64) into gama_core.integrations.hc_small_shot_b64; live harness context resolved at call time."""


def _hc_small_shot_b64(harness, node, w=1280, q=70, timeout=30):
    """HC_SHOT_SMALL_V1: small JPEG from the node (shot_scaled) or local region, for vision/see."""
    h = harness
    _extract_b64 = h._extract_b64
    _is_local_target = h._is_local_target
    fleet_hc = h.fleet_hc
    hc = h.hc
    try:
        if _is_local_target(node):
            _h = max(240, int(w * 0.5625))
            for _c in ("shot_region 0 0 %d %d" % (int(w), _h), "screenshot_b64"):
                try:
                    _r = hc(_c, timeout=timeout)
                except Exception:
                    _r = {}
                _b = _extract_b64(_r)
                if _b:
                    return _b
            return ""
        for _c in ("shot_scaled %d %d" % (int(w), int(q)), "shot_fast", "screenshot_b64"):
            try:
                _r = fleet_hc(node, _c, timeout=timeout)
            except Exception:
                _r = {}
            _o = _r.get("out") if isinstance(_r, dict) else None
            _b = _extract_b64(_o or {}) or _extract_b64(_r or {})
            if _b:
                return _b
    except Exception:
        return ""
    return ""

