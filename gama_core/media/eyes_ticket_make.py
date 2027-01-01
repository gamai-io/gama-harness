"""Extracted from gama_harness (eyes_ticket_make) into gama_core.media.eyes_ticket_make; live harness context resolved at call time."""


def eyes_ticket_make(harness, node, ttl=600):
    """EYES_TICKET_V1: kratkotrajan potpisani ticket za <img>/MJPEG (browser ne salje header)."""
    h = harness
    _eyes_secret = h._eyes_secret
    try:
        import hmac as _hmac, hashlib as _hs, time as _t
        _exp = int(_t.time()) + int(ttl)
        _msg = ("%s|%d" % (str(node or "").lower(), _exp)).encode("utf-8")
        _sig = _hmac.new(_eyes_secret(), _msg, _hs.sha256).hexdigest()[:32]
        return "%d.%s" % (_exp, _sig)
    except Exception:
        return ""

