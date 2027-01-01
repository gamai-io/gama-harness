"""Extracted from gama_harness (_nt6_url_ok) into gama_core.integrations.nt6_url_ok; live harness context resolved at call time."""


def _nt6_url_ok(harness, u):
    """NATIVE_TOOLS_6_V1 / SSRF_STRICT_V1: jedinstvena SSRF politika (_ssrf_check)."""
    h = harness
    _ssrf_check = h._ssrf_check
    from urllib.parse import urlparse as _up
    try:
        _p = _up(str(u or "").strip())
    except Exception:
        return False, "nevalidan URL"
    if _p.scheme not in ("http", "https"):
        return False, "samo http/https"
    _h = (_p.hostname or "").strip().lower()
    if not _h:
        return False, "nema hosta"
    _ok, _why, _ips = _ssrf_check(u)
    if _ok:
        return True, ""
    return False, ("%s (%s)" % (_why, _h) if _why else "URL odbijen")

