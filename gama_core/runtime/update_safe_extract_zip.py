"""Extracted from gama_harness (_update_safe_extract_zip) into gama_core.runtime.update_safe_extract_zip; live harness context resolved at call time."""


def _update_safe_extract_zip(harness, zpath, dest):
    h = harness
    os = h.os
    import zipfile as _zf
    _root = os.path.realpath(dest)
    with _zf.ZipFile(zpath) as _z:
        for _info in _z.infolist():
            _nm = str(_info.filename or "")
            if _nm.startswith(("/", "\\")) or ".." in _nm.replace("\\", "/").split("/"):
                raise ValueError("unsafe zip path: %s" % _nm[:80])
            _target = os.path.realpath(os.path.join(dest, _nm))
            if not (_target == _root or _target.startswith(_root + os.sep)):
                raise ValueError("unsafe zip path: %s" % _nm[:80])
        _z.extractall(dest)

