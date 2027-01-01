"""Extracted from gama_harness (_static_asset_path) into gama_core.runtime.static_asset_path; live harness context resolved at call time."""


def _static_asset_path(harness, name):
    """Resolve a PWA/static asset from the module dir or installed data-files."""
    h = harness
    _UI_DIR = h._UI_DIR
    os = h.os
    __file__ = h.__file__
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(here, str(name or "")),
        os.path.join(os.path.dirname(_UI_DIR), str(name or "")),
        os.path.join(_UI_DIR, str(name or "")),
    ]
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    return None

