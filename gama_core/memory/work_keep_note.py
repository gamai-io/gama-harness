"""Extracted from gama_harness (_work_keep_note) into gama_core.memory.work_keep_note; live harness context resolved at call time."""


def _work_keep_note(harness, cmd, cwd):
    """If the command returns files (checkout/restore) in a bench session, save their current content."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _KEEP_DIR = h._KEEP_DIR
    _KEEP_TLS = h._KEEP_TLS
    _RE_REVERT = h._RE_REVERT
    log = h.log
    os = h.os
    try:
        _s = str(_CUR_SID_V.get() or "")
        if not _s.startswith("swe-"):
            return
        _c = str(cmd or "")
        _m = _RE_REVERT.search(_c)
        if not _m:
            return
        _d = os.path.abspath(str(cwd or os.getcwd()))
        _paths = [x.strip() for x in _m.group(1).split() if x.strip() and not x.startswith("-")]
        _n = int(getattr(_KEEP_TLS, "n", 0)) + 1
        _KEEP_TLS.n = _n
        _tgt = os.path.join(_KEEP_DIR, _s, str(_n))
        os.makedirs(_tgt, exist_ok=True)
        _saved = []
        for _rel in _paths[:8]:
            if _rel in (".", "./") or _rel.endswith("."):
                continue
            _p = _rel if os.path.isabs(_rel) else os.path.join(_d, _rel)
            if not os.path.isfile(_p):
                continue
            try:
                _dst = os.path.join(_tgt, os.path.basename(_p) + ".keep")
                with open(_p, "rb") as _f1, open(_dst, "wb") as _f2:
                    _f2.write(_f1.read())
                _saved.append(_rel)
            except Exception:
                pass
        if _saved:
            log("WORK_KEEP_V1: sacuvano %d fajlova prije reverta (%s)" % (len(_saved), ",".join(_saved)[:80]))
    except Exception:
        pass

