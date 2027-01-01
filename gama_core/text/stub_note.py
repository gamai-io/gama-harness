"""Extracted from gama_harness (_stub_note) into gama_core.text.stub_note; live harness context resolved at call time."""


def _stub_note(harness, text, proj="", sid=""):
    """STUB_UNCHANGED_V1 (lesson #3): remember sha256 of OUTPUT files BEFORE work.

    After: if the file is the same as at start, it is an "unchanged stub" — not a deliverable
    (the model claimed it fixed it, but the content is identical).
    """
    h = harness
    _STUB_BASE = h._STUB_BASE
    _STUB_LOCK = h._STUB_LOCK
    _deliverable_candidates = h._deliverable_candidates
    _sha256_file = h._sha256_file
    os = h.os
    try:
        with _STUB_LOCK:
            for _c in _deliverable_candidates(text):
                _p = _c if os.path.isabs(_c) else os.path.join(proj or "", _c)
                _k = ("%s|%s" % (str(sid), os.path.realpath(_p)))
                if _k in _STUB_BASE:
                    continue
                try:
                    if os.path.isfile(_p) and os.path.getsize(_p) > 0:
                        _STUB_BASE[_k] = _sha256_file(_p)
                except Exception:
                    continue
            if len(_STUB_BASE) > 500:
                _STUB_BASE.clear()
        return True
    except Exception:
        return False

