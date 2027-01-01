"""Extracted from gama_harness (_ctx_txt) into gama_core.runtime.ctx_txt; live harness context resolved at call time."""


def _ctx_txt(harness, v):
    h = harness
    json = h.json
    if isinstance(v, str):
        return v
    try:
        if isinstance(v, list):
            _p = []
            for _x in v:
                if isinstance(_x, dict):
                    _p.append(str(_x.get("text") or _x.get("content") or ""))
                else:
                    _p.append(str(_x))
            return "\n".join(_p)
        return json.dumps(v, ensure_ascii=False)[:4000]
    except Exception:
        return str(v)

