"""Extracted from gama_harness (_p2_wall_budget) into gama_core.runtime.p2_wall_budget; live harness context resolved at call time."""


def _p2_wall_budget(harness, sid=""):
    """P2_WALL_BENCH_V1: measurement session has the same 600s limit as SWE runner; chat stays 120s."""
    h = harness
    _HARBOR_BRIDGE_BY_SID = h._HARBOR_BRIDGE_BY_SID
    _HARBOR_BRIDGE_V = h._HARBOR_BRIDGE_V
    os = h.os
    _e = str(os.environ.get("GAMA_P2_WALL_S") or "").strip()
    if _e:
        try:
            return float(_e)
        except Exception:
            pass
    if str(sid or "").startswith(("swe-", "swebench-")):
        return 600.0
    try:
        if str(_HARBOR_BRIDGE_V.get() or "").strip() or str(_HARBOR_BRIDGE_BY_SID.get(str(sid or ""), "") or "").strip():
            # HARBOR_P2_WALL_MARGIN_V1: Harbor request timeout is 840s; P2 wall must be
            return float(os.environ.get("GAMA_HARBOR_P2_WALL_S", "780"))
    except Exception:
        pass
    _ec = str(os.environ.get("GAMA_P2_WALL_CHAT_S") or "").strip()
    if _ec:
        try:
            return float(_ec)
        except Exception:
            pass
    try:
        return float(os.environ.get("GAMA_CHAT_TIMEOUT", "3600") or 3600)
    except Exception:
        return 3600.0

