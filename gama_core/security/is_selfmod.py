"""Extracted from gama_harness (_is_selfmod) into gama_core.security.is_selfmod; live harness context resolved at call time."""


def _is_selfmod(harness, cmd):
    """SELF_MODIFY_ADVISORY_V1: the harness is the lead and MAY change its own code (like opencode).
    Kept only for the audit log; blocks ONLY if GAMA_SELF_MODIFY=0 is explicitly set."""
    h = harness
    _PROTECTED_FILES = h._PROTECTED_FILES
    os = h.os
    if str(os.environ.get("GAMA_SELF_MODIFY", "1")).lower() not in ("0", "false", "off", "no"):
        return False
    c = str(cmd or "")
    if not c:
        return False
    low = c.lower()
    if not any(p.lower() in low for p in _PROTECTED_FILES):
        return False
    return any(w in low for w in (">", ">>", "sed -i", "sed -e", "cp ", "mv ", "rm ", "set-content",
                                  "-replace", "write(", "open(", "truncate", "tee ", "dd ", "printf ", "cat <<",
                                  "<<", "base64", "chmod", "attrib", "del ", "ren "))

