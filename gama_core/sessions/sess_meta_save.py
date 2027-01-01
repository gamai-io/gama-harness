"""Extracted from gama_harness (_sess_meta_save) into gama_core.sessions.sess_meta_save; live harness context resolved at call time."""


def _sess_meta_save(harness):
    h = harness
    SESSIONS_LOCK = h.SESSIONS_LOCK
    SESS_META = h.SESS_META
    SESS_META_FILE = h.SESS_META_FILE
    _SESS_IO_LOCK = h._SESS_IO_LOCK
    json = h.json
    os = h.os
    threading = h.threading
    try:
        with _SESS_IO_LOCK:
            tmp = "%s.tmp.%d.%d" % (SESS_META_FILE, os.getpid(), threading.get_ident())
            with SESSIONS_LOCK:
                _snap = dict(SESS_META)  # SESS_META_SNAP_V1: iteracija/dump nad kopijom
            with open(tmp, "w", encoding="utf-8") as _f:
                json.dump(_snap, _f, ensure_ascii=False)
            os.replace(tmp, SESS_META_FILE)
    except Exception:
        pass

