"""Extracted from gama_harness (_node_hc_lock) into gama_core.integrations.node_hc_lock; live harness context resolved at call time."""


def _node_hc_lock(harness, node):
    h = harness
    _NODE_HC_LOCKS = h._NODE_HC_LOCKS
    try:
        import threading as _th
        if h._NODE_HC_LOCKS_LOCK is None:
            h._NODE_HC_LOCKS_LOCK = _th.Lock()
        with h._NODE_HC_LOCKS_LOCK:
            lk = _NODE_HC_LOCKS.get(str(node))
            if lk is None:
                lk = _th.Lock()
                _NODE_HC_LOCKS[str(node)] = lk
            return lk
    except Exception:
        return None
