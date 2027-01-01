"""Extracted from gama_harness (_lang_of_text) into gama_core.text.lang_of_text; live harness context resolved at call time."""


def _lang_of_text(harness, text=None, sid=None):
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _cur_user = h._cur_user
    try:
        import gama_lang as _GLl
        _t = str(text if text is not None else (_cur_user() or ""))
        _s = str(sid if sid is not None else (_CUR_SID_V.get() or ""))
        return _GLl.detect(_t, sid=_s).get("lang") or "bs"
    except Exception:
        return "bs"

