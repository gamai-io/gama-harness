"""Extracted from gama_harness (_provider_clear_cooldown) into gama_core.llm.provider_clear_cooldown; live harness context resolved at call time."""


def _provider_clear_cooldown(harness, name="", base=""):
    h = harness
    DEAD_UNTIL = h.DEAD_UNTIL
    _LAST_LLM_ERR = h._LAST_LLM_ERR
    try:
        _nm = str(name or "").strip()
        _bs = str(base or "").strip().rstrip("/")[:40]
        for _k in list(DEAD_UNTIL.keys()):
            if (_nm and str(_k).startswith(_nm + "|")) or (_bs and _bs in str(_k)):
                DEAD_UNTIL.pop(_k, None)
        try:
            _LAST_LLM_ERR["ts"] = 0.0
            _LAST_LLM_ERR["msg"] = ""
        except Exception:
            pass
    except Exception:
        pass

