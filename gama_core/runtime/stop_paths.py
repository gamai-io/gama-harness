"""Extracted from gama_harness (_stop_paths) into gama_core.runtime.stop_paths; live harness context resolved at call time."""


def _stop_paths(harness, sid=None, token=None):
    h = harness
    STOP_PATH = h.STOP_PATH
    WORKDIR = h.WORKDIR
    _STOP_SID_CLIENT = h._STOP_SID_CLIENT
    _STOP_SID_CLIENT_LOCK = h._STOP_SID_CLIENT_LOCK
    _stop_client_key = h._stop_client_key
    _stop_file = h._stop_file
    _stop_file_legacy = h._stop_file_legacy
    os = h.os
    _out = [STOP_PATH]
    if sid:
        _out.append(_stop_file(sid))
        _lg = _stop_file_legacy(sid)
        if _lg:
            _out.append(_lg)
    _k = _stop_client_key(token)
    if not _k and sid:
        with _STOP_SID_CLIENT_LOCK:
            _k = _STOP_SID_CLIENT.get(str(sid)) or ""
    if _k:
        _out.append(os.path.join(WORKDIR, "stop_client_%s.txt" % _k))
    return _out

