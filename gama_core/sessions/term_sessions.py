"""Extracted from gama_harness (gama_term_sessions); live harness context resolved at call time."""


def term_cleanup(harness, ):
    h = harness
    _TERMS = h._TERMS
    _TERM_IDLE_S = h._TERM_IDLE_S
    os = h.os
    time = h.time
    _now = time.time()
    for _tid, _t in list(_TERMS.items()):
        if (_now - float(_t.get("used") or 0)) > _TERM_IDLE_S or not _t.get("alive", True):
            if (_now - float(_t.get("used") or 0)) <= _TERM_IDLE_S:
                continue
            try:
                os.killpg(_t["pid"], 9)
            except Exception:
                pass
            try:
                os.close(_t["fd"])
            except Exception:
                pass
            _TERMS.pop(_tid, None)


def term_owner_hash(harness, tok):
    h = harness
    try:
        import hashlib as _hl
        return _hl.sha256(str(tok or "").encode("utf-8", "replace")).hexdigest()[:24]
    except Exception:
        return ""


def term_authorized(harness, tid, tok):
    h = harness
    _TERMS = h._TERMS
    _hmac_eq = h._hmac_eq
    _term_owner_hash = h._term_owner_hash
    _token_admin_ok = h._token_admin_ok
    try:
        _t = _TERMS.get(str(tid or ""))
        if not isinstance(_t, dict):
            return False
        if _token_admin_ok(tok):
            return True
        _oh = str(_t.get("owner") or "")
        if not _oh:
            return False
        return _hmac_eq(_oh, _term_owner_hash(tok))
    except Exception:
        return False


def term_open(harness, cwd=None, sid="", cols=120, rows=32, owner=""):
    h = harness
    _TERMS = h._TERMS
    _TERM_BUF_MAX = h._TERM_BUF_MAX
    _TERM_LOCK = h._TERM_LOCK
    _TERM_MAX = h._TERM_MAX
    _term_cleanup = h._term_cleanup
    _term_owner_hash = h._term_owner_hash
    os = h.os
    threading = h.threading
    time = h.time
    uuid = h.uuid
    import pty
    import fcntl
    import struct
    import subprocess as _sp
    _term_cleanup()
    _own_h = _term_owner_hash(owner)
    with _TERM_LOCK:
        if len(_TERMS) >= _TERM_MAX:
            _same = [k for k, v in _TERMS.items() if v.get("owner") == _own_h]  # TERM_OWNER_EVICT_V1
            if not _same:
                return {"ok": False, "err": "terminal limit reached (close one of your terminals first)"}
            _old = min(_same, key=lambda k: float(_TERMS[k].get("used") or 0))
            try:
                os.killpg(_TERMS[_old]["pid"], 9)
            except Exception:
                pass
            try:
                os.close(_TERMS[_old]["fd"])
            except Exception:
                pass
            _TERMS.pop(_old, None)
    _cwd = cwd if (cwd and os.path.isdir(str(cwd))) else os.path.expanduser("~")
    _master, _slave = pty.openpty()
    try:
        fcntl.ioctl(_slave, 0x5414, struct.pack("HHHH", max(20, int(rows)), max(40, int(cols)), 0, 0))
    except Exception:
        pass
    # TERM_ENV_SANITIZE_V1 (2026-12-02): PTY does not inherit os.environ (it contains keys:
    _env = {"PATH": os.environ.get("PATH") or "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "HOME": os.environ.get("HOME") or "~",
            "TERM": "xterm-256color", "LANG": os.environ.get("LANG") or "C.UTF-8",
            "LC_ALL": os.environ.get("LC_ALL") or "", "USER": os.environ.get("USER") or "root",
            "PS1": "\\[\\e[36m\\]\\w\\[\\e[0m\\]$ "}
    _env = {k: v for k, v in _env.items() if v}
    _p = _sp.Popen(["/bin/bash", "--noprofile", "--norc", "-i"], stdin=_slave, stdout=_slave, stderr=_slave,
                   cwd=_cwd, env=_env, start_new_session=True, close_fds=True)
    try:
        os.close(_slave)
    except Exception:
        pass
    os.set_blocking(_master, False)
    _tid = "t" + uuid.uuid4().hex[:12]
    _sts = {"fd": _master, "pid": _p.pid, "buf": bytearray(), "next": 0, "alive": True,
            "used": time.time(), "sid": str(sid or ""), "cwd": _cwd, "rc": None,
            "owner": _term_owner_hash(owner)}

    def _reader(_tid=_tid, _st=_sts):
        import select
        while True:
            try:
                _r, _, _ = select.select([_st["fd"]], [], [], 0.25)
            except Exception:
                break
            if _r:
                try:
                    _d = os.read(_st["fd"], 65536)
                except BlockingIOError:
                    continue
                except OSError:
                    break
                if not _d:
                    break
                with _TERM_LOCK:
                    _st["buf"] += _d
                    if len(_st["buf"]) > _TERM_BUF_MAX:
                        _del = len(_st["buf"]) - _TERM_BUF_MAX
                        _st["next"] = max(0, _st["next"] - _del)
                        del _st["buf"][:_del]
            else:
                if _st.get("alive") is False:
                    break
        _st["alive"] = False
        try:
            _st["rc"] = _p.poll()
        except Exception:
            pass

    _sts["alive"] = True
    with _TERM_LOCK:
        _TERMS[_tid] = _sts
    try:
        threading.Thread(target=_reader, daemon=True).start()
    except Exception:
        pass
    return {"ok": True, "tid": _tid, "cwd": _cwd, "pid": _p.pid}


