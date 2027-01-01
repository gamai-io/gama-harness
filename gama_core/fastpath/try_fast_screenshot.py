"""Extracted from gama_harness (try_fast_screenshot) into gama_core.fastpath.try_fast_screenshot; live harness context resolved at call time."""


def try_fast_screenshot(harness, text):
    """FAST_SCREENSHOT_V1: 'screenshot <machine>' -> HC shot_fast -> file (without LLM)."""
    h = harness
    _SHOT_ASK_RE = h._SHOT_ASK_RE
    _SHOT_NODES = h._SHOT_NODES
    _SHOT_RE = h._SHOT_RE
    _folda = h._folda
    _re = h._re
    exec_tool = h.exec_tool
    os = h.os
    time = h.time
    try:
        _t = str(text or "")
        if not _SHOT_RE.search(_t):
            return None
        try:
            if _SHOT_ASK_RE.search(_t) and not _re.search(r"(samo\s+snim|samo\s+slik|bez\s+opisa)", _t, _re.I):
                return None
        except Exception:
            pass
        _low = _folda(_t.lower())
        _node = "workstation"
        for _n in _SHOT_NODES:
            if _folda(_n) in _low:
                _node = "kuca" if _n.startswith("ku") else ("workstation" if _n.startswith("dispe") else _n)
                break
        _r = exec_tool("hc", {"machine": _node, "cmd": "shot_fast"})
        _rd = _r if isinstance(_r, dict) else {}
        _o = _rd.get("out") if isinstance(_rd.get("out"), dict) else {}
        _b64 = (_o.get("jpg_b64") or _o.get("png_b64")
                or (_rd.get("jpg_b64") if isinstance(_rd.get("jpg_b64"), str) else "")
                or (_rd.get("png_b64") if isinstance(_rd.get("png_b64"), str) else ""))
        if not _b64:
            return {"ok": False, "say": "Screenshot failed on `%s`: %s" % (_node, str(_r)[:200]), "steps": 0, "fastpath": "screenshot"}
        import base64 as _b
        _dir = "/tmp"
        os.makedirs(_dir, exist_ok=True)
        _ext = "jpg" if (("jpg_b64" in _o and _o.get("jpg_b64")) or (isinstance(_rd.get("jpg_b64"), str) and _rd.get("jpg_b64"))) else "png"
        _fp = os.path.join(_dir, "%s_%s.%s" % (_node, time.strftime("%Y%m%d_%H%M%S"), _ext))
        open(_fp, "wb").write(_b.b64decode(_b64))
        _kb = round(os.path.getsize(_fp) / 1024.0, 1)
        return {"ok": True, "say": "**Screenshot \u2014 %s** (%s KB)\n\n[FILE: %s]" % (_node, _kb, _fp),
                "file": _fp, "download": "/download?path=" + _fp, "steps": 0, "fastpath": "screenshot"}  # SHOT_DL_V1
    except Exception:
        return None

