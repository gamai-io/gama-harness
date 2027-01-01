"""Extracted from gama_harness (_ui_static) into gama_core.runtime.ui_static; live harness context resolved at call time."""


def _ui_static(harness, name):
    """Return (content_type, bytes) for a file from ./ui/ or None (traversal/denied/missing)."""
    h = harness
    _UI_DIR = h._UI_DIR
    _UI_MIME = h._UI_MIME
    os = h.os
    try:
        name = str(name or "").strip().lstrip("/")
        if not name or "\x00" in name:
            return None
        ext = os.path.splitext(name)[1].lower()
        if ext not in _UI_MIME:
            return None
        base = os.path.realpath(_UI_DIR)
        full = os.path.realpath(os.path.join(base, name))
        if full != base and not full.startswith(base + os.sep):
            return None
        if not os.path.isfile(full):
            return None
        with open(full, "rb") as f:
            data = f.read()
        return (_UI_MIME[ext], data)
    except Exception:
        return None

