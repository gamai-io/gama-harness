# -*- coding: utf-8 -*-
"""HTTP security helpers extracted from gama_harness.py (pure stdlib).

Public API:
  security_headers() -> dict of security HTTP response headers.
  device_auth_allowed(client_ip, host_ok, proxied=False, external=False) -> (bool, str)
"""
import ipaddress
import os


def security_headers():
    """SEC_HEADERS_V1 (2026-11-10): sigurnosni HTTP headeri za JSON i UI odgovore."""
    return {
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "X-Frame-Options": "DENY",
        "Permissions-Policy": "camera=(self), microphone=(self), geolocation=()",
        # STYLE_INLINE_XTERM_V1 (2026-12-02): xterm.js postavlja style atribute (redovi, kursor,
        "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob: data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    }


def device_auth_allowed(client_ip, host_ok, proxied=False, external=False):
    """DEVICE_AUTH_LOOPBACK_V1: device auto-auth is local-only by default.

    Returns (allowed, reason). Real loopback clients with a valid loopback Host are allowed
    (public desktop app). A non-external owner deployment may explicitly opt into private
    LAN/tailnet auto-auth with GAMA_DEVICE_AUTH_ALLOW_PRIVATE=1; external builds never allow it.
    """
    try:
        if not host_ok:
            return False, "device auth host validation failed"
        ip = str(client_ip or "")
        if not proxied and ip in ("127.0.0.1", "::1"):
            return True, "loopback"
        if external:
            return False, "device auth is only allowed from loopback"
        if str(os.environ.get("GAMA_DEVICE_AUTH_ALLOW_PRIVATE", "0")).strip().lower() in ("1", "true", "on", "yes"):
            if proxied:
                # DEVICE_AUTH_TRUSTED_PROXY_V1: only accept X-Forwarded-* from a trusted local
                # proxy socket; a remote client cannot spoof forwarding headers to mint a token.
                _trusted = set()
                for _tp in (os.environ.get("GAMA_DEVICE_AUTH_TRUSTED_PROXIES", "127.0.0.1,::1") or "").split(","):
                    if _tp.strip():
                        _trusted.add(_tp.strip())
                if ip in _trusted:
                    return True, "private-opt-in-proxy"
                return False, "device auth proxy headers from untrusted socket"
            a = ipaddress.ip_address(ip)
            if a.is_loopback or a.is_private or str(a).startswith("100."):
                return True, "private-opt-in"
        return False, "device auth is only allowed from loopback (private network requires GAMA_DEVICE_AUTH_ALLOW_PRIVATE=1)"
    except Exception:
        return False, "device auth policy error"
