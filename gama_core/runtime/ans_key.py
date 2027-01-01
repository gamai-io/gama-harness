"""Extracted from gama_harness (_ans_key) into gama_core.runtime.ans_key; live harness context resolved at call time."""


def _ans_key(harness, t, sid=None):
    h = harness
    _profile = h._profile
    _re = h._re
    _workdir_fp = h._workdir_fp
    hashlib = h.hashlib
    k = _re.sub(r"\s+", " ", str(t or "").strip().lower())[:200]
    try:
        _pk = _profile()
    except Exception:
        _pk = "code"
    try:
        _fh = hashlib.md5(str(t or "").encode("utf-8", "replace")).hexdigest()[:12]
    except Exception:
        _fh = "0"
    _wf = _workdir_fp(t)
    _pre = "%s|p:%s|h:%s|w:%s|" % (sid, _pk, _fh, _wf) if sid else "p:%s|h:%s|w:%s|" % (_pk, _fh, _wf)
    return _pre + k

