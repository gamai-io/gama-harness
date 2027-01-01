"""Extracted from gama_harness (_update_sha256_file) into gama_core.runtime.update_sha256_file; live harness context resolved at call time."""


def _update_sha256_file(harness, path):
    h = harness
    import hashlib as _hl
    _h = _hl.sha256()
    with open(path, "rb") as _f:
        for _b in iter(lambda: _f.read(1024 * 128), b""):
            _h.update(_b)
    return _h.hexdigest().lower()

