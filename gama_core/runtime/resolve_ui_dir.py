"""Extracted from gama_harness (_resolve_ui_dir) into gama_core.runtime.resolve_ui_dir; live harness context resolved at call time."""


def _resolve_ui_dir(harness):
    h = harness
    os = h.os
    sys = h.sys
    __file__ = h.__file__
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(here, "ui"),
        os.path.join(sys.prefix, "share", "gama-harness", "ui"),
        os.path.join(os.path.dirname(here), "share", "gama-harness", "ui"),
    ]
    for candidate in candidates:
        if os.path.isfile(os.path.join(candidate, "index.html")):
            return candidate
    return candidates[0]

