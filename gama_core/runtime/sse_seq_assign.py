"""Extracted from gama_harness (_sse_seq_assign) into gama_core.runtime.sse_seq_assign; live harness context resolved at call time."""


def _sse_seq_assign(harness, d):
    h = harness
    _SSE_SEQ = h._SSE_SEQ
    _STREAM_RING_LOCK = h._STREAM_RING_LOCK
    try:
        if isinstance(d, dict) and "_sse_seq" not in d:
            with _STREAM_RING_LOCK:
                _SSE_SEQ[0] += 1
                d["_sse_seq"] = int(_SSE_SEQ[0])
    except Exception:
        pass

