"""Extracted from gama_harness (_mfe_backup_dir) into gama_core.runtime.mfe_backup_dir; live harness context resolved at call time."""


def _mfe_backup_dir(harness, ts):
    h = harness
    _bak_dir_for = h._bak_dir_for
    os = h.os
    _b = _bak_dir_for(ts)
    if not _b:
        _b = os.path.join("/tmp", "gama_bak_%d" % os.getuid(), str(ts))
        try:
            os.makedirs(_b, exist_ok=True)
        except Exception:
            pass
    return _b

