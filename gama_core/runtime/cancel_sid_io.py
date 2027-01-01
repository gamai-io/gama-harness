"""Extracted from gama_harness (_cancel_sid_io) into gama_core.runtime.cancel_sid_io; live harness context resolved at call time."""


def _cancel_sid_io(harness, sid):
    """CANCEL_IO_V1: close active streaming HTTP response + kill tool process groups for sid."""
    h = harness
    _active_resp_close = h._active_resp_close
    _kill_active_pgids = h._kill_active_pgids
    try:
        _active_resp_close(str(sid or ""))
    except Exception:
        pass
    try:
        _kill_active_pgids(str(sid or ""))
    except Exception:
        pass

