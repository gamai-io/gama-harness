"""Extracted from gama_harness (_retry_after_s) into gama_core.llm.retry_after_s; live harness context resolved at call time."""


def _retry_after_s(harness, resp, default=None):
    """PROV_RETRY_AFTER_V1: Retry-After (seconds or HTTP date) -> seconds, cap env _prov_ra_max()."""
    h = harness
    _prov_ra_max = h._prov_ra_max
    time = h.time
    try:
        _h = getattr(resp, "headers", None)
        _v = (_h.get("Retry-After") or _h.get("retry-after")) if _h else None
        if _v is None:
            return default
        try:
            _n = float(str(_v).strip())
        except Exception:
            import email.utils as _eu
            _n = float(_eu.mktime_tz(_eu.parsedate_tz(str(_v)))) - time.time()
        return min(max(0.0, float(_n)), float(_prov_ra_max()))
    except Exception:
        return default

