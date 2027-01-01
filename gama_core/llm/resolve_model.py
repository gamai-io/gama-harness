"""Extracted from gama_harness (resolve_model) into gama_core.llm.resolve_model; live harness context resolved at call time."""


def resolve_model(harness, mid):
    h = harness
    _models_map = h._models_map
    _resolve_provider_key = h._resolve_provider_key
    if not mid or "/" not in mid: return None
    prov,model=mid.split("/",1)
    pv=_models_map().get(prov)
    if not pv: return None
    return (pv["base"],_resolve_provider_key(pv["key"]),model)

