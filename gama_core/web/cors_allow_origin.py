"""Extracted from gama_harness (_cors_allow_origin) into gama_core.web.cors_allow_origin; live harness context resolved at call time."""


def _cors_allow_origin(harness, origin, host):
    """CORS_SAFE_V1: return the value for Access-Control-Allow-Origin or None (do not send the header).

    - no Origin -> None (same-origin/curl does not need ACAO)
    - Origin netloc == Host header (same-origin, e.g. http://<host>:7125 vs Host <host>:7125) -> Origin
    - Origin in env GAMA_CORS_ORIGINS (comma list, exact match without trailing '/') -> Origin
    - otherwise None (never '*').
    """
    h = harness
    os = h.os
    urllib = h.urllib
    try:
        _o = str(origin or "").strip()
        if not _o or _o.lower() == "null" or len(_o) > 512:
            return None
        _pu = urllib.parse.urlsplit(_o)
        _scheme = (_pu.scheme or "").lower()
        if _scheme not in ("http", "https") or not _pu.netloc or "@" in _pu.netloc:
            return None
        if _pu.path not in ("", "/") or _pu.query or _pu.fragment:
            return None
        _defp = "443" if _scheme == "https" else "80"

        def _norm(netloc, defp):
            _n = str(netloc or "").strip().lower()
            if _n.endswith(":" + defp):
                _n = _n[: -(len(defp) + 1)]
            return _n

        _on = _norm(_pu.netloc, _defp)
        _hn = _norm(host, _defp)
        if _hn and _on == _hn:
            return _o
        _allow = [x.strip().rstrip("/").lower() for x in
                  str(os.environ.get("GAMA_CORS_ORIGINS") or "").split(",") if x.strip()]
        if _o.rstrip("/").lower() in _allow:
            return _o
    except Exception:
        return None
    return None

