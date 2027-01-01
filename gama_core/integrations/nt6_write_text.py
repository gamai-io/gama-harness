"""Extracted from gama_harness (_nt6_write_text) into gama_core.integrations.nt6_write_text; live harness context resolved at call time."""


def _nt6_write_text(harness, path, text):
    """NATIVE_TOOLS_6_V1: atomic write + chmod 600 (secrets/calendar/contacts)."""
    h = harness
    os = h.os
    _d = os.path.dirname(path) or "workspace"
    os.makedirs(_d, exist_ok=True)
    _tmp = "%s.tmp.%d" % (path, os.getpid())
    with open(_tmp, "w", encoding="utf-8") as _f:
        _f.write(text)
        _f.flush()
        try:
            os.fsync(_f.fileno())
        except Exception:
            pass
    os.chmod(_tmp, 0o600)
    os.replace(_tmp, path)
    try:
        os.chmod(path, 0o600)
    except Exception:
        pass
    return path

