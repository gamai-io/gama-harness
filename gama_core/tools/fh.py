"""Extracted from gama_harness (_fh) into gama_core.tools.fh; live harness context resolved at call time."""


def _fh(harness, path):
    h = harness
    try:
        import hashlib as _h
        with open(path, "rb") as f:
            return _h.sha256(f.read()).hexdigest()
    except Exception:
        return ""

