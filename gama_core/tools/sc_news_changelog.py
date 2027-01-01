"""Extracted from gama_harness (gama_sc_news_changelog); live harness context resolved at call time."""


def sc_news_changelog(harness, t):
    h = harness
    WORKDIR = h.WORKDIR
    _re = h._re
    os = h.os
    _p = os.path.join(WORKDIR, "CHANGELOG.md")
    try:
        _txt = open(_p, encoding="utf-8", errors="replace").read()
    except Exception:
        return None
    _m = _re.search(r"(?m)^##\s*\[([^\]]+)\]\s*[—\-–]\s*(\d{4}-\d{2}-\d{2})", _txt)
    if not _m:
        return None
    _ver, _ds = _m.group(1), _m.group(2)
    _buf = _txt[_m.end():]
    _nxt = _re.search(r"(?m)^##\s", _buf)
    if _nxt:
        _buf = _buf[:_nxt.start()]
    _bullets = []
    for _ln in _buf.splitlines():
        _ln = _ln.strip()
        if _ln.startswith("- "):
            _bullets.append(_ln)
        if len(_bullets) >= 5:
            break
    _win = _re.search(r"zadnj\w*\s+(\d+)\s*(sata|sat|dana|dan|h|d)\b", t)
    _say = ""
    if _win:
        _n = int(_win.group(1))
        _unit = _win.group(2)
        try:
            import datetime as _dt
            _rd = _dt.date.fromisoformat(_ds)
            _days = (_dt.date.today() - _rd).days
        except Exception:
            _days = 999
        if _unit in ("sata", "sat", "h") and _n < 24:
            _fresh = (_days == 0)
        else:
            _fresh = (_days <= max(1, _n))
        if not _fresh:
            return {"say": "No new changes in the last %d %s. Latest release: **%s** (%s)." % (
                _n, _unit, _ver, _ds), "source": "CHANGELOG.md", "version": _ver, "date": _ds}
    if _bullets:
        _say = "Najnovije izdanje **%s** (%s):\n%s" % (_ver, _ds, "\n".join(_bullets))
    else:
        _say = "Najnovije izdanje: **%s** (%s)." % (_ver, _ds)
    try:
        import datetime as _dt
        _tp = os.path.expanduser("~/.agents/memory/transakcije/%s.md" % _dt.date.today().isoformat())
        if os.path.isfile(_tp):
            _n = sum(1 for _l in open(_tp, encoding="utf-8", errors="replace") if _l.lstrip().startswith("- "))
            if _n:
                _say += "\nDanas u zajedničkoj memoriji: %d zapisa." % _n
    except Exception:
        pass
    return {"say": _say, "source": "CHANGELOG.md", "version": _ver, "date": _ds}


