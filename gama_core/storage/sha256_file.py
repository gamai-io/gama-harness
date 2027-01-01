"""Extracted from gama_harness (_sha256_file) into gama_core.storage.sha256_file; live harness context resolved at call time."""


def _sha256_file(harness, path):
    h = harness
    try:
        import hashlib as _hl
        _h = _hl.sha256()
        with open(str(path), "rb") as _f:
            for _ch in iter(lambda: _f.read(1024 * 1024), b""):
                _h.update(_ch)
        return _h.hexdigest()
    except Exception:
        return None

