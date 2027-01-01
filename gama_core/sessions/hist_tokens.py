"""Extracted from gama_harness (_hist_tokens) into gama_core.sessions.hist_tokens; live harness context resolved at call time."""


def _hist_tokens(harness, msgs):
    h = harness
    json = h.json
    try:
        _n = 0
        for _m in msgs:
            if not isinstance(_m, dict) or not _m.get("role"):
                continue
            _n += max(1, (len(str(_m.get("content") or "")) + 3) // 4)
            if _m.get("tool_calls"):
                try:
                    _n += (len(json.dumps(_m.get("tool_calls"), ensure_ascii=False)) + 3) // 4
                except Exception:
                    pass
        return _n
    except Exception:
        return 0

