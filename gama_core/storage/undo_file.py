"""Extracted from gama_harness (_undo_file) into gama_core.storage.undo_file; live harness context resolved at call time."""


def _undo_file(harness, sid):
    h = harness
    os = h.os
    _safe = __import__("hashlib").sha256(str(sid or "default").encode("utf-8", "replace")).hexdigest()[:24]
    _d = "/tmp/gama_undo"
    try:
        os.makedirs(_d, mode=0o700, exist_ok=True)
        os.chmod(_d, 0o700)
    except Exception:
        pass
    _fp = os.path.join(_d, _safe + ".json")
    try:
        if os.path.islink(_fp):
            os.unlink(_fp)
    except Exception:
        pass
    return _fp

