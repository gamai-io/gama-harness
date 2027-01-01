"""Extracted from gama_harness (gama_session_cost_24h); live harness context resolved at call time."""


def session_cost_24h(harness, sid, window_s=None):
    """Suma cost_usd za JEDAN sid u zadnjih window_s (default 24h). Inkrementalno iz out/usage.jsonl."""
    h = harness
    _SESS_COST = h._SESS_COST
    _SESS_COST_LOCK = h._SESS_COST_LOCK
    _SESS_WINDOW = h._SESS_WINDOW
    _data_root = h._data_root
    json = h.json
    os = h.os
    time = h.time
    _sid = str(sid or "")
    if not _sid:
        return 0.0
    _win = float(window_s or _SESS_WINDOW)
    _p = os.path.join(_data_root(), "out", "usage.jsonl")
    _now = time.time()
    try:
        _size = os.path.getsize(_p)
    except Exception:
        _size = 0
    with _SESS_COST_LOCK:
        _st = _SESS_COST
        if _size < int(_st.get("off") or 0):  # rotacija/truncate -> ispocetka
            _st["off"] = 0
            _st["rows"] = {}
        _rows = _st["rows"]
        if _size > int(_st.get("off") or 0):
            try:
                with open(_p, "rb") as _f:
                    _f.seek(int(_st.get("off") or 0))
                    _data = _f.read()
                _cut = _data.rfind(b"\n")
                if _cut >= 0:
                    _chunk = _data[:_cut + 1]
                    _st["off"] = int(_st.get("off") or 0) + len(_chunk)
                    for _ln in _chunk.splitlines():
                        if not _ln.strip():
                            continue
                        try:
                            _r = json.loads(_ln.decode("utf-8", "replace"))
                        except Exception:
                            continue
                        _s = str(_r.get("sid") or "")
                        if not _s:
                            continue
                        _rows.setdefault(_s, []).append(
                            (float(_r.get("ts") or 0), float(_r.get("cost_usd") or 0.0)))
            except Exception:
                pass
        _lst = _rows.get(_sid) or []
        _keep = [_x for _x in _lst if (_now - _x[0]) <= _win] if _lst else []
        _rows[_sid] = _keep
        try:
            if sum(len(_v) for _v in _rows.values()) > 300000:
                _rows2 = {}
                for _k, _v in _rows.items():
                    _vv = [x for x in _v if (_now - x[0]) <= _win]
                    if _vv:
                        _rows2[_k] = _vv
                _st["rows"] = _rows2
        except Exception:
            pass
        return round(sum((_x[1] for _x in _keep), 0.0), 8)


