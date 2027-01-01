"""Extracted from gama_harness (_capability_guard) into gama_core.security.capability_guard; live harness context resolved at call time."""


def _capability_guard(harness, say, text):
    h = harness
    _DENY_RE = h._DENY_RE
    _SHOT_RE = h._SHOT_RE
    _external_profile = h._external_profile
    _re = h._re
    exec_tool = h.exec_tool
    try_fast_screenshot = h.try_fast_screenshot
    try:
        _s = str(say or "")
        _t = str(text or "")
        if _external_profile():
            return say  # PUBLIC_LLM_ONLY_V1: no internal HC/fleet appendages in public chat
        if not _s or not _DENY_RE.search(_s):
            return say
        if _SHOT_RE.search(_t) or _re.search(r"skrin|ekran|slik", _t, _re.I):
            _r = try_fast_screenshot(_t if _SHOT_RE.search(_t) else ("skrinshot " + _t))
            if isinstance(_r, dict) and _r.get("ok"):
                return str(_r.get("say") or "") + "\n\n(Imam pristup ekranu preko HC remote.)"
        if _re.search(r"\b(slik|gif|foto|crte|generi[sš]i\s+slik)", _t, _re.I):
            _r = exec_tool("image", {"prompt": _t[:300]})
            if isinstance(_r, dict) and _r.get("ok") and _r.get("say"):
                return str(_r.get("say"))
        return _s + "\n\n(Ispravka: imam pristup ekranu, remote, fajlovima i slanju — reci sta tacno treba.)"
    except Exception:
        return say

