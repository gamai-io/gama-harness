"""Extracted from gama_harness (_ct_shell_finish) into gama_core.storage.ct_shell_finish; live harness context resolved at call time."""


def _ct_shell_finish(harness, ch, res=None):
    """CHANGES_SHELL_V1: write 'after' and index the change (even when the command returns an error).

    Index only if the target actually existed or was just created —
    otherwise a fake target from quoted text (e.g. `git commit -m "a > b"`) could
    later cause deletion of an unrelated file during rewind.
    """
    h = harness
    _ct_end = h._ct_end
    os = h.os
    if not ch:
        return None
    try:
        _real = False
        for _f in (ch.get("files") or []):
            _p = str(_f.get("path") or "")
            if _f.get("existed") or (_p and os.path.isfile(_p)):
                _real = True
                break
        return _ct_end(ch, _real)
    except Exception:
        return None