def term_write(harness, tid, data):
    h = harness
    _TERMS = h._TERMS
    os = h.os
    time = h.time
    _t = _TERMS.get(str(tid or ""))
    if not _t:
        return {"ok": False, "err": "unknown terminal"}
    _t["used"] = time.time()
    try:
        os.write(_t["fd"], str(data or "").encode("utf-8", "replace"))
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "err": str(e)[:120]}


def term_read(harness, tid, since=0):
    h = harness
    _TERMS = h._TERMS
    _TERM_LOCK = h._TERM_LOCK
    os = h.os
    time = h.time
    _t = _TERMS.get(str(tid or ""))
    if not _t:
        return {"ok": False, "err": "unknown terminal"}
    _t["used"] = time.time()
    with _TERM_LOCK:
        _b = bytes(_t["buf"])
        _s = max(0, min(int(since or 0), len(_b)))
        _data = _b[_s:]
        _next = len(_b)
    try:
        _rc = _t["pid"] and os.waitpid(_t["pid"], os.WNOHANG)
        if _rc and _rc[0]:
            _t["alive"] = False
    except Exception:
        pass
    return {"ok": True, "tid": str(tid), "data": _data.decode("utf-8", "replace"),
            "next": _next, "alive": bool(_t.get("alive"))}


def term_resize(harness, tid, cols, rows):
    """TERM_RESIZE_V1 (2026-12-02): xterm sends real dimensions; without this TUI programs
    (vim/htop) draw at 80x24 and leave garbage on the screen."""
    h = harness
    _TERMS = h._TERMS
    os = h.os
    time = h.time
    _t = _TERMS.get(str(tid or ""))
    if not _t:
        return {"ok": False, "err": "unknown terminal"}
    try:
        import fcntl
        import struct
        _c = max(20, min(400, int(cols or 80)))
        _r = max(5, min(200, int(rows or 24)))
        fcntl.ioctl(_t["fd"], 0x5414, struct.pack("HHHH", _r, _c, 0, 0))
        try:
            os.killpg(_t["pid"], 28)  # SIGWINCH: bash/readline odmah preracuna prompt
        except Exception:
            pass
        _t["used"] = time.time()
        _t["cols"], _t["rows"] = _c, _r
        return {"ok": True, "cols": _c, "rows": _r}
    except Exception as e:
        return {"ok": False, "err": str(e)[:120]}


def term_close(harness, tid):
    h = harness
    _TERMS = h._TERMS
    os = h.os
    _t = _TERMS.pop(str(tid or ""), None)
    if not _t:
        return {"ok": True, "closed": False}
    try:
        os.killpg(_t["pid"], 9)
    except Exception:
        pass
    try:
        os.close(_t["fd"])
    except Exception:
        pass
    return {"ok": True, "closed": True}


