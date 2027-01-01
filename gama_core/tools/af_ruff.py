"""Extracted from gama_harness (_af_ruff) into gama_core.tools.af_ruff; live harness context resolved at call time."""


def _af_ruff(harness):
    h = harness
    os = h.os
    import shutil as _sh
    for _c in ("/usr/local/bin/ruff", "workspace/.local/bin/ruff", "workspace/.venv/bin/ruff"):
        if os.path.exists(_c):
            return _c
    return _sh.which("ruff")

