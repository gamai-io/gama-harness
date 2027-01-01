"""Extracted from gama_harness (_emit_diff_event) into gama_core.runtime.emit_diff_event; live harness context resolved at call time."""


def _emit_diff_event(harness, path, before, after):
    """DIFF_EVENT_V1: unified diff za UI (preview izmjene) + zapis u undo journal."""
    h = harness
    _journal_add = h._journal_add
    emit_event = h.emit_event
    log = h.log
    time = h.time
    try:
        import difflib as _dl
        _b = str(before or "")
        _a = str(after or "")
        if len(_b) > 400000:
            _b = _b[:400000]
        if len(_a) > 400000:
            _a = _a[:400000]
        _d = "".join(_dl.unified_diff(_b.splitlines(True), _a.splitlines(True),
                                      fromfile="a/" + str(path), tofile="b/" + str(path), n=2))
        _add = sum(1 for l in _d.splitlines() if l.startswith("+") and not l.startswith("+++"))
        _rem = sum(1 for l in _d.splitlines() if l.startswith("-") and not l.startswith("---"))
        _journal_add(path, _b, _a)
        if _d:
            try:
                log("DIFF_EVENT_V1: %s +%d -%d" % (path, _add, _rem))
            except Exception:
                pass
            emit_event({"type": "gama_diff", "path": str(path), "diff": _d[:8000],
                        "added": _add, "removed": _rem, "ts": int(time.time())})
        return _d
    except Exception:
        return ""

