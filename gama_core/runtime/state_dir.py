"""Extracted from gama_harness (_state_dir) into gama_core.runtime.state_dir; live harness context resolved at call time."""


def _state_dir(harness):
    """GAMACODE_STATE_DIR_V1: runtime sync files outside the agent workspace."""
    h = harness
    os = h.os
    try:
        _d = os.environ.get("GAMA_STATE_DIR") or os.path.join(os.path.expanduser("~"), ".cache", "gamacode_state")
        os.makedirs(_d, mode=0o700, exist_ok=True)
        try:
            os.chmod(_d, 0o700)
        except Exception:
            pass
        return _d
    except Exception:
        return os.path.join("/tmp", "gamacode_state_%d" % os.getuid())

