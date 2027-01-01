"""Extracted from gama_harness (_ct_write_manifest) into gama_core.storage.ct_write_manifest; live harness context resolved at call time."""


def _ct_write_manifest(harness, cid, man):
    h = harness
    _ct_base = h._ct_base
    json = h.json
    os = h.os
    try:
        _d = os.path.join(_ct_base(), cid)
        os.makedirs(_d, exist_ok=True)
        _p = os.path.join(_d, "manifest.json")
        _tmp = _p + ".tmp"
        with open(_tmp, "w", encoding="utf-8") as _f:
            json.dump(man, _f, ensure_ascii=False, indent=1)
        os.replace(_tmp, _p)
    except Exception:
        pass

