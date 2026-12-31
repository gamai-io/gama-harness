"""Extracted from gama_harness (gama_vision_ask); live harness context resolved at call time."""


def vision_ask(harness, prompt, b64, skip_gemini=False):
    h = harness
    CONFIG = h.CONFIG
    _provider_list = h._provider_list
    _resolve_provider_key = h._resolve_provider_key
    _vision_gemini_openai = h._vision_gemini_openai
    _vision_text = h._vision_text
    log = h.log
    os = h.os
    requests = h.requests
    time = h.time
    if not b64:
        return {"ok": False, "err": "no image"}
    if requests is None:
        return {"ok": False, "err": "requests is not installed"}
    data_url = b64 if b64.startswith("data:") else ("data:image/png;base64," + b64)
    if not skip_gemini:
        _vg = _vision_gemini_openai(prompt, b64)
        if _vg:
            return _vg
    # NEPOUZDAN ZA KOORDINATE (2/2 promasaja na sintetici: vratio 1165,574 i 1280,720 za GT 640,340).
    import re as _re_v
    _avm = str(os.environ.get("GAMA_VISION_cluster_api", "desc")).lower()
    _coordish = bool(_re_v.search(r"(klikni|\bklik\b|koordinat|centar|center|ground|\{)", str(prompt).lower()))
    _cluster_api_tried = [False]

    def _cluster_api_vision():
        if _avm in ("0", "false", "no", "off") or _cluster_api_tried[0]:
            return None
        _cluster_api_tried[0] = True
        try:
            import gama_cluster_api as _AITv
            if not _AITv.available():
                return None
            _raw2 = b64.split(",", 1)[1] if "," in b64 else b64
            _vm = os.environ.get("GAMA_VISION_cluster_api_MODEL", "Qwen/Qwen3.8-27B")
            _vt = float(os.environ.get("GAMA_VISION_cluster_api_TIMEOUT", "60") or 60)
            _t0a = time.time()
            _va = _AITv.chat_image(prompt, _raw2, model=_vm,
                                   max_tokens=int(os.environ.get("GAMA_VISION_MAX_TOKENS", "1400")),
                                   timeout=_vt)
            if _va:
                return {"ok": True, "message": {"content": _va}, "via": "cluster_api-%s" % _vm,
                        "ms": int((time.time() - _t0a) * 1000)}
        except Exception as _ae:
            log("VISION_cluster_api_V1 fallback: %s" % str(_ae)[:120])
        return None

    if not (_avm == "desc" and _coordish):
        _ra = _cluster_api_vision()
        if _ra:
            return _ra
    msgs = [{"role": "user", "content": [
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": data_url}}]}]
    last = None
    # VISION_FAST_FAIL_V1 (2026-10-21): ukupni rok 16s; po provajderu max 8s (mrtav qwen3-vl
    _vdead = time.time() + min(16.0, max(8.0, float(os.environ.get("GAMA_VISION_TIMEOUT", "20") or 20)))
    for p in _provider_list("vision"):
        if time.time() > _vdead:
            last = (last or "") + " | vision ukupni rok istekao"
            break
        base = str(p.get("base") or "").rstrip("/")
        vkey = _resolve_provider_key(p.get("key"))
        if not vkey and "generativelanguage.googleapis.com" in base:
            vkey = str(os.environ.get("GEMINI_API_KEY") or CONFIG.get("gemini_key") or "")
        if not base:
            continue
        headers = {"Content-Type": "application/json"}
        if vkey:
            headers["Authorization"] = "Bearer " + vkey
        body = {"model": p.get("model") or "gemini-3.8-flash", "messages": msgs,
                "temperature": 0.2, "max_tokens": 1024}
        try:
            # VISION_TIMEOUT_CAP_V1 (2026-10-21): vision ne smije visiti 120s (T_sys #9); default 20s.
            _vto = min(8.0, float(os.environ.get("GAMA_VISION_TIMEOUT", "20") or 20))
            _to_left = max(3.0, _vdead - time.time())
            r = requests.post(base + "/chat/completions", json=body, headers=headers,
                              timeout=min(_vto, _to_left))
            r.raise_for_status()
            _j = r.json()
            _txt = _vision_text(_j)
            if not _txt:
                last = "prazan odgovor (%s)" % p.get("model")
                continue
            return {"ok": True, "message": {"content": _txt}, "via": p.get("model")}
        except Exception as e:
            last = "%s: %s" % (p.get("model"), str(e)[:120])
    return {"ok": False, "err": "vision error: %s" % last}


