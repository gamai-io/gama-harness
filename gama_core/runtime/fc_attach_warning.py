"""Extracted from gama_harness (_fc_attach_warning) into gama_core.runtime.fc_attach_warning; live harness context resolved at call time."""


def _fc_attach_warning(harness, res, chk=None, path=""):
    """SWARM_FILE_CONFLICT_V1: non-blocking file_conflict warning (ne mijenja ok)."""
    h = harness
    log = h.log
    try:
        if not isinstance(res, dict) or not isinstance(chk, dict):
            return res
        _w = chk.get("warning")
        if _w:
            res["file_conflict"] = str(_w)
            try:
                log("FILE_CONFLICT_V1: %s %s" % (str(path or "")[:160], str(_w)[:240]), "warn")
            except Exception:
                pass
    except Exception:
        pass
    return res

