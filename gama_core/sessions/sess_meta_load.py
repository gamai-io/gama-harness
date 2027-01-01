"""Extracted from gama_harness (_sess_meta_load) into gama_core.sessions.sess_meta_load; live harness context resolved at call time."""


def _sess_meta_load(harness):
    h = harness
    SESS_META = h.SESS_META
    SESS_META_FILE = h.SESS_META_FILE
    json = h.json
    os = h.os
    try:
        if os.path.exists(SESS_META_FILE):
            SESS_META.update(json.load(open(SESS_META_FILE, encoding="utf-8")) or {})
    except Exception:
        pass

