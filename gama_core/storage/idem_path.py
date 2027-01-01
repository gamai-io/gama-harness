"""Extracted from gama_harness (_idem_path) into gama_core.storage.idem_path; live harness context resolved at call time."""


def _idem_path(harness, sid):
    h = harness
    _IDEM_DIR = h._IDEM_DIR
    os = h.os
    _h = __import__("hashlib").sha256(("idem|" + str(sid or "")).encode("utf-8", "replace")).hexdigest()[:24]
    try:
        os.makedirs(_IDEM_DIR, mode=0o700, exist_ok=True)
    except Exception:
        return ""
    return os.path.join(_IDEM_DIR, _h + ".json")

