"""Extracted from gama_harness (_sess_model_set) into gama_core.sessions.sess_model_set; live harness context resolved at call time."""


def _sess_model_set(harness, sid, model):
    h = harness
    _SESS_MODEL = h._SESS_MODEL
    _SESS_MODEL_LOCK = h._SESS_MODEL_LOCK
    _s = str(sid or "")
    with _SESS_MODEL_LOCK:
        if model:
            _SESS_MODEL[_s] = str(model)
        else:
            _SESS_MODEL.pop(_s, None)
        if len(_SESS_MODEL) > 4000:
            for _k in list(_SESS_MODEL.keys())[:1000]:
                _SESS_MODEL.pop(_k, None)

