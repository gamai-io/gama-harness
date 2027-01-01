"""Extracted from gama_harness (_deep_b64) into gama_core.media.deep_b64; live harness context resolved at call time."""


def _deep_b64(harness, res):
    """Extract png_b64 from any nested structure (exec_tool hc returns {'text':'<json>'} or results.<node>.png_b64)."""
    h = harness
    _extract_b64 = h._extract_b64
    _re = h._re
    json = h.json
    v = _extract_b64(res) if isinstance(res, dict) else ""
    if v:
        return v
    s = ""
    if isinstance(res, dict):
        if isinstance(res.get("result"), dict):
            v = _extract_b64(res["result"])
            if v:
                return v
        s = str(res.get("text") or res.get("out") or res.get("result") or "")
        m = _re.search(r'"png_b64"\s*:\s*"([A-Za-z0-9+/=]{500,})"', s)
        if m:
            return m.group(1)
    try:
        d = json.loads(s) if s else {}
        for _n, _val in (d.get("results") or {}).items():
            if isinstance(_val, dict):
                v = _extract_b64(_val)
                if v:
                    return v
    except Exception:
        pass
    return ""

