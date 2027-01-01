"""Extracted from gama_harness (_select_tools_progressive) into gama_core.agent.select_tools_progressive; live harness context resolved at call time."""


def _select_tools_progressive(harness, text, tools):
    """PROGRESSIVE_TOOLS_V2: return the selection for the chosen level or None (old behavior)."""
    h = harness
    _get_cur_decision = h._get_cur_decision
    _progressive_enabled = h._progressive_enabled
    _progressive_level = h._progressive_level
    _progressive_tools_for = h._progressive_tools_for
    log = h.log
    os = h.os
    try:
        if not _progressive_enabled():
            return None
        _env = _get_cur_decision()
        _lvl = _progressive_level(_env)
        if _lvl is None:
            return None
        _sel = _progressive_tools_for(text, tools, _lvl)
        if not _sel:
            return None
        # TSCG_LITE_V1 (2026-11-14): kompaktne seme za nivo 0/1 (pune ostaju na nivou 2).
        try:
            if str(os.environ.get("GAMA_TSCG_LITE", "1")).strip().lower() not in ("0", "false", "off", "no"):
                import gama_token_budget as _TB
                _sel = _TB.slim_schemas(_sel, 1 if _lvl >= 2 else _lvl)
        except Exception:
            pass
        log("PROGRESSIVE_TOOLS_V2: nivo=%d alata=%d (od %d) tier=%s conf=%s tscg=%s" % (
            _lvl, len(_sel), len(list(tools or [])), str(_env.get("tier") or ""),
            str(_env.get("confidence")), "on" if _lvl < 2 else "full"))
        return _sel
    except Exception as _e:
        try:
            log("PROGRESSIVE_TOOLS_V2 skip: %s" % str(_e)[:120], "warn")
        except Exception:
            pass
        return None

