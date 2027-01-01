"""Extracted from gama_harness (_voice_tts) into gama_core.media.voice_tts; live harness context resolved at call time."""


def _voice_tts(harness, text, voice=None, timeout=45):
    """VOICE_TTS_V1: gamacode-voice :8155 (edge neural, bs-BA) -> ogg/mp3 file."""
    h = harness
    DATA_DIR = h.DATA_DIR
    _voice_token = h._voice_token
    log = h.log
    os = h.os
    requests = h.requests
    time = h.time
    try:
        if requests is None:
            return {}
        _tok = _voice_token()
        _base = str(os.environ.get("GAMA_VOICE_URL") or "http://127.0.0.1:8155").rstrip("/")
        _body = {"text": str(text)[:1800]}
        if voice:
            _body["voice"] = voice
        _r = requests.post(_base + "/tts", json=_body, headers={"X-Token": _tok}, timeout=timeout)
        if _r.ok and _r.content:
            _ct = str(_r.headers.get("Content-Type") or "")
            _ext = ".ogg" if ("ogg" in _ct or _r.content[:4] == b"OggS") else ".mp3"
            _p = os.path.join(DATA_DIR, "out", "say_%d_%d%s" % (int(time.time() * 1000), os.getpid(), _ext))
            os.makedirs(os.path.dirname(_p), exist_ok=True)
            with open(_p, "wb") as _f:
                _f.write(_r.content)
            return {"ok": True, "path": _p, "file": _p, "bytes": len(_r.content), "via": "voice-service",
                    "file_marker": "[FILE: %s]" % _p,
                    "say": "Voice message.\n[FILE: %s]" % _p}
    except Exception as _e:
        try: log("VOICE_TTS_V1 skip: %s" % str(_e)[:120])
        except Exception: pass
    return {}

