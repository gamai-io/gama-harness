"""Extracted from gama_harness (_approvals_write) into gama_core.security.approvals_write; live harness context resolved at call time."""


def _approvals_write(harness, _d):
    h = harness
    APPROVALS_FILE = h.APPROVALS_FILE
    json = h.json
    os = h.os
    threading = h.threading
    _tmp = "%s.tmp.%d.%d" % (APPROVALS_FILE, os.getpid(), threading.get_ident())
    try:
        os.makedirs(os.path.dirname(APPROVALS_FILE) or ".", exist_ok=True)
    except Exception:
        pass
    try:
        _fd = os.open(_tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(_fd, "w", encoding="utf-8") as _fh:
            json.dump(_d, _fh, ensure_ascii=False, separators=(",", ":"))
            _fh.flush()
            try:
                os.fsync(_fh.fileno())
            except Exception:
                pass
        os.replace(_tmp, APPROVALS_FILE)
        try:
            os.chmod(APPROVALS_FILE, 0o600)
        except Exception:
            pass
    except Exception:
        try:
            os.unlink(_tmp)
        except Exception:
            pass

