"""Extracted from gama_harness (gama_hooks_load); live harness context resolved at call time."""


def hooks_load(harness, force=False):
    """Ucitaj hooks.json iz workspace/project/user (mtime cache). Fail-safe: los JSON -> zadnja dobra verzija."""
    h = harness
    HOOKS_FILE = h.HOOKS_FILE
    _HOOKS_CACHE = h._HOOKS_CACHE
    _HOOKS_LOCK = h._HOOKS_LOCK
    _hooks_norm = h._hooks_norm
    _hooks_paths = h._hooks_paths
    _safe_mode_on = h._safe_mode_on
    json = h.json
    log = h.log
    os = h.os
    if _safe_mode_on():
        return {}
    with _HOOKS_LOCK:
        files = _hooks_paths()
        sig = []
        for p, _src, _ch in files:
            try:
                sig.append((p, os.path.getmtime(p)))
            except Exception:
                sig.append((p, None))
        sig = tuple(sig)
        if not force and _HOOKS_CACHE.get("mtime") == sig and isinstance(_HOOKS_CACHE.get("data"), dict):
            return _HOOKS_CACHE["data"]
        data = {}
        err = ""
        for p, src, _chmod in files:
            try:
                mt = os.path.getmtime(p)
            except Exception:
                mt = None
            if mt is None:
                continue
            try:
                with open(p, encoding="utf-8") as f:
                    _d = _hooks_norm(json.load(f), source=src)
                for _ev, _chain in _d.items():
                    if _chain:
                        data.setdefault(_ev, []).extend(_chain)
                if _chmod:
                    try:
                        os.chmod(p, 0o600)
                    except Exception:
                        pass
            except Exception as e:
                err = "%s: %s" % (src, str(e)[:120])
                log("HOOKS_V1: hooks.json nevalidan (%s) — koristim zadnju dobru verziju" % err, "warn")
                data = _HOOKS_CACHE.get("data") or {}
                break
        _HOOKS_CACHE.update({"mtime": sig, "data": data, "path": HOOKS_FILE,
                             "paths": [p for p, _s, _c in files], "error": err})
        return data


