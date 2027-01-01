"""Extracted from gama_harness (_stop_file) into gama_core.runtime.stop_file; live harness context resolved at call time."""


def _stop_file(harness, sid=None):
    """STOP_PER_SID_V1 / STOP_HASH_V1: per-sid marker named by hash (without sid sanitization)."""
    h = harness
    STOP_PATH = h.STOP_PATH
    WORKDIR = h.WORKDIR
    _stop_hash = h._stop_hash
    os = h.os
    if not sid:
        return STOP_PATH
    _h = _stop_hash(sid)
    if not _h:
        return STOP_PATH
    return os.path.join(WORKDIR, "stop_%s.txt" % _h)

