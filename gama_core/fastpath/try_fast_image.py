"""Extracted from gama_harness (try_fast_image) into gama_core.fastpath.try_fast_image; live harness context resolved at call time."""


def try_fast_image(harness, text):
    """IMG_FASTPATH_V1: 'generate/make image X' -> ComfyUI GPU (short) or local, WITHOUT an LLM loop."""
    h = harness
    _comfy_img = h._comfy_img
    _fastpath_off = h._fastpath_off
    _folda = h._folda
    _local_img = h._local_img
    _re = h._re
    if _fastpath_off():
        return None
    t = _folda(str(text or "").lower())
    m = _re.search(r'(?:generi[sš]i|napravi|naslikaj|kreiraj|izradi|draw|render)\s+(?:mi\s+)?(?:ai\s+)?slik[au]\b\s*[:\-]?\s*(.+)', t)
    if not m:
        return None
    prompt = (m.group(1) or "").strip(" .:,")
    if len(prompt) < 2:
        return None
    try:
        r = _comfy_img(prompt)
        if not (isinstance(r, dict) and r.get("ok")):
            r = _local_img(prompt)
    except Exception:
        r = _local_img(prompt)
    if not (isinstance(r, dict) and r.get("ok")):
        return None
    return {"ok": True, "steps": 1, "fastpath": "image", "engine": "image",
            "say": r.get("say"), "file": r.get("file"), "download": r.get("download"),
            "via": r.get("via") or ("local" if r.get("local") else "ai"),
            "trajectory": [{"tool": "image", "args": {"prompt": prompt}, "ok": True}]}

