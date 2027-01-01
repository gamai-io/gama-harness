"""Extracted from gama_harness (_repeat_store) into gama_core.runtime.repeat_store; live harness context resolved at call time."""


def _repeat_store(harness, text, sid, out, policy=None):
    """Zapamti ishod (i ok:false) da ponovljeni zahtjev ne izvrsi side-effect drugi put."""
    h = harness
    _MUTATING = h._MUTATING
    _REPEAT_MEM = h._REPEAT_MEM
    _TOOLSPEC_TLS = h._TOOLSPEC_TLS
    _repeat_key = h._repeat_key
    _request_tools_policy = h._request_tools_policy
    _workdir_fp = h._workdir_fp
    time = h.time
    try:
        if not isinstance(out, dict) or not out.get('say'):
            return
        _mut = False
        _shellish = ("run", "shell", "bash", "exec", "test_run", "pty", "gama_run")
        try:
            for _t in (out.get("trajectory") or []):
                _tn = str(_t.get("tool") or _t.get("name") or "")
                if _tn in _MUTATING or _tn in _shellish:
                    _mut = True; break
            if out.get("file") or out.get("files"):
                _mut = True
        except Exception:
            _mut = True  # doubt -> treat as mutating (side-effect safety)
        _REPEAT_MEM[_repeat_key(text, sid)] = (time.time(), dict(out), _workdir_fp(text), _mut, policy if policy is not None else _request_tools_policy(getattr(_TOOLSPEC_TLS, "raw", None)))
        if len(_REPEAT_MEM) > 800:
            _newest = sorted(_REPEAT_MEM.items(), key=lambda kv: kv[1][0], reverse=True)[:400]
            _REPEAT_MEM.clear()
            _REPEAT_MEM.update(dict(_newest))
    except Exception:
        pass

