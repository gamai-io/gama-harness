"""Extracted from gama_harness (_sandbox_run) into gama_core.security.sandbox_run_args; live harness context resolved at call time."""


def _sandbox_run(harness, args):
    h = harness
    a = args or {}
    try:
        import gama_sandboxwrap as _sw
        ea = a.get("env_allow")
        ea = list(ea) if isinstance(ea, (list, tuple)) else None
        return _sw.wrap(str(a.get("cmd") or ""), workdir=a.get("workdir"),
                        timeout=int(a.get("timeout") or 60),
                        mode=str(a.get("mode") or "auto"), env_allow=ea)
    except Exception as e:
        return {"ok": False, "err": "sandbox_run: %s" % str(e)[:200]}

