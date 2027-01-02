"""Incremental lifetime cost aggregation for a single session sid (no time window)."""

import json as _json
import os as _os
import threading

_LOCK = threading.Lock()
_CACHE = {}  # usage path -> {"off": int, "ino": int|None, "totals": {sid: float}}


def _num(x, default=0.0):
    try:
        return float(x)
    except Exception:
        return default


def session_cost_lifetime(harness, sid, path=None):
    """Sum cost_usd for sid across the whole usage.jsonl (all time). Never raises."""
    try:
        _sid = str(sid or "")
        if not _sid:
            return 0.0
        h = harness
        os_mod = getattr(h, "os", None) or _os
        json_mod = getattr(h, "json", None) or _json
        if path:
            p = str(path)
        else:
            data_root = getattr(h, "_data_root")
            dr = data_root() if callable(data_root) else data_root
            join = getattr(getattr(os_mod, "path", None), "join", None) or _os.path.join
            p = join(str(dr), "out", "usage.jsonl")
        try:
            key = os_mod.path.abspath(p)
        except Exception:
            try:
                key = _os.path.abspath(p)
            except Exception:
                key = p
        try:
            size = int(os_mod.path.getsize(p))
        except Exception:
            size = 0
        ino = None
        try:
            st_stat = _os.stat(p)
            ino = getattr(st_stat, "st_ino", None)
        except Exception:
            ino = None
        with _LOCK:
            st = _CACHE.get(key)
            if not isinstance(st, dict):
                st = {"off": 0, "ino": ino, "totals": {}}
                _CACHE[key] = st
            off = int(st.get("off") or 0)
            if size < off or (st.get("ino") is not None and ino is not None and ino != st.get("ino")):
                st["off"] = 0
                st["totals"] = {}
                off = 0
            st["ino"] = ino
            if size > off:
                try:
                    with open(p, "rb") as f:
                        f.seek(off)
                        data = f.read()
                    cut = data.rfind(b"\n")
                    if cut >= 0:
                        chunk = data[:cut + 1]
                        st["off"] = off + len(chunk)
                        totals = st["totals"]
                        for ln in chunk.splitlines():
                            if not ln.strip():
                                continue
                            try:
                                r = json_mod.loads(ln.decode("utf-8", "replace"))
                            except Exception:
                                continue
                            if not isinstance(r, dict):
                                continue
                            try:
                                s = str(r.get("sid") or "")
                            except Exception:
                                continue
                            if not s:
                                continue
                            try:
                                c = float(r.get("cost_usd") or 0.0)
                            except Exception:
                                continue
                            totals[s] = float(totals.get(s) or 0.0) + c
                except Exception:
                    pass
            return round(float(st["totals"].get(_sid) or 0.0), 8)
    except Exception:
        return 0.0
