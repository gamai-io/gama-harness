"""Extracted from gama_harness (_drop_summary_msgs) into gama_core.llm.drop_summary_msgs; live harness context resolved at call time."""


def _drop_summary_msgs(harness, messages):
    """SUMMARY_CLEANUP_V1 (lesson #2): while the deliverable is missing, old 'continue/summary' instructions
    must disappear from history — otherwise they override the new instruction ('call a tool')."""
    h = harness
    _re = h._re
    try:
        _n = 0
        _keep = []
        for _m in messages:
            if not isinstance(_m, dict):
                _keep.append(_m)
                continue
            _c = str(_m.get("content") or "")
            _role = str(_m.get("role") or "")
            _is_sum = (_role == "assistant" and len(_c) < 600 and not _m.get("tool_calls")
                       and _re.search(r"(?i)(nastavi|nisam zavr[sš]io|max koraka|reci `?nastavi`?|"
                                      r"nema rezultata|prekidam)", _c))
            _is_stale_sys = (_role == "system" and _re.search(r"(?i)(ne pozivaj nove alate|vrati kona[cč]an odgovor|"
                                                              r"sa[zž]mi|summary)", _c) and len(_c) < 400)
            if _is_sum or _is_stale_sys:
                _n += 1
                continue
            _keep.append(_m)
        if _n:
            messages[:] = _keep
        return _n
    except Exception:
        return 0

