"""Extracted from gama_harness (_stub_unchanged) into gama_core.validation.stub_unchanged; live harness context resolved at call time."""


def _stub_unchanged(harness, path, sid=""):
    """True if the file is identical to the state at request start (unchanged stub)."""
    h = harness
    _STUB_BASE = h._STUB_BASE
    _sha256_file = h._sha256_file
    os = h.os
    try:
        _k = ("%s|%s" % (str(sid), os.path.realpath(str(path))))
        _h0 = _STUB_BASE.get(_k)
        if not _h0:
            return False
        if not os.path.isfile(str(path)):
            return False
        return _sha256_file(str(path)) == _h0
    except Exception:
        return False

