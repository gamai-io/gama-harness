"""Extracted from gama_harness (gama_transcribe); live harness context resolved at call time."""


def transcribe(harness, path=None, b64=None, lang="bs", quality=None):
    """STT_V1: audio -> tekst (Deepgram grant prvi, pa MCP media stt)."""
    h = harness
    CONFIG = h.CONFIG
    _deepgram_stt = h._deepgram_stt
    _fs_ok = h._fs_ok
    _voice_stt = h._voice_stt
    json = h.json
    os = h.os
    requests = h.requests
    if requests is None:
        return {"ok": False, "err": "requests is not installed"}
    import base64 as _b64
    data = b64 or ""
    if not data and path and os.path.exists(path) and _fs_ok(path):
        data = _b64.b64encode(open(path, "rb").read()).decode()
    if not data:
        return {"ok": False, "err": "daj path ili b64 audio"}
    if not quality:
        quality = str(os.environ.get("GAMA_STT_QUALITY") or "cloud")
    try:
        if str(quality).lower() in ("cloud", "accurate", "deepgram"):
            raise RuntimeError("cloud_quality_requested")
        _vp = path
        if not _vp:
            import tempfile as _tf
            _fd, _vp = _tf.mkstemp(suffix=".wav")
            with os.fdopen(_fd, "wb") as _af:
                _af.write(_b64.b64decode(data))
        _vs = _voice_stt(_vp, timeout=30)
        if _vs.get("ok") and str(_vs.get("text") or "").strip():
            return {"ok": True, "text": _vs["text"], "via": "voice-service", "lang": lang,
                    "ms": _vs.get("ms")}
    except Exception:
        pass
    try:
        _raw = _b64.b64decode(data)
    except Exception:
        _raw = b""
    if _raw:
        _ext = str(path or "").lower().rsplit(".", 1)[-1]
        _ct = {"wav": "audio/wav", "mp3": "audio/mpeg", "ogg": "audio/ogg",
               "opus": "audio/opus", "m4a": "audio/mp4", "mp4": "audio/mp4",
               "webm": "audio/webm", "flac": "audio/flac"}.get(_ext, "audio/wav")
        _dg = _deepgram_stt(_raw, lang, _ct)
        if _dg:
            return _dg
    try:
        r = requests.post("http://127.0.0.1:8079/call", json={"name": "media", "arguments": {"action": "stt", "params": {"file_b64": data, "lang": lang}}}, headers={"X-Token": str(os.environ.get("GAMA_HC_TOKEN") or CONFIG.get("hc_tok") or "")}, timeout=120)
        j = r.json() or {}
        res = j.get("result")
        if isinstance(res, str):
            try: res = json.loads(res)
            except Exception: res = {"text": res}
        txt = ""
        if isinstance(res, dict):
            txt = res.get("text") or (res.get("result") or {}).get("text") if isinstance(res.get("result"), dict) else res.get("text")
        return {"ok": bool(txt), "text": txt, "raw": str(res)[:200]}
    except Exception as e:
        return {"ok": False, "err": "stt: %s" % str(e)[:150]}


