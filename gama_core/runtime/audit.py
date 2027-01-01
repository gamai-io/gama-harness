"""Extracted from gama_harness (_audit) into gama_core.runtime.audit; live harness context resolved at call time."""


def _audit(harness, name, args, ok):
    _h = harness
    _AUDIT_LOCK = _h._AUDIT_LOCK
    _AUDIT_Q = _h._AUDIT_Q
    _audit_drain = _h._audit_drain
    _audit_last_hash = _h._audit_last_hash
    hashlib = _h.hashlib
    json = _h.json
    log = _h.log
    time = _h.time
    try:
        _init = _audit_last_hash() if _h._AUDIT_PREV is None else None
        with _AUDIT_LOCK:
            if _h._AUDIT_PREV is None:
                _h._AUDIT_PREV = _init or '0' * 64
            rec = {'ts': time.time(), 'tool': name, 'args': str(args)[:300], 'ok': bool(ok), 'prev': _h._AUDIT_PREV}
            h = hashlib.sha256((_h._AUDIT_PREV + json.dumps(rec, ensure_ascii=False, sort_keys=True)).encode()).hexdigest()
            rec['hash'] = h
            _AUDIT_Q.append(json.dumps(rec, ensure_ascii=False) + '\n')
            _h._AUDIT_PREV = h
        _audit_drain()
    except Exception as _ae:
        log('AUDIT greska: %s' % str(_ae)[:200], 'error')
