"""Extracted from gama_harness (_ct_read_manifest) into gama_core.storage.ct_read_manifest; live harness context resolved at call time."""


def _ct_read_manifest(harness, cid):
    h = harness
    _CT_ID_RE = h._CT_ID_RE
    _ct_base = h._ct_base
    json = h.json
    os = h.os
    if not _CT_ID_RE.match(str(cid or "")):
        return None
    try:
        with open(os.path.join(_ct_base(), cid, "manifest.json"), "r", encoding="utf-8") as _f:
            _m = json.load(_f)
        return _m if isinstance(_m, dict) else None
    except Exception:
        return None

