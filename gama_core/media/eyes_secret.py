"""Extracted from gama_harness (_eyes_secret) into gama_core.media.eyes_secret; live harness context resolved at call time."""


def _eyes_secret(harness):
    h = harness
    CONFIG = h.CONFIG
    _EYES_EPHEMERAL_SECRET = h._EYES_EPHEMERAL_SECRET
    os = h.os
    try:
        _s = str(os.environ.get("GAMA_EYES_SECRET") or CONFIG.get("token") or "")
        return _s.encode("utf-8") if _s else _EYES_EPHEMERAL_SECRET
    except Exception:
        return _EYES_EPHEMERAL_SECRET

