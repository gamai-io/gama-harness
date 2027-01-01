"""Extracted from gama_harness (_agents_touch) into gama_core.runtime.agents_touch; live harness context resolved at call time."""


def _agents_touch(harness, sid, state=None, tool=None, last_ms=None, path=None):
    h = harness
    _AGENTS = h._AGENTS
    _AGENTS_LOCK = h._AGENTS_LOCK
    time = h.time
    s = str(sid or "").strip() or "default"
    now = time.time()
    with _AGENTS_LOCK:
        rec = _AGENTS.get(s)
        if rec is None:
            rec = {"sid": s, "state": "idle", "since": now, "tool": "", "last_ms": 0,
                   "started": now, "path": "", "ts": now}
            _AGENTS[s] = rec
        if state and rec.get("state") != state:
            rec["state"] = str(state)
            rec["since"] = now
        if tool is not None:
            rec["tool"] = str(tool)[:80]
        if last_ms is not None:
            rec["last_ms"] = int(last_ms)
        if path is not None:
            rec["path"] = str(path)[:160]
        rec["ts"] = now
    return rec

