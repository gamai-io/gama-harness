"""Extracted from gama_harness (_audit_drain) into gama_core.runtime.audit_drain; live harness context resolved at call time."""


def _audit_drain(harness):
    """AUDIT_NONBLOCK_V1: file I/O outside _AUDIT_LOCK. If another thread is already writing, it will
    flush our lines too (checking the line after release prevents lost-wakeup)."""
    h = harness
    DATA_DIR = h.DATA_DIR
    _AUDIT_IO_LOCK = h._AUDIT_IO_LOCK
    _AUDIT_Q = h._AUDIT_Q
    log = h.log
    os = h.os
    while _AUDIT_Q:
        if not _AUDIT_IO_LOCK.acquire(blocking=False):
            return
        try:
            _buf = []
            while True:
                try:
                    _buf.append(_AUDIT_Q.popleft())
                except IndexError:
                    break
            if _buf:
                d = os.path.join(DATA_DIR, "out")
                os.makedirs(d, exist_ok=True)
                _fd = os.open(os.path.join(d, "audit.jsonl"), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
                try:
                    os.write(_fd, "".join(_buf).encode("utf-8"))
                finally:
                    os.close(_fd)
        except Exception as _de:
            log("AUDIT greska (io): %s" % str(_de)[:200], "error")
        finally:
            _AUDIT_IO_LOCK.release()

