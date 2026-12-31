"""Extracted from gama_harness (gama_describe_image_file); live harness context resolved at call time."""


def describe_image_file(harness, path, prompt="Opiši detaljno šta vidiš na slici."):
    """IMG_DESCRIBE_V1: best-of image description from disk (Gemini -> cluster_api -> local-vl).

    VISION_CACHE_V1 (2026-11-27): the description is cached by sha256 of the content (+prompt) for 1h.
    Previously the same image was analyzed again and again (20-100 s each time).
    """
    h = harness
    _VLM_DOWN = h._VLM_DOWN
    _bbox_to_desc = h._bbox_to_desc
    _re = h._re
    _shrink_b64 = h._shrink_b64
    _vision_gemini_openai = h._vision_gemini_openai
    _vision_local_vl = h._vision_local_vl
    _vision_text = h._vision_text
    _vision_vast = h._vision_vast
    json = h.json
    log = h.log
    os = h.os
    time = h.time
    vision_ask = h.vision_ask
    try:
        import base64 as _b
        import hashlib as _hl
        with open(path, "rb") as _f:
            _raw = _f.read()
        try:
            prompt = ("Opiši sliku kratko i konkretno, bez uvoda i bez razmišljanja:\n"
                      "1) oblici/predmeti (oblik, položaj lijevo/desno/gore/dolje),\n"
                      "2) BOJA svakog elementa,\n"
                      "3) tekst koji piše (prepiši TAČNO, bez izmišljanja),\n"
                      "4) pozadina. Najviše 120 riječi.")
            _ck = "/tmp/gama_vision_cache/%s.json" % _hl.sha256(_raw).hexdigest()[:32]
            if os.path.isfile(_ck) and (time.time() - os.path.getmtime(_ck)) < 3600:
                with open(_ck, encoding="utf-8") as _cf:
                    _cd = json.load(_cf)
                if _cd.get("text"):
                    log("VISION_CACHE_V1 hit %s" % os.path.basename(str(path))[:40])
                    return str(_cd.get("text")), str(_cd.get("via") or "cache")
        except Exception:
            _ck = None
        _b64_raw = _b.b64encode(_raw).decode("ascii")
        _b64 = _shrink_b64(_b64_raw)
        _cloud_first = str(os.environ.get("GAMA_VISION_CLOUD_FIRST", "")).strip().lower() in ("1", "true", "on", "yes")
        # GEMINI_VISION_FIRST_V2: Gemini OpenAI-compat is fast (~1s) and reliable when a key is
        # configured; try it before local VLM/vast so a dead local VLM does not stall image chat.
        _vg = _vision_gemini_openai(prompt, _b64)
        if _vg and _vision_text(_vg):
            _v = _vg
        elif _cloud_first:
            _v = {}
        else:
            # local_SHORT_PROMPT_V1: our CUA model is trained on short grounding prompts;
            # on an upscaled 2 MP image it started repeating "bbox_2d" and breaking.
            _v = _vision_local_vl(
                "Opiši sliku: koji oblici/predmeti, koje boje, koji tekst piše i gdje se nalaze.", _b64_raw,
                timeout=10) or {}
        try:
            _lt = str(_vision_text(_v) or "")
            if _lt and (_re.match(r"^\s*[\[{]", _lt) or ("bbox" in _lt) or len(_lt.strip()) < 40):
                _bd0 = _bbox_to_desc(_lt)
                if _bd0:
                    _via0 = str(_v.get("via") or "local-vl") + "+bbox"
                    try:
                        if _ck:
                            os.makedirs(os.path.dirname(_ck), exist_ok=True)
                            with open(_ck, "w", encoding="utf-8") as _cf:
                                json.dump({"text": _bd0, "via": _via0, "ts": time.time()}, _cf, ensure_ascii=False)
                    except Exception:
                        pass
                    log("BBOX_FAST_RETURN_V1 via=%s len=%d" % (_via0, len(_bd0)))
                    return _bd0, _via0
                _v = {}
        except Exception:
            pass
        if not (_v.get("ok") and _vision_text(_v)):
            try:
                _vlm_down = time.time() < float(_VLM_DOWN[0] or 0)
            except Exception:
                _vlm_down = False
            if not _cloud_first and not _vlm_down:
                _v = _vision_vast(prompt, _b64, timeout=20) or {}
        if not (_v.get("ok") and _vision_text(_v)):
            _v = vision_ask(prompt, _b64, skip_gemini=True) or {}
        _txt_v, _via_v = _vision_text(_v), (_v.get("via") if isinstance(_v, dict) else "")
        if isinstance(_v, dict) and _v.get("bbox"):
            _bd = _bbox_to_desc(_txt_v)
            if _bd:
                _via_v = str(_via_v or "local-vl") + "+bbox"
                _txt_v = _bd
        try:
            _tl = str(_txt_v or "").lower()
            _has_color = any(w in _tl for w in ("crven", "plav", "zelen", "žut", "zut", "bijel", "crn", "siv", "narandž", "ljubic"))
            if _txt_v and (not _has_color or len(_txt_v) < 80) and not str(_via_v or "").startswith("gemini"):
                log("VISION_QUALITY_RETRY_V1 colors=%s has=%d len=%d" % (_has_color, len(_txt_v), len(_txt_v)))
                _v2 = vision_ask(("Slika ukratko: koji oblici i predmeti, KOJE BOJE, i koji tekst piše? "
                                  "Prepiši tekst tačno. Bez uvoda."), _b64, skip_gemini=False)
                _t2 = _vision_text(_v2)
                if _t2 and len(_t2) > len(_txt_v or ""):
                    _txt_v, _via_v = _t2, (_v2.get("via") if isinstance(_v2, dict) else _via_v)
        except Exception:
            pass
        try:
            if _txt_v and _ck:
                os.makedirs(os.path.dirname(_ck), exist_ok=True)
                with open(_ck, "w", encoding="utf-8") as _cf:
                    json.dump({"text": _txt_v, "via": _via_v, "ts": time.time()}, _cf, ensure_ascii=False)
        except Exception:
            pass
        return _txt_v, _via_v
    except Exception:
        return "", ""


