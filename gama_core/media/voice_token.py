"""Extracted from gama_harness (_voice_token) into gama_core.media.voice_token; live harness context resolved at call time."""


def _voice_token(harness):
    h = harness
    os = h.os
    try:
        for _p in ("~/.gamacode/voice/token", "/etc/gamacode-voice/token"):
            if os.path.isfile(_p):
                return open(_p, encoding="utf-8").read().strip()
    except Exception:
        pass
    return ""

