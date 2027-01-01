"""Extracted from gama_harness (_bak_dir_for) into gama_core.storage.bak_dir_for; live harness context resolved at call time."""


def _bak_dir_for(harness, ts):
    """BAK_DIR_FALLBACK_V1 (2026-11-28): backup folder, but NEVER fails.
    On remote1, /tmp/bak belongs to root, and the tool may run as another
    user -> makedirs threw PermissionError and the caller SKIPPED the change
    (the fastpath refactor returned None, test 19/22). Order: /tmp/bak ->
    /tmp/gama_bak_<uid> -> mkdtemp; if all fail return "" (backup is skipped, the change proceeds)."""
    h = harness
    os = h.os
    _cands = [os.path.join("/tmp", "bak", str(ts)),
              os.path.join("/tmp", "gama_bak_%d" % os.getuid(), str(ts))]
    for _b in _cands:
        try:
            os.makedirs(_b, exist_ok=True)
            if os.access(_b, os.W_OK):
                return _b
        except Exception:
            continue
    try:
        import tempfile as _tf
        return _tf.mkdtemp(prefix="gama_bak_")
    except Exception:
        return ""

