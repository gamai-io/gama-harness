"""Extracted from gama_harness (eyes_ticket_ok) into gama_core.media.eyes_ticket_ok; live harness context resolved at call time."""


def eyes_ticket_ok(harness, node, ticket):
    h = harness
    _eyes_secret = h._eyes_secret
    _hmac_eq = h._hmac_eq
    try:
        import hmac as _hmac, hashlib as _hs, time as _t
        _exp_s, _sig = str(ticket or "").split(".", 1)
        _exp = int(_exp_s)
        if _exp < int(_t.time()):
            return False
        _msg = ("%s|%d" % (str(node or "").lower(), _exp)).encode("utf-8")
        _want = _hmac.new(_eyes_secret(), _msg, _hs.sha256).hexdigest()[:32]
        return _hmac_eq(_sig, _want)
    except Exception:
        return False

