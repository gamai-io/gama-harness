"""Batch 179: transactional turn redo stack (stdlib only, harness-passed helpers).

Redo entries are pushed by rewind.py before a turn rewind mutates session history /
files, and popped (LIFO) by rewind_redo() to undo that rewind. A new user-turn
snapshot clears the redo stack (new branch invalidates redo).
"""
import contextlib
import hashlib
import json
import os
import tempfile
import threading
import time

_FILE_LOCK = threading.RLock()
_DEFAULT_MAX = 20


def _sid_str(sid):
    return str(sid or "default")


def _max_entries(harness=None, override=None):
    try:
        if override is not None:
            n = int(override)
        else:
            raw = ""
            h_os = getattr(harness, "os", None)
            env = getattr(h_os, "environ", None) or os.environ
            try:
                raw = env.get("GAMA_REWIND_REDO_MAX", "")
            except Exception:
                raw = os.environ.get("GAMA_REWIND_REDO_MAX", "")
            n = int(str(raw).strip()) if str(raw).strip() else _DEFAULT_MAX
        if n < 1:
            n = _DEFAULT_MAX
        return n
    except Exception:
        return _DEFAULT_MAX


def redo_path(harness, sid):
    """Return redo stack file path for sid, or "" on any error / traversal."""
    try:
        h = harness
        _sid = _sid_str(sid)
        p = ""
        fn = getattr(h, "_rewind_path", None)
        if callable(fn):
            try:
                p = fn(_sid)
            except Exception:
                return ""
            if not p or not isinstance(p, (str, bytes, os.PathLike)):
                return ""
            _raw = os.fspath(p) + ".redo.json"
        else:
            d = getattr(h, "_REWIND_DIR", None)
            if not d:
                return ""
            safe = hashlib.sha256(_sid.encode("utf-8", "replace")).hexdigest()[:32]
            try:
                _raw = os.path.join(str(d), safe + ".redo.json")
            except Exception:
                return ""
            if not isinstance(_raw, (str, bytes, os.PathLike)):
                return ""
        try:
            if ".." in str(_raw).replace("\\", "/").split("/"):
                return ""
        except Exception:
            pass
        p = os.path.abspath(os.path.expanduser(_raw))
        base = getattr(h, "_REWIND_DIR", None)
        if base:
            base_abs = os.path.abspath(os.path.expanduser(str(base)))
            if p != base_abs and not p.startswith(base_abs + os.sep):
                return ""
        else:
            parent = os.path.dirname(p)
            if not parent:
                return ""
            if os.path.basename(p) in ("", ".", ".."):
                return ""
            if p != os.path.join(parent, os.path.basename(p)):
                return ""
        return p
    except Exception:
        return ""


def _read_path(path, maxn):
    if not path:
        return []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            raw = json.load(fh)
    except Exception:
        return []
    if not isinstance(raw, list):
        return []
    out = [e for e in raw if isinstance(e, dict)]
    if maxn and len(out) > maxn:
        out = out[-maxn:]
    return out


def _write_path(path, entries):
    if not path:
        return False
    tmp = ""
    try:
        d = os.path.dirname(path) or "."
        created = not os.path.isdir(d)
        if created:
            os.makedirs(d, mode=0o700, exist_ok=True)
            try:
                os.chmod(d, 0o700)
            except Exception:
                pass
        fd, tmp = tempfile.mkstemp(prefix=".redo.", suffix=".tmp", dir=d)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(entries, fh, ensure_ascii=False, default=str)
                fh.flush()
                try:
                    os.fsync(fh.fileno())
                except Exception:
                    pass
            try:
                os.chmod(tmp, 0o600)
            except Exception:
                pass
            os.replace(tmp, path)
            tmp = ""
            try:
                os.chmod(path, 0o600)
            except Exception:
                pass
            return True
        finally:
            if tmp:
                try:
                    os.unlink(tmp)
                except Exception:
                    pass
    except Exception:
        if tmp:
            try:
                os.unlink(tmp)
            except Exception:
                pass
        return False


