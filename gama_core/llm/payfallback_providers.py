"""Extracted from gama_harness (_payfallback_providers) into gama_core.llm.payfallback_providers; live harness context resolved at call time."""


def _payfallback_providers(harness, provs, tries=2):
    """PAYFALLBACK_V1: alternative providers with a key when primary returns 402."""
    h = harness
    _provider_list = h._provider_list
    _resolve_provider_key = h._resolve_provider_key
    os = h.os
    try:
        _pf = [x.strip().lower() for x in str(os.environ.get("GAMA_PAYFALLBACK", "deepseek-pro,deepseek")).split(",") if x.strip()]
        _bases = {str(p.get("base") or "") for p in (provs or [])}
        _names = {str(p.get("name") or "") for p in (provs or [])}
        _out = []
        for _p in _provider_list("llm"):
            _nm = str(_p.get("name") or "").lower()
            if str(_p.get("name") or "") in _names or str(_p.get("base") or "") in _bases:
                continue
            if any(_nm.startswith(x) for x in _pf) and _resolve_provider_key(_p.get("key")):
                _out.append(_p)
        try:
            _out.sort(key=lambda _q: next((i for i, x in enumerate(_pf)
                                           if str(_q.get("name") or "").lower().startswith(x)), 999))
        except Exception:
            pass
        return _out[:int(tries)]
    except Exception:
        return []

