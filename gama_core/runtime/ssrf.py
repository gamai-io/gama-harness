# -*- coding: utf-8 -*-
"""SSRF_GUARD_V2 extraction (from gama_harness.py): URL checks, allowlist, DNS pinning.

Pure security logic; gama_harness re-exports these functions for existing callers/tests.
Note: gama_harness keeps _ssrf_ok and _ssrf_pinned_get wrappers for monkeypatchability and
requests injection; patching gama_harness._ssrf_resolve/_ip_internal does not alter the
module-local calls inside gama_ssrf._ssrf_check.
"""
import os
import threading as _ssrf_thr

_SSRF_TLS = _ssrf_thr.local()

def _ssrf_allow_hosts():
    """SSRF_ALLOWLIST_V1: GAMA_SSRF_ALLOW_HOSTS (comma-separated) — exact host or suffix (e.g. .interna.lan)."""
    _raw = ""
    try:
        _raw = str(os.environ.get("GAMA_SSRF_ALLOW_HOSTS") or "")
    except Exception:
        _raw = ""
    _out = set()
    for _p in _raw.replace(";", ",").split(","):
        _h = _p.strip().strip("[]").strip(".").lower()
        if _h:
            _out.add(_h)
    return _out


def _ssrf_host_allowed(host):
    _h = str(host or "").strip().strip("[]").rstrip(".").lower()
    if not _h:
        return False
    for _a in _ssrf_allow_hosts():
        if _h == _a or _h.endswith("." + _a):
            return True
    return False


def _ssrf_strict():
    """SSRF_STRICT_V1 (2026-10-22): default STRICT (GAMA_SSRF_ALLOW_LOCAL=0)."""
    try:
        _v = str(os.environ.get("GAMA_SSRF_ALLOW_LOCAL", "0")).strip().lower()
    except Exception:
        _v = "0"
    return _v in ("0", "false", "off", "no", "")


def _ssrf_bad_name(host):
    """Blokiraj ocigledne lokalne/metadata nazive i wildcard-DNS servise (nip.io i sl.)."""
    _h = str(host or "").strip().strip("[]").rstrip(".").lower()
    if not _h:
        return True
    if _h in ("localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback",
              "metadata.google.internal", "metadata.goog", "instance-data", "kubernetes.default.svc"):
        return True
    for _suf in (".localhost", ".local", ".internal", ".localdomain", ".home.arpa"):
        if _h.endswith(_suf):
            return True
    for _d in ("nip.io", "sslip.io", "xip.io", "traefik.me", "lvh.me", "vcap.me", "localtest.me"):
        if _h == _d or _h.endswith("." + _d):
            return True
    return False


def _ssrf_resolve(host, port=None):
    """Resolve ALL A/AAAA (getaddrinfo normalizes decimal/hex/octal IPv4)."""
    import socket
    try:
        _infos = socket.getaddrinfo(str(host), port or None, proto=socket.IPPROTO_TCP)
    except Exception:
        return []
    _ips = []
    for _i in _infos or []:
        try:
            _ip = str((_i[4] or [""])[0]).split("%")[0]
        except Exception:
            continue
        if _ip and _ip not in _ips:
            _ips.append(_ip)
    return _ips


def _ip_internal(ip):
    import ipaddress
    try:
        _a = ipaddress.ip_address(str(ip).split("%")[0])
    except Exception:
        return True
    if _a.is_private or _a.is_loopback or _a.is_link_local or _a.is_reserved \
            or _a.is_multicast or _a.is_unspecified:
        return True
    if _a.version == 4 and _a in ipaddress.ip_network("127.0.0.0/10", strict=False):
        return True
    if _a.version == 4 and _a in ipaddress.ip_network("100.64.0.0/10", strict=False):
        return True
    if _a.version == 4 and _a in ipaddress.ip_network("169.254.0.0/16"):
        return True
    if _a.version == 6 and _a in ipaddress.ip_network("fc00::/7"):
        return True
    return False


def _ssrf_check(url):
    """SSRF_GUARD_V2: return (ok, reason, ips). Resolve-pin: all A/AAAA must be public."""
    try:
        from urllib.parse import urlparse, unquote
        _u = str(url or "").strip()
        _p = urlparse(_u)
        if _p.scheme not in ("http", "https"):
            return (False, "samo http/https", [])
        _host = unquote((_p.hostname or "")).strip()
        if not _host:
            return (False, "nema hosta", [])
        if _ssrf_host_allowed(_host):
            return (True, "allowlist", [])
        _strict = _ssrf_strict()
        if not _strict:
            _hl = _host.lower()
            if _hl == "metadata.google.internal" or _hl.startswith("169.254.") or _hl == "metadata.goog":
                return (False, "metadata/link-local", [])
            return (True, "legacy-allow-local", [])
        if _ssrf_bad_name(_host):
            return (False, "lokalni/metadata host", [])
        try:
            _port = _p.port
        except Exception:
            _port = None
        _ips = _ssrf_resolve(_host, _port)
        if not _ips:
            return (False, "dns nije razrijesio host", [])
        for _ip in _ips:
            if _ip_internal(_ip):
                return (False, "interna IP (%s)" % _ip, _ips)
        return (True, "", _ips)
    except Exception as _e:
        return (False, "ssrf greska: %s" % str(_e)[:120], [])


def _ssrf_ok(url):
    """SSRF_GUARD_V2: strict default; allowlist GAMA_SSRF_ALLOW_HOSTS."""
    return bool(_ssrf_check(url)[0])


# SSRF_PIN_V1 (2026-11-08): jedan resolve -> pin IP za stvarni connect (TOCTOU/DNS-rebind).

def _ssrf_pin_enter(host, ips):
    m = getattr(_SSRF_TLS, "map", None)
    if m is None:
        m = {}
        _SSRF_TLS.map = m
        _ssrf_pin_install()
    m[str(host or "").rstrip(".").lower()] = [str(x) for x in ips]


def _ssrf_pin_clear():
    try:
        _SSRF_TLS.map = None
    except Exception:
        pass


def _ssrf_pin_install():
    if getattr(_ssrf_pin_install, "done", False):
        return
    import socket as _sk
    _orig = _sk.getaddrinfo

    def _gai(host, port, family=0, type=0, proto=0, flags=0):
        m = getattr(_SSRF_TLS, "map", None) or {}
        ips = m.get(str(host or "").rstrip(".").lower())
        if not ips:
            return _orig(host, port, family, type, proto, flags)
        out = []
        for _ip in ips:
            if ":" in _ip:
                out.append((_sk.AF_INET6, type or _sk.SOCK_STREAM, proto or _sk.IPPROTO_TCP, "", (_ip, port or 0, 0, 0)))
            else:
                out.append((_sk.AF_INET, type or _sk.SOCK_STREAM, proto or _sk.IPPROTO_TCP, "", (_ip, port or 0)))
        return out

    _sk.getaddrinfo = _gai
    _ssrf_pin_install.done = True


def _ssrf_pinned_get(url, ips, **kw):
    """SSRF_PIN_V1: IP iz _ssrf_check se pinuje za connect; Host/SNI ostaju original."""
    from urllib.parse import urlparse
    _rq = kw.pop("_requests", None)
    if _rq is None:
        import requests as _rq
    _h = (urlparse(url).hostname or "").rstrip(".").lower()
    kw.setdefault("allow_redirects", False)
    if not ips or not _h:
        return _rq.get(url, **kw)
    _ssrf_pin_enter(_h, ips)
    try:
        return _rq.get(url, **kw)
    finally:
        _ssrf_pin_clear()
