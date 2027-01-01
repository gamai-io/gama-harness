"""Extracted from gama_harness (start_stream_pump) into gama_core.runtime.start_stream_pump; live harness context resolved at call time."""


def start_stream_pump(harness):
    h = harness
    _OC_BASE = h._OC_BASE
    _OC_PUMP = h._OC_PUMP
    _oc_event_pump = h._oc_event_pump
    threading = h.threading
    if _OC_PUMP[0] or not _OC_BASE:
        return
    _OC_PUMP[0] = True
    try:
        threading.Thread(target=_oc_event_pump, daemon=True).start()
    except Exception:
        pass

