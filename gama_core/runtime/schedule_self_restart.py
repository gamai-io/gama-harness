"""Extracted from gama_harness (_schedule_self_restart) into gama_core.runtime.schedule_self_restart; live harness context resolved at call time."""


def _schedule_self_restart(harness, delay_s=1.0):
    """ROOTLESS_RESTART_V1: under gama, restart goes through root helper; root fallback locally."""
    h = harness
    _helper_available = h._helper_available
    _helper_call = h._helper_call
    os = h.os
    threading = h.threading
    time = h.time
    try:
        if os.geteuid() != 0:
            if not _helper_available():
                return False, "rootless: gama-helper nije dostupan"
            def _do():
                try:
                    time.sleep(float(delay_s))
                    _helper_call("restart_self")
                except Exception:
                    pass
            threading.Thread(target=_do, daemon=True, name="self-restart").start()
            return True, "helper"
        import gama_codeexec as _GCE
        ok = bool(_GCE.schedule_self_restart(delay_s))
        return ok, ("" if ok else "schedule failed")
    except Exception as e:
        return False, str(e)[:160]

