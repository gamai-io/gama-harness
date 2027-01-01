"""Extracted from gama_harness (_ct_base) into gama_core.storage.ct_base; live harness context resolved at call time."""


def _ct_base(harness):
    h = harness
    CHANGES_DIR = h.CHANGES_DIR
    os = h.os
    try:
        os.makedirs(CHANGES_DIR, exist_ok=True)
        os.makedirs(os.path.join(CHANGES_DIR, "rewind"), exist_ok=True)
    except Exception:
        pass
    return CHANGES_DIR

