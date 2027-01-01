"""Extracted from gama_harness (_rid_put) into gama_core.runtime.rid_put; live harness context resolved at call time."""


def _rid_put(harness, sid, rid):
    h = harness
    _RID_BY_SID = h._RID_BY_SID
    _RID_LOCK = h._RID_LOCK
    try:
        with _RID_LOCK:
            _RID_BY_SID[str(sid or "")[:80]] = str(rid or "")
            if len(_RID_BY_SID) > 400:
                for _k in list(_RID_BY_SID)[:200]:
                    _RID_BY_SID.pop(_k, None)
    except Exception:
        pass

