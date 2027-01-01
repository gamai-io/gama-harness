"""Extracted from gama_harness (_fleet_thumb_path) into gama_core.integrations.fleet_thumb_path; live harness context resolved at call time."""


def _fleet_thumb_path(harness, node):
    """Sanitize the node name and return the realpath of the thumb in /tmp/gama_thumbs or None."""
    h = harness
    _FLEET_THUMB_DIR = h._FLEET_THUMB_DIR
    _FLEET_THUMB_RE = h._FLEET_THUMB_RE
    os = h.os
    n = str(node or "").strip().lower()
    if not n or not _FLEET_THUMB_RE.match(n):
        return None
    base = os.path.realpath(_FLEET_THUMB_DIR)
    for ext in ("png", "jpg"):
        p = os.path.join(base, n + "." + ext)
        rp = os.path.realpath(p)
        if (rp == base or rp.startswith(base + os.sep)) and os.path.isfile(rp):
            return rp
    return None

