"""Extracted from gama_harness (gama_image_gen); live harness context resolved at call time."""


def image_gen(harness, prompt):
    """IMAGE_MOTOR_V1: real AI image via the engine (Vast :8000, ComfyUI/SDXL). IMG_LOCAL_FALLBACK_V1 at the end."""
    h = harness
    DATA_DIR = h.DATA_DIR
    _LAST_FILE = h._LAST_FILE
    _comfy_img = h._comfy_img
    _cur_multi = h._cur_multi
    _local_img = h._local_img
    _re = h._re
    os = h.os
    requests = h.requests
    if requests is None:
        return {"ok": False, "err": "requests is not installed"}
    p = str(prompt or "").strip()
    if not p:
        return {"ok": False, "err": "no description"}
    if _cur_multi():
        return _local_img(p)
    try:
        _c = _comfy_img(p)
        if _c.get("ok"):
            return _c
    except Exception:
        pass
    try:
        r = requests.post("http://127.0.0.1:8000/v1/chat/completions",
                          json={"model": "agent", "messages": [{"role": "user", "content": "generisi sliku: " + p}]},
                          timeout=8)
        txt = (((r.json() or {}).get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        m = _re.search(r'(out/\S+\.(?:png|jpg|jpeg|webp)|workspace/\S+\.(?:png|jpg|jpeg|webp))', txt)
        if not m:
            return _local_img(p)
        rel = m.group(1)
        img = None
        for _p in (rel, "workspace/" + rel.lstrip("/"), "workspace/out/" + os.path.basename(rel)):
            try:
                _r = requests.get("http://127.0.0.1:8000/download?path=" + _p, timeout=60)
                if _r.ok and _r.content and ("image" in (_r.headers.get("content-type") or "") or _r.content[:8].startswith(b"\x89PNG") or _r.content[:2]==b"\xff\xd8"):
                    img = _r; break
            except Exception:
                continue
        if img is None:
            return _local_img(p)
        d = os.path.join(DATA_DIR, "out"); os.makedirs(d, exist_ok=True)
        local = os.path.join(d, "img_" + os.path.basename(rel))
        open(local, "wb").write(img.content)
        _LAST_FILE[0] = local
        return {"ok": True, "file": local, "bytes": len(img.content),
                "file_marker": "[FILE: %s]" % local,
                "say": "Slika generisana.\n\n[FILE: %s]" % local,
                "download": "/download?path=" + local}
    except Exception as e:
        return _local_img(p)


