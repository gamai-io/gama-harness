"""Extracted from gama_harness (_workdir_directive_root) into gama_core.tools.workdir_directive_root; live harness context resolved at call time."""


def _workdir_directive_root(harness):
    """Return exclusive workdir from the prompt wrapper ("radi isključivo u direktoriju `X`") or ''."""
    h = harness
    _cur_user = h._cur_user
    _re = h._re
    os = h.os
    try:
        _txt = str(_cur_user() or "")
        _m = _re.search(r"(?i)radi\s+isklju[cč]ivo\s+u\s+direktoriju\s+`([^`]+)`", _txt)
        if not _m:
            return "", _txt
        _r = os.path.realpath(os.path.expanduser(_m.group(1).strip()))
        return (_r if _r and os.path.isabs(_r) else ""), _txt
    except Exception:
        return "", ""

