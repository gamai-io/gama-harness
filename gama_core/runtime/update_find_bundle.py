"""Extracted from gama_harness (_update_find_bundle) into gama_core.runtime.update_find_bundle; live harness context resolved at call time."""


def _update_find_bundle(harness, extract_dir):
    h = harness
    os = h.os
    try:
        for _dp, _dn, _fn in os.walk(extract_dir):
            _low = {x.lower() for x in _fn}
            if "version" in _low and ("gamacode.exe" in _low or "gamacode" in _low):
                return _dp
        for _dp, _dn, _fn in os.walk(extract_dir):
            if "version" in {x.lower() for x in _fn}:
                return _dp
    except Exception:
        pass
    return ""

