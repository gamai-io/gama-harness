"""Extracted from gama_harness (_vision_gemini_openai) into gama_core.media.vision_gemini_openai; live harness context resolved at call time."""


def _vision_gemini_openai(harness, prompt, b64):
    """GEMINI_OPENAI_VISION_V2: direct Gemini OpenAI-compatible vision call (short timeout,
    model fallback). Returns {} when no key or unavailable."""
    h = harness
    CONFIG = h.CONFIG
    _vision_text = h._vision_text
    log = h.log
    os = h.os
    requests = h.requests
    time = h.time
    try:
        if requests is None or not b64:
            return {}
        _gk = str(os.environ.get("GEMINI_API_KEY") or CONFIG.get("gemini_key") or "")
        if not _gk:
            return {}
        _raw = b64.split(",", 1)[1] if "," in b64 else b64
        _mime = "image/jpeg" if _raw.startswith("/9j/") else "image/png"
        _gto = float(os.environ.get("GAMA_VISION_GEMINI_TIMEOUT", "8") or 8)
        _cands = []
        for _gm in (os.environ.get("GAMA_VISION_GEMINI_MODEL", "gemini-flash-latest"),
                    "gemini-3-flash-preview"):
            if _gm and _gm not in _cands:
                _cands.append(_gm)
        _t0 = time.time()
        for _gmodel in _cands:
            try:
                _p = {"model": _gmodel, "messages": [{"role": "user", "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": "data:%s;base64,%s" % (_mime, _raw)}}]}],
                    "max_tokens": 500, "temperature": 0.2}
                _gr = requests.post("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                                    json=_p, headers={"Authorization": "Bearer " + _gk,
                                                      "Content-Type": "application/json"}, timeout=_gto)
                try:
                    _j = _gr.json()
                except Exception:
                    _j = {}
                _txt = _vision_text(_j)
                if _txt:
                    return {"ok": True, "message": {"content": _txt}, "via": "gemini-openai-%s" % _gmodel,
                            "ms": int((time.time() - _t0) * 1000)}
            except Exception as _ge:
                log("GEMINI_DIRECT_VISION_V1 fallback model=%s: %s" % (_gmodel, str(_ge)[:100]))
    except Exception as _ge2:
        log("GEMINI_DIRECT_VISION_V1 greska: %s" % str(_ge2)[:100])
    return {}

