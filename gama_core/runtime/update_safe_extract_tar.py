"""Extracted from gama_harness (_update_safe_extract_tar) into gama_core.runtime.update_safe_extract_tar; live harness context resolved at call time."""


def _update_safe_extract_tar(harness, tpath, dest):
    h = harness
    os = h.os
    import tarfile as _tf
    with _tf.open(tpath, "r:*") as _t:
        try:
            _t.extractall(dest, filter="data")
        except TypeError:
            _root = os.path.realpath(dest)
            for _m in _t.getmembers():
                _target = os.path.realpath(os.path.join(dest, _m.name))
                if not (_target == _root or _target.startswith(_root + os.sep)):
                    raise ValueError("unsafe tar path: %s" % str(_m.name)[:80])
            _t.extractall(dest)

