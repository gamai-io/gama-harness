"""Extracted from gama_harness (_repo_files_list) into gama_core.tools.repo_files_list; live harness context resolved at call time."""


def _repo_files_list(harness, root):
    """Cached list [(rel, letters)] for root; TTL 1800 s (the feature is search, not a live index).

    TTL is intentionally long (30 min): walking 85k files costs ~1 s, and the @ picker fires on every keystroke.
    HIT is per ROOT, not per mtime: the harness constantly writes its own files (_sessions*, log) so the
    root mtime changes; we consciously sacrifice accuracy <=30 min so the picker doesn't walk on every keystroke.
    """
    h = harness
    _REPO_FILES_CACHE = h._REPO_FILES_CACHE
    _REPO_FILES_CACHE_S = h._REPO_FILES_CACHE_S
    _repo_files_walk = h._repo_files_walk
    os = h.os
    threading = h.threading
    time = h.time
    _root = os.path.realpath(root)
    _now = time.time()
    _hit = _REPO_FILES_CACHE.get(_root)
    if _hit and (_now - _hit[0]) < _REPO_FILES_CACHE_S:
        return _hit[2]
    if not os.path.isdir(_root):
        return []
    _res = []
    _ev = threading.Event()

    def _w():
        try:
            _res.append(_repo_files_walk(_root))
        except Exception:
            _res.append(([], 0))
        finally:
            _ev.set()

    threading.Thread(target=_w, name="repo-files-walk", daemon=True).start()
    _ev.wait(10.0)  # nikad vise od 10 s blokade posjetioca (kes se puni u pozadini)
    if not _res:
        return []
    _paths, _cnt = _res[0]
    if len(_REPO_FILES_CACHE) > 64:
        _REPO_FILES_CACHE.clear()
    _REPO_FILES_CACHE[_root] = (_now, _cnt, _paths)
    return _paths

