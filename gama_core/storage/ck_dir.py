"""Extracted from gama_harness (_ck_dir) into gama_core.storage.ck_dir; live harness context resolved at call time."""


def _ck_dir(harness):
    h = harness
    _CK_DIR = h._CK_DIR
    os = h.os
    _d = _CK_DIR
    try:
        os.makedirs(_d, mode=0o700, exist_ok=True)
        os.chmod(_d, 0o700)
        return _d
    except Exception:
        try:
            _t = "/tmp/gama_checkpoints"
            os.makedirs(_t, mode=0o700, exist_ok=True)
            return _t
        except Exception:
            return "/tmp"

