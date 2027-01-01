"""Extracted from gama_harness (_brain_beat) into gama_core.memory.brain_beat; live harness context resolved at call time."""


def _brain_beat(harness, agent, sid, activity):
    """Report live presence to GAMA brain (:8065/agents/heartbeat). Fail-open, max 1/5s."""
    h = harness
    _BEAT_LAST = h._BEAT_LAST
    _BEAT_LOCK = h._BEAT_LOCK
    _external_profile = h._external_profile
    if _external_profile():
        return
    try:
        import urllib.request as _ur, json as _js, threading as _th, time as _tt, socket as _so
        _key = (str(agent), str(sid))
        _now = _tt.time()
        with _BEAT_LOCK:
            if _now - float(_BEAT_LAST.get(_key) or 0) < 5:
                return
            _BEAT_LAST[_key] = _now
        _tok = ""
        try:
            _tok = open("/etc/memory.token", encoding="utf-8").read().strip()
        except Exception:
            pass
        _body = _js.dumps({"agent": str(agent), "sid": str(sid)[:80],
                           "activity": str(activity)[:120], "host": _so.gethostname()},
                          ensure_ascii=False).encode("utf-8")
        _req = _ur.Request("http://127.0.0.1:8065/agents/heartbeat", data=_body,
                           headers={"Content-Type": "application/json",
                                    "X-GAMA-Brain-Token": _tok, "Authorization": "Bearer " + _tok})

        def _send():
            try:
                _ur.urlopen(_req, timeout=2).read()
            except Exception:
                pass
        _th.Thread(target=_send, daemon=True).start()
    except Exception:
        pass

