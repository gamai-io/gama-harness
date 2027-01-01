"""Extracted from gama_harness (_provider_list) into gama_core.llm.provider_list; live harness context resolved at call time."""


def _provider_list(harness, kind):
    h = harness
    CONFIG = h.CONFIG
    PROVIDERS = h.PROVIDERS
    _PAY_NEED = h._PAY_NEED
    _prov_off = h._prov_off
    time = h.time
    if kind == "llm" and PROVIDERS:
        _on = [p for p in PROVIDERS if not _prov_off(p)]
        try:  # PAY_SWITCH_V1: primarni 402 -> deepseek (direct) prvi
            if (time.time() - float(_PAY_NEED.get("ts") or 0)) < 3600:
                _alt = [p for p in _on if str(p.get("name") or "").lower().startswith("deepseek")]
                if _alt:
                    _on = _alt + [p for p in _on if p not in _alt]
        except Exception:
            pass
        return _on or PROVIDERS
    lst = CONFIG.get(kind)
    if isinstance(lst, list) and lst:
        return lst
    if kind == "llm":
        return [{"base": CONFIG.get("llm_base"), "key": CONFIG.get("llm_key"), "model": CONFIG.get("model")}]
    return [{"base": CONFIG.get("vision_base") or CONFIG.get("llm_base"),
             "key": CONFIG.get("vision_key"), "model": CONFIG.get("vision_model")}]

