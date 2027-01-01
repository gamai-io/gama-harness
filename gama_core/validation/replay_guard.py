"""Extracted from gama_harness (gama_replay_guard); live harness context resolved at call time."""


def replay_guard(harness, text, sid, out):
    """Return True and drop out if it's an obvious repeat of the previous tool call on new text.
    Doesn't touch out when the text is same/repeat/again or when the task is a continuation."""
    h = harness
    _LAST_TURN = h._LAST_TURN
    _LAST_TURN_LOCK = h._LAST_TURN_LOCK
    _MUT_SHELL_REPLAY_RE = h._MUT_SHELL_REPLAY_RE
    _READONLY_REPLAY_RE = h._READONLY_REPLAY_RE
    _READONLY_REPLAY_TOOLS = h._READONLY_REPLAY_TOOLS
    _RESUME_RE = h._RESUME_RE
    _norm_text = h._norm_text
    _repeat_bypass = h._repeat_bypass
    _traj_sig = h._traj_sig
    json = h.json
    log = h.log
    re = h.re
    try:
        if not isinstance(out, dict):
            return False
        _cur = _norm_text(text)
        _traj = out.get("trajectory") or []
        _sig = _traj_sig(_traj)
        if not _sig:
            return False
        with _LAST_TURN_LOCK:
            _prev = _LAST_TURN.get(str(sid))
        if not _prev or _prev[1] != _sig or _prev[0] == _cur:
            with _LAST_TURN_LOCK:
                _LAST_TURN[str(sid)] = (_cur, _sig)
            return False
        if _repeat_bypass(text):
            with _LAST_TURN_LOCK:
                _LAST_TURN[str(sid)] = (_cur, _sig)
            return False
        try:
            if _RESUME_RE.match(_cur):
                with _LAST_TURN_LOCK:
                    _LAST_TURN[str(sid)] = (_cur, _sig)
                return False
        except Exception:
            pass
        _blob = " ".join(json.dumps(_t.get("args") or {}, ensure_ascii=False)
                         for _t in _traj if isinstance(_t, dict))
        _toks = [w for w in re.findall(r"[A-Za-z0-9_.\-]{4,}", _blob)
                 if w.lower() not in ("echo", "shell", "true", "false", "null", "none")]
        _tnames = {str(_t.get("tool") or _t.get("name") or "").strip().lower()
                   for _t in _traj if isinstance(_t, dict)}
        _tnames.discard("")
        # READONLY_REPLAY_OK_V2 (1.2.0): read-only hc/shell commands and hc/hands/gamashell tools are not stale.
        _ro = (bool(_READONLY_REPLAY_RE.search(_blob))
               or (bool(_tnames) and _tnames.issubset(_READONLY_REPLAY_TOOLS))) \
            and not _MUT_SHELL_REPLAY_RE.search(_blob)
        _stale = (not _ro) and bool(_toks) and any(w.lower() in _prev[0] for w in _toks) \
            and not any(w.lower() in _cur for w in _toks)
        if _stale:
            _tool = _sig.split("|", 1)[0]
            out["ok"] = False
            out["verified"] = False
            out["replay_suspected"] = True
            out["replay_tool"] = _tool
            out["say"] = ("Ponovljen je prethodni alatni poziv (%s) umjesto izvršenja novog zadatka; "
                          "prethodni izlaz NIJE vraćen kao rezultat. Reci 'ponovi' ili daj konkretan novi zahtjev."
                          % _tool)
            log("REPLAY_STALE_TOOL_V1: sid=%s tool=%s" % (str(sid)[:60], _tool))
        with _LAST_TURN_LOCK:
            _LAST_TURN[str(sid)] = (_cur, _sig)
        return bool(_stale)
    except Exception:
        return False


