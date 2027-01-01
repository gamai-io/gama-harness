"""Extracted from gama_harness (_evlog_read) into gama_core.storage.evlog_read; live harness context resolved at call time."""


def _evlog_read(harness, sid, since=0, limit=200):
    """Read durable events for sid; returns (events, last_seq, total)."""
    h = harness
    _evlog_path = h._evlog_path
    _sid_ok = h._sid_ok
    json = h.json
    os = h.os
    try:
        if not sid or not _sid_ok(sid):
            return [], 0, 0
        _fp = _evlog_path(sid)
        if not os.path.isfile(_fp):
            return [], 0, 0
        try:
            _since = int(since or 0)
        except Exception:
            _since = 0
        try:
            _lim = max(1, min(1000, int(limit or 200)))
        except Exception:
            _lim = 200
        _rev = []
        _total = 0
        with open(_fp, "r", encoding="utf-8", errors="replace") as _f:
            for _idx, _ln in enumerate(_f, 1):
                _ln = _ln.strip()
                if not _ln:
                    continue
                _total = _idx
                if _idx <= _since:
                    continue
                try:
                    _d = json.loads(_ln)
                except Exception:
                    continue
                if isinstance(_d, dict):
                    _d["seq"] = _idx
                    _rev.append(_d)
        if len(_rev) > _lim:
            _rev = _rev[-_lim:]
        return _rev, _total, _total
    except Exception:
        return [], 0, 0

