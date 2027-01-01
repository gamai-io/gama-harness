"""Extracted from gama_harness (_emit_change) into gama_core.runtime.emit_change; live harness context resolved at call time."""


def _emit_change(harness, what, where='?', by='harness', topic='change'):
    h = harness
    _ev_worker = h._ev_worker
    try:
        if h._EVQ is None:
            import queue as _q, threading as _t
            h._EVQ = _q.Queue()
            _t.Thread(target=_ev_worker, daemon=True).start()
        h._EVQ.put({'what': str(what)[:300], 'where': where, 'by': by, 'topic': topic})
    except Exception:
        pass