def load_redo(harness, sid):
    try:
        p = redo_path(harness, sid)
        if not p:
            return []
        with _FILE_LOCK:
            return _read_path(p, _max_entries(harness))
    except Exception:
        return []


def clear_redo(harness, sid):
    try:
        p = redo_path(harness, sid)
        if not p:
            return False
        with _FILE_LOCK:
            try:
                if os.path.isfile(p):
                    os.remove(p)
                elif os.path.exists(p):
                    os.remove(p)
            except FileNotFoundError:
                pass
            return True
    except Exception:
        return False


def push_redo(harness, sid, entry, max_entries=None):
    try:
        if not isinstance(entry, dict):
            return False
        p = redo_path(harness, sid)
        if not p:
            return False
        cap = _max_entries(harness, max_entries)
        with _FILE_LOCK:
            entries = _read_path(p, cap)
            entries.append(entry)
            if len(entries) > cap:
                entries = entries[-cap:]
            return _write_path(p, entries)
    except Exception:
        return False


def pop_redo(harness, sid):
    try:
        p = redo_path(harness, sid)
        if not p:
            return None
        with _FILE_LOCK:
            entries = _read_path(p, _max_entries(harness))
            if not entries:
                return None
            entry = entries.pop()
            if entries:
                _write_path(p, entries)
            else:
                try:
                    if os.path.exists(p):
                        os.remove(p)
                except Exception:
                    _write_path(p, [])
            return entry
    except Exception:
        return None


def _persist_messages(h, sid, new_len):
    SESSIONS_LOCK = getattr(h, "SESSIONS_LOCK", None)
    _sess_meta_touch = getattr(h, "_sess_meta_touch", None)
    _sess_meta_save = getattr(h, "_sess_meta_save", None)
    _sess_persist = getattr(h, "_sess_persist", None)
    try:
        _now = int(getattr(getattr(h, "time", None), "time", time.time)())
    except Exception:
        try:
            _now = int(time.time())
        except Exception:
            _now = 0
    try:
        if callable(_sess_meta_touch):
            cm = SESSIONS_LOCK if SESSIONS_LOCK is not None else contextlib.nullcontext()
            with cm:
                _sess_meta_touch(sid, ts=_now, n=new_len)
    except Exception:
        pass
    try:
        if callable(_sess_meta_save):
            _sess_meta_save()
    except Exception:
        pass
    try:
        if callable(_sess_persist):
            _sess_persist()
    except Exception:
        pass


