"""Extracted from gama_harness (_run_note) into gama_core.runtime.run_note; live harness context resolved at call time."""


def _run_note(harness, out, sid="", source="chat"):
    """Upisi jedan red u out/runs.jsonl (rotacija na 20000). Nikad ne baca."""
    h = harness
    _RUNS_LOCK = h._RUNS_LOCK
    _run_label = h._run_label
    _runs_path = h._runs_path
    json = h.json
    os = h.os
    time = h.time
    try:
        rec = {"ts": int(time.time()), "sid": str(sid)[:40], "src": str(source)[:12],
               "cause": _run_label(out), "ok": bool((out or {}).get("ok")),
               "verified": bool((out or {}).get("verified")),
               "engine": str((out or {}).get("engine") or (out or {}).get("fastpath") or "")[:24],
               "steps": int((out or {}).get("steps") or 0)}
        _p = _runs_path()
        try:
            os.makedirs(os.path.dirname(_p), exist_ok=True)
        except Exception:
            pass
        # skip rotation - the next call will do it). Write goes OUTSIDE the lock as a single
        # O_APPEND os.write (atomican append za kratke redove), pa spor disk ne blokira druge runove.
        if _RUNS_LOCK.acquire(blocking=False):
            try:
                if os.path.getsize(_p) > 4_000_000:
                    os.replace(_p, _p + ".1")
            except Exception:
                pass
            finally:
                _RUNS_LOCK.release()
        _data = (json.dumps(rec, ensure_ascii=False) + "\n").encode("utf-8")
        _fd = os.open(_p, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(_fd, _data)
        finally:
            os.close(_fd)
        return rec
    except Exception:
        return None

