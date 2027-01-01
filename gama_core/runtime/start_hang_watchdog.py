"""Extracted from gama_harness (_start_hang_watchdog) into gama_core.runtime.start_hang_watchdog; live harness context resolved at call time."""


def _start_hang_watchdog(harness):
    h = harness
    _hang_watchdog_loop = h._hang_watchdog_loop
    os = h.os
    threading = h.threading
    if str(os.environ.get("GAMA_WATCHDOG", "1")).strip().lower() in ("0", "false", "off", "no"):
        return False
    try:
        threading.Thread(target=_hang_watchdog_loop, name="hang-watchdog", daemon=True).start()
        return True
    except Exception:
        return False

