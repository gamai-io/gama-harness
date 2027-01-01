"""Extracted from gama_harness (_managed_load) into gama_core.security.managed_load; live harness context resolved at call time."""


def _managed_load(harness, force=False):
    """Ucitaj managed.json (mtime/path kes). Vraca (pol, err). err != "" => fail-closed."""
    h = harness
    _MANAGED = h._MANAGED
    _MANAGED_LOCK = h._MANAGED_LOCK
    _managed_norm = h._managed_norm
    _managed_path = h._managed_path
    json = h.json
    os = h.os
    path = _managed_path()
    try:
        mt = os.path.getmtime(path)
    except Exception:
        mt = None
    with _MANAGED_LOCK:
        if (not force and path == _MANAGED["path"] and mt == _MANAGED["mtime"]
                and _MANAGED["pol"] is not None):
            return _MANAGED["pol"], _MANAGED["err"]
        err = ""
        if mt is None:
            pol = _managed_norm({"version": 1, "default": "allow"})
        else:
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as fh:
                    pol = _managed_norm(json.load(fh))
            except Exception as e:
                err = "managed policy nevalidna: %s" % str(e)[:160]
                pol = _managed_norm({"version": 1, "default": "deny"})
        _MANAGED.update({"path": path, "mtime": mt, "pol": pol, "err": err})
        return pol, err

