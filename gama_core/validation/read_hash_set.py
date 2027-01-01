"""Extracted from gama_harness (_read_hash_set) into gama_core.validation.read_hash_set; live harness context resolved at call time."""


def _read_hash_set(harness, sid, path):
    h = harness
    _READ_HASH = h._READ_HASH
    _READ_HASH_LOCK = h._READ_HASH_LOCK
    _fh = h._fh
    os = h.os
    try:
        with _READ_HASH_LOCK:
            _READ_HASH[(str(sid or ""), os.path.abspath(str(path)))] = _fh(path)[:32]
            if len(_READ_HASH) > 2000:
                for _k in list(_READ_HASH)[:500]:
                    _READ_HASH.pop(_k, None)
    except Exception:
        pass

