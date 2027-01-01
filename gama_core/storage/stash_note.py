"""Extracted from gama_harness (_stash_note) into gama_core.storage.stash_note; live harness context resolved at call time."""


def _stash_note(harness, cmd, cwd):
    h = harness
    _STASH_DIRS = h._STASH_DIRS
    _STASH_LOCK = h._STASH_LOCK
    _STASH_RE = h._STASH_RE
    log = h.log
    os = h.os
    time = h.time
    try:
        if _STASH_RE.search(str(cmd or "")):
            _d = os.path.abspath(str(cwd or os.getcwd()))
            with _STASH_LOCK:
                _STASH_DIRS[_d] = time.time()
            log("STASH_GUARD_V1: zabiljezen `git stash` u %s (vratit ce se na kraju ako treba)" % _d)
    except Exception:
        pass

