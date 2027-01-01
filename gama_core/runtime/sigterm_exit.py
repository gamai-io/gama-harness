"""Extracted from gama_harness (_sigterm_exit) into gama_core.runtime.sigterm_exit; live harness context resolved at call time."""


def _sigterm_exit(harness, signum, frame):
    """SIGTERM_FAST_EXIT_V1 (2026-11-28): the process must stop immediately.

    Evidence: systemd 'stop-sigterm' timed out (15 s) -> SIGKILL -> interrupted requests
    (bench 'Connection timed out', 11:43). Executors/LSP reader threads do not respond to SIGTERM.
    """
    h = harness
    _sess_persist = h._sess_persist
    log = h.log
    os = h.os
    try:
        log("SIGTERM: brzi izlaz (in-flight zahtjevi se prekidaju)")
    except Exception:
        pass
    try:
        _sess_persist()
    except Exception:
        pass
    try:
        import sys as _s2
        _s2.stdout.flush()
        _s2.stderr.flush()
    except Exception:
        pass
    os._exit(0)

