"""Extracted from gama_harness (_stash_restore_all) into gama_core.tools.stash_restore_all; live harness context resolved at call time."""


def _stash_restore_all(harness):
    """Return stash if the working tree is CLEAN (no changes) — otherwise do not touch."""
    h = harness
    _STASH_DIRS = h._STASH_DIRS
    _STASH_LOCK = h._STASH_LOCK
    log = h.log
    os = h.os
    subprocess = h.subprocess
    try:
        with _STASH_LOCK:
            _dirs = list(_STASH_DIRS.keys())
            _STASH_DIRS.clear()
    except Exception:
        return []
    _done = []
    for _d in _dirs:
        try:
            if not os.path.isdir(os.path.join(_d, ".git")) and not os.path.isfile(os.path.join(_d, ".git")):
                continue
            _st = subprocess.run(["git", "status", "--porcelain"], cwd=_d, capture_output=True,
                                 text=True, timeout=60).stdout.strip()
            if _st:
                log("STASH_GUARD_V1: %s ima izmjene — stash NE diram" % _d, "warn")
                continue
            _ls = subprocess.run(["git", "stash", "list"], cwd=_d, capture_output=True,
                                 text=True, timeout=60).stdout.strip()
            if not _ls:
                continue
            _p = subprocess.run(["git", "stash", "pop", "-q"], cwd=_d, capture_output=True,
                                text=True, timeout=120)
            if _p.returncode == 0:
                _n = subprocess.run(["git", "status", "--porcelain"], cwd=_d, capture_output=True,
                                    text=True, timeout=60).stdout.count("\n") + 1
                log("STASH_GUARD_V1: vraceno iz stash-a u %s (%d fajlova)" % (_d, _n))
                _done.append(_d)
            else:
                log("STASH_GUARD_V1: stash pop NIJE uspio u %s: %s" % (_d, str(_p.stderr)[:100]), "error")
        except Exception as _se:
            log("STASH_GUARD_V1 skip: %s" % str(_se)[:100], "warn")
    return _done

