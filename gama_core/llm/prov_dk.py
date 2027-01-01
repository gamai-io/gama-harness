"""Extracted from gama_harness (_prov_dk) into gama_core.llm.prov_dk; live harness context resolved at call time."""


def _prov_dk(harness, p, model=None):
    """COOLDOWN_KEY_V2: provider+base+model+key-hash (never stores raw key)."""
    h = harness
    _prov_key_hash = h._prov_key_hash
    p = p or {}
    _name = str(p.get("name") or "")
    _base = str(p.get("base") or "")[:40]
    _model = str(model if model is not None else (p.get("model") or ""))[:60]
    return "%s|%s|%s|%s" % (_name, _base, _model, _prov_key_hash(p))

