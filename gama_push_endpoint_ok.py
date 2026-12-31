"""Extracted from gama_harness (gama_push_endpoint_ok); live harness context resolved at call time."""


def push_endpoint_ok(harness, endpoint):
    """Allow only public HTTPS push endpoints (no credentials, no private/loopback/link-local DNS targets)."""
    h = harness
    try:
        import ipaddress as _ip, socket as _sk
        from urllib.parse import urlsplit as _us
        ep = str(endpoint or "").strip()
        if not ep or len(ep) > 2048:
            return False
        u = _us(ep)
        if u.scheme != "https" or not u.hostname:
            return False
        if u.username is not None or u.password is not None:
            return False
        if u.port is not None and not (1 <= int(u.port) <= 65535):
            return False
        host = u.hostname.rstrip(".").lower()
        if not host:
            return False
        # Resolve all addresses; reject any private/loopback/link-local/reserved/multicast target
        try:
            infos = _sk.getaddrinfo(host, u.port or 443, type=_sk.SOCK_STREAM)
        except Exception:
            return False
        if not infos:
            return False
        for info in infos:
            ip = _ip.ip_address(str(info[4][0]).split("%", 1)[0])
            if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                    or ip.is_multicast or ip.is_unspecified):
                return False
        return True
    except Exception:
        return False


