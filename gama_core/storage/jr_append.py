"""Extracted from gama_harness (_jr_append) into gama_core.storage.jr_append; live harness context resolved at call time."""


def _jr_append(harness, sid, tool, ok, args=None, out=None, note=""):
    h = harness
    _JR_DIR = h._JR_DIR
    _JR_FILE_LOCK = h._JR_FILE_LOCK
    _JR_MAX_BYTES = h._JR_MAX_BYTES
    _jr_path = h._jr_path
    _jr_schedule_rotate = h._jr_schedule_rotate
    _secret_scrub = h._secret_scrub
    json = h.json
    os = h.os
    time = h.time
    try:
        if not sid:
            return
        os.makedirs(_JR_DIR, exist_ok=True)
        # JOURNAL_SCRUB_V1 (2026-11-14): tajne se ne upisuju u _journal (args/out/note)
        rec = {"ts": int(time.time()), "tool": str(tool or "")[:60], "ok": bool(ok),
               "args": _secret_scrub(str(args or ""))[:300], "out": _secret_scrub(str(out or ""))[:400],
               "note": _secret_scrub(str(note or ""))[:80]}
        _p = _jr_path(sid)
        # JR_NONBLOCK_V1 (19.12.2026): no global lock on tool call; single O_APPEND write
        # (atomski za male zapise), rotacija u pozadinskom threadu.
        _line = (json.dumps(rec, ensure_ascii=False) + "\n").encode("utf-8")
        with _JR_FILE_LOCK:
            _fd = os.open(_p, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
            try:
                os.write(_fd, _line)
                _sz = os.fstat(_fd).st_size
            finally:
                os.close(_fd)
        if _sz > _JR_MAX_BYTES:
            _jr_schedule_rotate(_p)
    except Exception:
        pass

