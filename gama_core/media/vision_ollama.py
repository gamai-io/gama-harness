"""Extracted from gama_harness (_vision_ollama) into gama_core.media.vision_ollama; live harness context resolved at call time."""


def _vision_ollama(harness, prompt, b64, model=None, timeout=90):
    """VISION_OLLAMA_V1: local VL model (qwen2.5vl:3b) as a description when local-vl returns OCR/JSON."""
    h = harness
    log = h.log
    os = h.os
    requests = h.requests
    try:
        if requests is None:
            return None
        raw = b64.split(",", 1)[-1]
        mdl = str(model or os.environ.get("GAMA_VISION_OLLAMA_MODEL") or "qwen2.5vl:3b")
        r = requests.post("http://127.0.0.1:11434/api/generate",
                          json={"model": mdl, "prompt": prompt, "images": [raw], "stream": False,
                                "options": {"temperature": 0.2}},
                          timeout=timeout)
        if not r.ok:
            return None
        txt = str((r.json() or {}).get("response") or "").strip()
        if not txt:
            return None
        return {"ok": True, "message": {"content": txt}, "via": "ollama-%s" % mdl}
    except Exception as e:
        try:
            log("VISION_OLLAMA_V1 skip: %s" % str(e)[:120])
        except Exception:
            pass
        return None

