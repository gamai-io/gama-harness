"""Extracted from gama_harness (_deepgram_stt) into gama_core.media.deepgram_stt; live harness context resolved at call time."""


def _deepgram_stt(harness, raw, lang="bs", ctype="audio/wav"):
    """DEEPGRAM_STT_V1 (2026-11-06): Deepgram Nova-3 grant ($200) as the first STT; None = fallback."""
    h = harness
    _env_key = h._env_key
    log = h.log
    os = h.os
    requests = h.requests
    try:
        if requests is None or not raw:
            return None
        if str(os.environ.get("GAMA_DEEPGRAM_STT", "1")).lower() in ("0", "false", "off", "no"):
            return None
        key = _env_key("DEEPGRAM_API_KEY")
        if not key:
            return None
        _lm = {"bs": "hr", "hr": "hr", "sr": "sr", "sl": "sl", "mk": "mk"}
        _lang = _lm.get(str(lang or "bs").lower(), str(lang or "multi"))
        _q = "model=nova-3&smart_format=true&punctuate=true&language=" + _lang
        r = requests.post("https://api.deepgram.com/v1/listen?" + _q,
                          headers={"Authorization": "Token " + key, "Content-Type": ctype or "audio/wav"},
                          data=raw, timeout=60)
        if not r.ok:
            try: log("DEEPGRAM_STT_V1 http %s" % r.status_code)
            except Exception: pass
            return None
        j = r.json() or {}
        alts = (((j.get("results") or {}).get("channels") or [{}])[0].get("alternatives") or [{}])
        txt = ((alts[0].get("transcript") or "").strip()) if alts else ""
        if txt:
            return {"ok": True, "text": txt, "via": "deepgram",
                    "confidence": alts[0].get("confidence")}
    except Exception as e:
        try: log("DEEPGRAM_STT_V1 skip: %s" % str(e)[:120])
        except Exception: pass
    return None

