"""Extracted from gama_harness (_set_cur_sid) into gama_core.runtime.set_cur_sid; live harness context resolved at call time."""


def _set_cur_sid(harness, sid):
    h = harness
    _CUR_SID = h._CUR_SID
    _CUR_SID_V = h._CUR_SID_V
    _STREAMED_FLAG = h._STREAMED_FLAG
    _streamed_sid_reset = h._streamed_sid_reset
    try:
        _CUR_SID.v = str(sid)
        try:
            _CUR_SID_V.set(str(sid))
        except Exception:
            pass
        try:
            _STREAMED_FLAG.on = False  # STREAMED_FLAG_RESET_V1
            _streamed_sid_reset(sid)
        except Exception:
            pass
    except Exception:
        pass

