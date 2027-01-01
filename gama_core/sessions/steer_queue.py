"""Extracted from gama_harness (gama_steer_queue); live harness context resolved at call time."""


def steer_dir(harness, ):
    """STEER_DIR_V2: private state dir (0700); /tmp fallback requires owner+0700."""
    h = harness
    _STEER_DIR = h._STEER_DIR
    os = h.os
    try:
        _base = os.environ.get("GAMA_STATE_DIR") or os.path.join(os.path.expanduser("~"), ".cache", "gamacode_state")
        _d = os.path.join(_base, "steer")
        os.makedirs(_d, mode=0o700, exist_ok=True)
        try:
            os.chmod(_d, 0o700)
        except Exception:
            pass
        if os.access(_d, os.W_OK):
            return _d
    except Exception:
        pass
    try:
        _alt = os.path.join(os.path.expanduser("~"), ".cache", "gama_steer")
        os.makedirs(_alt, mode=0o700, exist_ok=True)
        try:
            os.chmod(_alt, 0o700)
        except Exception:
            pass
        if os.access(_alt, os.W_OK):
            return _alt
    except Exception:
        pass
    return _STEER_DIR


def steer_file(harness, sid):
    """STEER_HASH_V1: the file name is a hash (a sid with `/` was writing outside /tmp/gama_steer)."""
    h = harness
    _steer_dir = h._steer_dir
    os = h.os
    try:
        _h = __import__("hashlib").sha256(("steer|" + str(sid or "default")).encode("utf-8", "replace")).hexdigest()[:24]
    except Exception:
        _h = "default"
    return os.path.join(_steer_dir(), _h + ".txt")


def steer_items(harness, sid):
    """STEER_FIFO_V1: parse pending steer queue (JSONL) into [{id,text,ts}, ...]."""
    h = harness
    _steer_file = h._steer_file
    json = h.json
    os = h.os
    try:
        _p = _steer_file(sid)
        if not os.path.isfile(_p):
            return []
        with open(_p, "r", encoding="utf-8", errors="replace") as _f:
            _lines = [x.strip() for x in _f.read().splitlines() if x.strip()]
        out = []
        for ln in _lines:
            if ln.startswith("{"):
                try:
                    o = json.loads(ln)
                    if isinstance(o, dict) and str(o.get("text") or "").strip():
                        out.append({"id": str(o.get("id") or ""), "text": str(o.get("text")),
                                    "ts": o.get("ts")})
                        continue
                except Exception:
                    pass
            out.append({"id": "", "text": ln, "ts": None})
        return out
    except Exception:
        return []


def steer_save_items(harness, sid, items):
    h = harness
    _STEER_PEND_CACHE = h._STEER_PEND_CACHE
    _steer_dir = h._steer_dir
    _steer_file = h._steer_file
    json = h.json
    os = h.os
    time = h.time
    try:
        _STEER_PEND_CACHE[str(sid or "").strip()] = (bool(items), time.time())
        os.makedirs(_steer_dir(), mode=0o700, exist_ok=True)
        _p = _steer_file(sid)
        if not items:
            try:
                os.remove(_p)
            except Exception:
                pass
            return True
        _out = []
        for it in items:
            _out.append(json.dumps({"id": str(it.get("id") or ""), "text": str(it.get("text") or "")[:6000],
                                    "ts": it.get("ts") or time.time()}, ensure_ascii=False))
        _blob = "\n".join(_out) + "\n"
        _tmp = _p + ".tmp"
        with open(_tmp, "w", encoding="utf-8") as _f:
            _f.write(_blob)
        try:
            os.chmod(_tmp, 0o600)
        except Exception:
            pass
        os.replace(_tmp, _p)
        return True
    except Exception:
        return False


def steer_take(harness, sid):
    """STEER_FIFO_V1: atomic pop of the FIRST pending instruction (6000 chars)."""
    h = harness
    _STEER_LOCK = h._STEER_LOCK
    _steer_items = h._steer_items
    _steer_save_items = h._steer_save_items
    try:
        with _STEER_LOCK:
            items = _steer_items(sid)
            if not items:
                return ""
            first = items.pop(0)
            if not _steer_save_items(sid, items):
                return ""  # STEER_TAKE_SAVE_FAIL_V1: keep item on disk, avoid double delivery
            return str(first.get("text") or "")[:6000]
    except Exception:
        return ""


def steer_pending(harness, sid):
    """STEER_PENDING_V1: whether there is an unread steer for the sid (does not delete)."""
    h = harness
    _STEER_LOCK = h._STEER_LOCK
    _STEER_PEND_CACHE = h._STEER_PEND_CACHE
    _steer_items = h._steer_items
    time = h.time
    try:
        _s = str(sid or "").strip()
        _c = _STEER_PEND_CACHE.get(_s)
        if _c and (time.time() - float(_c[1])) < 1.0:
            return bool(_c[0])
        with _STEER_LOCK:
            _v = bool(_steer_items(_s))
        _STEER_PEND_CACHE[_s] = (_v, time.time())
        if len(_STEER_PEND_CACHE) > 2000:
            _STEER_PEND_CACHE.clear()
        return _v
    except Exception:
        return False


def steer_put(harness, sid, text, item_id=None):
    """STEER_FIFO_V1: append a structured instruction to the per-sid FIFO queue."""
    h = harness
    _STEER_LOCK = h._STEER_LOCK
    _steer_dir = h._steer_dir
    _steer_items = h._steer_items
    _steer_save_items = h._steer_save_items
    os = h.os
    time = h.time
    try:
        with _STEER_LOCK:
            os.makedirs(_steer_dir(), mode=0o700, exist_ok=True)
            items = _steer_items(sid)
            if len(items) >= 16:  # STEER_QUEUE_FULL_V1: reject instead of silently dropping oldest
                return False
            items.append({"id": str(item_id or os.urandom(6).hex()),
                          "text": str(text or "").strip()[:6000], "ts": time.time()})
            _ok = _steer_save_items(sid, items)
            try:
                _now = time.time()
                _sd0 = _steer_dir()
                for _fn in os.listdir(_sd0)[:200]:
                    _fp = os.path.join(_sd0, _fn)
                    if os.path.isfile(_fp) and (_now - os.path.getmtime(_fp)) > 7 * 86400:
                        os.remove(_fp)
            except Exception:
                pass
            return _ok
    except Exception:
        return False


def steer_remove(harness, sid, item_id):
    """STEER_TAKEBACK_V1: remove a pending steer by id."""
    h = harness
    _STEER_LOCK = h._STEER_LOCK
    _steer_items = h._steer_items
    _steer_save_items = h._steer_save_items
    try:
        with _STEER_LOCK:
            items = _steer_items(sid)
            keep = [x for x in items if str(x.get("id") or "") != str(item_id or "")]
            if len(keep) == len(items):
                return False
            return _steer_save_items(sid, keep)
    except Exception:
        return False


