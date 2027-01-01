"""Extracted from gama_harness (gama_stream_put); live harness context resolved at call time."""


def stream_put(harness, q, d):
    """SSE_QUEUE_CAP_V1: never block and never evict control/tool/done/error events for a text delta.

    When the bounded queue is full, drop the oldest gama_text delta instead of arbitrary events;
    text lost this way is reconciled by the final `replace`/`done` frame.
    """
    h = harness
    _queue = h._queue
    _sse_seq_assign = h._sse_seq_assign
    try:
        _sse_seq_assign(d)  # SSE_REPLAY_V1: stable sequence id for Last-Event-ID replay
        q.put_nowait(d)
        return True
    except _queue.Full:
        _dt = str((d or {}).get("type") or "") if isinstance(d, dict) else ""
        _dropped = False
        try:
            with q.mutex:
                # 1) free one slot by dropping the OLDEST text delta (never control/tool events)
                for _idx, _old in enumerate(list(q.queue)):
                    if isinstance(_old, dict) and str(_old.get("type") or "") == "gama_text":
                        del q.queue[_idx]
                        _dropped = True
                        break
            if _dropped:
                try:
                    q.put_nowait(d)
                    return True
                except Exception:
                    return False
        except Exception:
            pass
        if _dt == "gama_text":
            return False  # drop a text delta rather than any control event
        # 2) queue is full of non-text events: keep done/error/gama_stop, evict oldest other control
        try:
            with q.mutex:
                for _idx, _old in enumerate(list(q.queue)):
                    if isinstance(_old, dict) and str(_old.get("type") or "") not in ("done", "error", "gama_stop"):
                        del q.queue[_idx]
                        _dropped = True
                        break
            if _dropped:
                q.put_nowait(d)
                return True
        except Exception:
            pass
        return False
    except Exception:
        return False


