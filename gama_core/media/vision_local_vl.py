"""Extracted from gama_harness (gama_vision_local_vl); live harness context resolved at call time."""


def vision_local_vl(harness, prompt, b64, timeout=40, system=None):
    """local_VL_FIRST_V1: direct local-vl call with a plain-text system prompt (4-5s, local).

    VLM_DOWN_CACHE_V1 (2026-11-27): when the VLM endpoint is dead (e.g. 127.0.0.1:8102 no longer
    exists), don't wait 45 s per request — remember "dead" for 5 min and immediately go to the next source.
    """
    h = harness
    _VLM_DOWN = h._VLM_DOWN
    _reg_bbox = h._reg_bbox
    log = h.log
    os = h.os
    requests = h.requests
    time = h.time
    try:
        if requests is None or not b64:
            log("local_VL_SKIP_V1: requests=%s b64=%s" % (requests is not None, bool(b64)))
            return {}
        if time.time() < float(_VLM_DOWN[0] or 0):
            log("local_VL_SKIP_V1: down-cache aktivan (%ds)" % int(float(_VLM_DOWN[0]) - time.time()))
            return {}
        _url = str(os.environ.get("GAMA_VLM_URL") or "http://127.0.0.1:8102/v1/chat/completions")
        _m = str(os.environ.get("GAMA_VLM") or "local-vl")
        _raw = b64.split(",", 1)[1] if b64.startswith("data:") else b64
        _mime = "image/jpeg" if _raw.startswith("/9j/") else "image/png"
        _body = {"model": _m, "max_tokens": 220, "temperature": 0.2,
                 "messages": [{"role": "system", "content": system or (
                     "Ti si CUA vizuelni model. Vrati JSON listu elemenata: "
                     '{"bbox_2d": [x1,y1,x2,y2], "label": "<naziv>"} za svaki vidljivi element '
                     "(koordinate 0-1000). Bez teksta izvan JSON-a.")},
                              {"role": "user", "content": [
                                  {"type": "text", "text": prompt or "Opiši šta vidiš."},
                                  {"type": "image_url", "image_url": {"url": "data:%s;base64,%s" % (_mime, _raw)}}]}]}
        _t0 = time.time()
        try:
            _r = requests.post(_url, json=_body, timeout=min(float(timeout), 20.0))
        except Exception as _ve:
            try:  # mrtav endpoint -> 5 min pauza (ne trosi 45 s po slici)
                _VLM_DOWN[0] = time.time() + 300
                log("VLM_DOWN_CACHE_V1: %s nedostupan (%s) posle %.1fs -> preskacem 5 min"
                    % (_url[:48], str(_ve)[:80], time.time() - _t0))
            except Exception:
                pass
            return {}
        _j = _r.json() or {}
        _c = ((_j.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        _cs = str(_c).strip()
        try:
            log("local_VL_CALL_V1 status=%s len=%d ms=%d" % (
                getattr(_r, "status_code", "?"), len(_cs), int((time.time() - _t0) * 1000)))
        except Exception:
            pass
        if _reg_bbox(_cs):
            return {"ok": bool(_cs), "text": _cs, "via": "local-vl", "bbox": True,
                    "ms": int((time.time() - _t0) * 1000)}
        return {"ok": bool(_cs), "text": _cs, "via": "local-vl",
                "ms": int((time.time() - _t0) * 1000)}
    except Exception as _e:
        return {"ok": False, "err": str(_e)[:120], "via": "local-vl"}


