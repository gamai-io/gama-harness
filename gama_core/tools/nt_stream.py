"""Extracted from gama_harness (_nt_stream) into gama_core.tools.nt_stream; live harness context resolved at call time."""


def _nt_stream(harness, argv, cwd, env_extra=None, persistent=False):
    """STREAM_RUN_V1: start in background (process registry) and return pid/job_id immediately."""
    h = harness
    _nt_spawn = h._nt_spawn
    try:
        import os as _os
        _env = dict(_os.environ)
        _env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
        if env_extra:
            _env.update({str(k): str(v) for k, v in env_extra.items()})
        r = _nt_spawn(argv=argv, cwd=cwd, env_extra=_env, persistent=bool(persistent))
        if isinstance(r, dict) and r.get("ok"):
            r = dict(r)
            r["stream"] = True
            r["job_id"] = str(r.get("job_id") or r.get("pid") or "")
            r["hint"] = "progres: process {action:output|wait, pid:%s}" % r.get("pid")
        return r
    except Exception as e:
        return {"ok": False, "err": "stream: %s" % str(e)[:160]}

