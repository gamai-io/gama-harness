"""Extracted from gama_harness (_subagent_link_bg) into gama_core.runtime.subagent_link_bg; live harness context resolved at call time."""


def _subagent_link_bg(harness, bg_id, sub_sid, **kw):
    h = harness
    _BG_SUBS = h._BG_SUBS
    _BG_SUBS_LOCK = h._BG_SUBS_LOCK
    _CUR_SID_V = h._CUR_SID_V
    try:
        if bg_id:
            with _BG_SUBS_LOCK:
                if bg_id in _BG_SUBS:
                    _upd = {'sub_sid': sub_sid, **kw}
                    try:
                        _ps_cur = str(_CUR_SID_V.get() or '')
                        if _ps_cur and (not _BG_SUBS[bg_id].get('parent_sid')):
                            _upd['parent_sid'] = _ps_cur
                    except Exception:
                        pass
                    _BG_SUBS[bg_id].update(_upd)
    except Exception:
        pass