def rewind_redo(harness, sid, n=1, restore_files=True):
    """Undo up to n rewind operations (LIFO), restoring messages and files."""
    h = harness
    _sid = _sid_str(sid)
    lock_cm = contextlib.nullcontext()
    try:
        _lock_fn = getattr(h, "_rewind_sid_lock", None)
        if callable(_lock_fn):
            lock_cm = _lock_fn(_sid)
    except Exception:
        lock_cm = contextlib.nullcontext()
    try:
        with lock_cm:
            try:
                _n = int(n)
            except Exception:
                _n = 1
            if _n < 1:
                _n = 1
            if isinstance(restore_files, str):
                _restore_files = restore_files.strip().lower() not in ("0", "false", "off", "no", "")
            else:
                _restore_files = bool(restore_files)
            SESSIONS = getattr(h, "SESSIONS", None)
            if SESSIONS is None:
                SESSIONS = {}
                try:
                    setattr(h, "SESSIONS", SESSIONS)
                except Exception:
                    pass
            try:
                _remaining0 = len(SESSIONS.get(_sid) or [])
            except Exception:
                _remaining0 = 0
            p = redo_path(h, _sid)
            if not p:
                return {"ok": False, "err": "no redo snapshots for this session", "sid": _sid,
                        "redone": 0, "remaining": _remaining0}
            with _FILE_LOCK:
                _all = _read_path(p, _max_entries(h))
                if not _all:
                    return {"ok": False, "err": "no redo snapshots for this session", "sid": _sid,
                            "redone": 0, "remaining": _remaining0}
                _k = min(_n, len(_all))
                _popped = _all[len(_all) - _k:][::-1]  # newest first = last rewind undone first
                _left = _all[:len(_all) - _k]
                _stack_ok = _write_path(p, _left)
                if not _stack_ok:
                    # Persistence failure: abort BEFORE mutating messages/files so the
                    # stack on disk is not replayed twice or lost.
                    return {"ok": False, "err": "redo stack write failed", "sid": _sid,
                            "redone": 0, "remaining": _remaining0}
                if not _left:
                    try:
                        if os.path.exists(p):
                            os.remove(p)
                    except Exception:
                        pass
            _removed_all = []
            _warns = []
            for _e in _popped:
                if not isinstance(_e, dict):
                    continue
                _msgs = _e.get("removed_messages")
                if isinstance(_msgs, list) and _msgs:
                    _removed_all.extend(_msgs)
            # restore messages (popped order) before file restores
            SESSIONS_LOCK = getattr(h, "SESSIONS_LOCK", None)
            try:
                cm = SESSIONS_LOCK if SESSIONS_LOCK is not None else contextlib.nullcontext()
                with cm:
                    try:
                        _cur = list(SESSIONS.get(_sid) or [])
                    except Exception:
                        _cur = []
                    _new_list = _cur + list(_removed_all)
                    _dq = getattr(h, "deque", None)
                    _hmax = getattr(h, "HIST_MAX", None)
                    if callable(_dq) and _hmax is not None:
                        try:
                            _newobj = _dq(_new_list, maxlen=_hmax)
                        except Exception:
                            _newobj = _new_list
                    else:
                        _newobj = _new_list
                    try:
                        SESSIONS[_sid] = _newobj
                    except Exception:
                        pass
                    try:
                        _new_len = len(SESSIONS.get(_sid)) if SESSIONS.get(_sid) is not None else len(_newobj)
                    except Exception:
                        _new_len = len(_newobj)
            except Exception:
                _newobj = list(_removed_all)
                _new_len = len(_newobj)
            if _removed_all:
                _persist_messages(h, _sid, _new_len)
            _files_restored = 0
            if _restore_files:
                for _e in _popped:
                    if not isinstance(_e, dict):
                        continue
                    _cid = str(_e.get("redo_fsundo_id") or "")
                    if not _cid:
                        _w = "files not restored (fajlovi nisu vraceni; poruke su vracene): nema fsundo checkpointa"
                        if _w not in _warns:
                            _warns.append(_w)
                        continue
                    try:
                        import gama_fsundo as _fu
                        _fr = _fu.restore(_sid, cid=_cid)
                    except Exception as _fe:
                        _fr = {"ok": False, "error": str(_fe)[:160], "restored": []}
                    if isinstance(_fr, dict) and _fr.get("ok"):
                        try:
                            _files_restored += len(_fr.get("restored") or [])
                        except Exception:
                            pass
                    else:
                        _err = str((_fr or {}).get("error") or "nepoznata greska")[:160] if isinstance(_fr, dict) else "nepoznata greska"
                        _w = "files restore failed (restore fajlova nije uspio): %s" % _err
                        if _w not in _warns:
                            _warns.append(_w)
            if not _stack_ok:
                _w = "redo stack nije sacuvan"
                if _w not in _warns:
                    _warns.append(_w)
            _out = {"ok": True, "sid": _sid, "redone": _k,
                    "restored_messages": len(_removed_all), "remaining": _new_len,
                    "files_restored": _files_restored}
            if _warns:
                _out["warning"] = "; ".join(_warns)
            return _out
    except Exception as _e:
        try:
            SESSIONS = getattr(h, "SESSIONS", None) or {}
            _rem = len(SESSIONS.get(_sid) or [])
        except Exception:
            _rem = 0
        return {"ok": False, "err": str(_e)[:160], "sid": _sid, "redone": 0,
                "remaining": _rem}
