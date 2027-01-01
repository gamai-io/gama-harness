"""Extracted from gama_harness (_harbor_bridge_file_stats) into gama_core.integrations.harbor_bridge_file_stats; live harness context resolved at call time."""


def _harbor_bridge_file_stats(harness, paths):
    """HARBOR_EVIDENCE_STAT_V1: batch stat of all edited files in the container with ONE bridge call.
    Returns dict path -> size (int) or None if it doesn't exist; {} on error."""
    h = harness
    _harbor_bridge_active = h._harbor_bridge_active
    _harbor_bridge_call = h._harbor_bridge_call
    try:
        if not _harbor_bridge_active():
            return None
        _ps = [str(p or "") for p in (paths or []) if p]
        if not _ps:
            return {}
        import shlex as _shq
        _qs = " ".join(_shq.quote(p) for p in _ps)
        _cmd = ('for p in %s; do if [ -f "$p" ]; then s=$(stat -c %%s "$p" 2>/dev/null || echo 0); '
                'echo "GAMA_G:$p:$s"; else echo "GAMA_M:$p"; fi; done' % _qs)
        _r = _harbor_bridge_call("run", {"cmd": _cmd, "timeout": 5})
        if not isinstance(_r, dict) or _r.get("ok") is False:
            return {}
        _out = str(_r.get("output") or _r.get("out") or "")
        _res = {p: None for p in _ps}
        _seen_any = False
        for _ln in _out.splitlines():
            _ln = _ln.strip()
            if _ln.startswith("GAMA_G:"):
                _body = _ln[7:]
                if ":" in _body:
                    _p, _s = _body.rsplit(":", 1)
                    _seen_any = True
                    try:
                        _res[_p] = int(_s)
                    except Exception:
                        _res[_p] = 0
            elif _ln.startswith("GAMA_M:"):
                _seen_any = True
                _res[_ln[7:]] = None
        if not _seen_any:
            return {}
        return _res
    except Exception:
        return {}

