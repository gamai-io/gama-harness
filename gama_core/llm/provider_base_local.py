"""Extracted from gama_harness (_provider_base_local) into gama_core.llm.provider_base_local; live harness context resolved at call time."""


def _provider_base_local(harness, base):
    _h = harness
    urllib = _h.urllib
    try:
        h = (urllib.parse.urlsplit(str(base or "")).hostname or "").strip().lower()
        if not h:
            return False
        if h in ("localhost", "127.0.0.1", "::1") or h.endswith(".localhost"):
            return True
        import ipaddress as _ipa
        a = _ipa.ip_address(h)
        return bool(a.is_loopback or a.is_private or a.is_link_local)
    except Exception:
        return False

