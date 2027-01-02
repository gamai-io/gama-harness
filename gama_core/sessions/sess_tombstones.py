"""Batch 193: persistent session deletion tombstones (best-effort, symlink-safe)."""
import json
import os
import threading
import time


def _tombstone_ttl():
    try:
        raw = os.environ.get("GAMA_SESSION_TOMBSTONE_TTL_S")
        if raw is None or str(raw).strip() == "":
            return 30.0 * 86400.0
        v = float(raw)
        return v if v > 0 else 0.0
    except Exception:
        return 30.0 * 86400.0


def tombstone_path(harness):
    h = harness
    p = getattr(h, "SESS_DELETED_FILE", None)
    if not (isinstance(p, str) and p.strip()):
        p = getattr(h, "_SESS_DELETED_FILE", None)
    if isinstance(p, str) and p.strip():
        return os.path.abspath(os.path.expanduser(p))
    dd = getattr(h, "DATA_DIR", None)
    if isinstance(dd, str) and dd.strip():
        return os.path.join(os.path.abspath(os.path.expanduser(dd)), "_sessions_deleted.json")
    return None


def load_tombstones(harness):
    """Load persisted tombstones into _SESS_DELETED; ignore missing/corrupt/symlink."""
    h = harness
    try:
        deleted = h._SESS_DELETED
    except Exception:
        return 0
    try:
        path = tombstone_path(h)
        if not path or os.path.islink(path) or not os.path.isfile(path):
            return 0
        try:
            if os.path.getsize(path) > 64 * 1024 * 1024:
                return 0
        except OSError:
            return 0
        with open(path, encoding="utf-8", errors="replace") as f:
            raw = f.read()
        data = json.loads(raw)
        sids = []
        ttl = _tombstone_ttl()
        now = time.time()
        if isinstance(data, dict):
            inner = data.get("sids")
            if isinstance(inner, dict):
                for x, ts in inner.items():
                    try:
                        if ttl > 0 and (now - float(ts)) > ttl:
                            continue
                    except Exception:
                        pass
                    sids.append(x)
            elif isinstance(inner, list):
                sids = inner
            else:
                sids = list(data.keys())
        elif isinstance(data, list):
            sids = data
        if not isinstance(sids, list):
            return 0
        n = 0
        for x in sids:
            if isinstance(x, str) and x:
                if x not in deleted:
                    deleted.add(x)
                    n += 1
        return n
    except Exception:
        return 0


def save_tombstones(harness):
    """Atomically persist current tombstones (0600); never raises."""
    h = harness
    try:
        deleted = h._SESS_DELETED
        live = getattr(h, "SESSIONS", None)
        if isinstance(live, dict):
            for _lv in list(live.keys()):
                try:
                    deleted.discard(str(_lv))
                except Exception:
                    pass
        path = tombstone_path(h)
        if not path or os.path.islink(path):
            return False
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        prev = {}
        try:
            if os.path.isfile(path) and not os.path.islink(path):
                with open(path, encoding="utf-8", errors="replace") as _f:
                    _old = json.loads(_f.read())
                if isinstance(_old, dict) and isinstance(_old.get("sids"), dict):
                    prev = _old["sids"]
                elif isinstance(_old, list):
                    prev = {str(x): time.time() for x in _old if isinstance(x, str)}
        except Exception:
            prev = {}
        now = time.time()
        ttl = _tombstone_ttl()
        items = {}
        for x in sorted(str(x) for x in deleted if isinstance(x, str) and x):
            try:
                ts = float(prev.get(x) or now)
            except Exception:
                ts = now
            if ttl > 0 and (now - ts) > ttl:
                continue
            items[x] = ts
        tmp = "%s.tmp.%d.%d" % (path, os.getpid(), threading.get_ident())
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "sids": items}, f, ensure_ascii=False)
            f.flush()
            try:
                os.fsync(f.fileno())
            except Exception:
                pass
        try:
            os.chmod(tmp, 0o600)
        except Exception:
            pass
        os.replace(tmp, path)
        return True
    except Exception:
        try:
            if "tmp" in locals():
                os.unlink(tmp)
        except Exception:
            pass
        return False
