"""Extracted from gama_harness (try_fast_vision_local) into gama_core.fastpath.try_fast_vision_local; live harness context resolved at call time."""


def try_fast_vision_local(harness, text):
    """VISION_FAST_V1 (20.10.2026): 'read/what does the image say <path>' -> native vision (no agent)."""
    h = harness
    _re = h._re
    exec_tool = h.exec_tool
    log = h.log
    os = h.os
    try:
        _t = str(text or "")
        _m = _re.search(r"(/[\w./\-]+\.(?:png|jpe?g|webp|gif|bmp))", _t, _re.I)
        if not _m:
            return None
        _p = _m.group(1)
        if not os.path.exists(_p):
            return None
        if not _re.search(r"\b(procitaj|pro\u010ditaj|tekst|pise|pi\u0161e|opisi|sta je|\u0161ta je|vidi|slik)", _t, _re.I):
            return None
        _r = exec_tool("vision", {"path": _p, "prompt": "Read ALL visible text from the image and transcribe it accurately. Briefly describe the context."})
        if isinstance(_r, dict) and _r.get("ok"):
            return {"ok": True, "say": str(_r.get("description") or _r.get("text") or "").strip(), "steps": 1, "fastpath": "vision"}
        return None
    except Exception as _ve:
        log("try_fast_vision_local greska: %s" % str(_ve)[:120])
        return None

