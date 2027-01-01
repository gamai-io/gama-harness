"""Extracted from gama_harness (_voice_stt) into gama_core.media.voice_stt; live harness context resolved at call time."""


def _voice_stt(harness, path, timeout=45):
    """VOICE_STT_V1: gamacode-voice :8155 (lokalni faster-whisper) -> tekst."""
    h = harness
    _voice_token = h._voice_token
    log = h.log
    os = h.os
    requests = h.requests
    try:
        if requests is None or not path or not os.path.isfile(path):
            return {}
        _tok = _voice_token()
        _base = str(os.environ.get("GAMA_VOICE_URL") or "http://127.0.0.1:8155").rstrip("/")
        with open(path, "rb") as _f:
            _files = {"file": (os.path.basename(path), _f.read(), "application/octet-stream")}
        _r = requests.post(_base + "/stt", files=_files, headers={"X-Token": _tok}, timeout=timeout)
        if _r.ok:
            _j = _r.json() or {}
            if str(_j.get("text") or "").strip():
                return {"ok": True, "text": str(_j.get("text")).strip(), "via": "voice-service",
                        "ms": _j.get("ms")}
    except Exception as _e:
        try: log("VOICE_STT_V1 skip: %s" % str(_e)[:120])
        except Exception: pass
    return {}

