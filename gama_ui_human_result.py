"""Extracted from gama_harness (gama_ui_human_result); live harness context resolved at call time."""


def ui_human_result(harness, result):
    """HUMAN_RESULT_V1 (2026-11-16): tool_result to UI MUST NOT be raw JSON.
    Before: json.dumps(result) truncated at 600 -> user saw '{"ok": true, "path":...'
    and client JSON.parse could not parse the truncated string."""
    h = harness
    _UI_HUMAN_KEYS = h._UI_HUMAN_KEYS
    _ui_human_result = h._ui_human_result
    json = h.json
    try:
        if isinstance(result, str):
            return result
        if not isinstance(result, dict):
            return str(result or "")
        if result.get("ok") is False:
            _e = result.get("err") or result.get("error") or result.get("note") or result.get("reason") or "nepoznato"
            return "GRESKA: %s" % str(_e)[:400]
        _rc = result.get("rc")
        _pre = ("rc=%s  " % _rc) if isinstance(_rc, int) and _rc != 0 else ""
        for _k in _UI_HUMAN_KEYS:
            if _k not in result:
                continue
            _v = result.get(_k)
            if isinstance(_v, str):
                if _v.strip():
                    return _pre + _v
            elif isinstance(_v, (int, float, bool)):
                return _pre + ("%s=%s" % (_k, _v))
            elif isinstance(_v, dict):
                _h = _ui_human_result(_v)
                if _h:
                    return _pre + _h
            elif isinstance(_v, list):
                _it = []
                for _x in _v[:8]:
                    if isinstance(_x, dict):
                        _it.append(_ui_human_result(_x) or json.dumps(_x, ensure_ascii=False)[:90])
                    else:
                        _it.append(str(_x)[:90])
                if _it:
                    return _pre + "\n".join(_it)
        _ks = [k for k in result.keys() if k not in ("ok", "_gtl_receipt", "via", "cached", "ms", "node", "cwd")]
        _p2 = []
        for _k in _ks[:8]:
            _v = result.get(_k)
            if isinstance(_v, (str, int, float, bool)):
                _p2.append("%s=%s" % (_k, str(_v)[:80]))
        if _p2:
            return _pre + "  ".join(_p2)
        return _pre + json.dumps({k: result.get(k) for k in _ks[:6]}, ensure_ascii=False)[:400]
    except Exception:
        try:
            return str(result or "")[:400]
        except Exception:
            return ""


