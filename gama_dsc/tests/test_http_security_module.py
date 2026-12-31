# -*- coding: utf-8 -*-
"""gama_http_security module extraction tests (stdlib only, parity with harness aliases)."""
import ast
import pathlib
import sys

import gama_harness as g
import gama_http_security as h

ROOT = pathlib.Path(__file__).resolve().parents[2]


def test_module_imports_stdlib_only():
    src = (ROOT / "gama_core" / "security" / "http_security.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mods.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                mods.add("." * node.level + (node.module or ""))
            elif node.module:
                mods.add(node.module.split(".")[0])
    assert mods <= set(sys.stdlib_module_names), mods - set(sys.stdlib_module_names)


def test_security_headers_exact_and_alias():
    expected = {
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "X-Frame-Options": "DENY",
        "Permissions-Policy": "camera=(self), microphone=(self), geolocation=()",
        "Content-Security-Policy": (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; media-src 'self' blob: data:; connect-src 'self'; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        ),
    }
    hdr = h.security_headers()
    assert hdr == expected
    assert set(hdr) == {
        "X-Content-Type-Options",
        "Referrer-Policy",
        "X-Frame-Options",
        "Permissions-Policy",
        "Content-Security-Policy",
    }
    assert "default-src 'self'" in hdr["Content-Security-Policy"]
    assert hdr["Referrer-Policy"] == "no-referrer"
    # Harness aliases must still resolve and behave identically (fresh dict each call).
    assert g._security_headers is h.security_headers
    assert g._security_headers() == expected
    assert g._security_headers() is not g._security_headers()


def test_device_auth_allowed_parity_and_policy(monkeypatch):
    assert g._device_auth_allowed is h.device_auth_allowed
    monkeypatch.delenv("GAMA_DEVICE_AUTH_ALLOW_PRIVATE", raising=False)
    monkeypatch.delenv("GAMA_DEVICE_AUTH_TRUSTED_PROXIES", raising=False)
    for fn in (h.device_auth_allowed, g._device_auth_allowed):
        # loopback allowed by default (even external, non-proxied)
        assert fn("127.0.0.1", True, False, False) == (True, "loopback")
        assert fn("::1", True, False, True) == (True, "loopback")
        # proxied loopback denied without private opt-in
        assert fn("127.0.0.1", True, True, False)[0] is False
        # private / tailnet denied by default
        assert fn("192.168.1.5", True, False, False)[0] is False
        assert fn("100.106.202.123", True, False, False)[0] is False
    monkeypatch.setenv("GAMA_DEVICE_AUTH_ALLOW_PRIVATE", "1")
    for fn in (h.device_auth_allowed, g._device_auth_allowed):
        assert fn("192.168.1.5", True, False, False) == (True, "private-opt-in")
        assert fn("100.106.202.123", True, False, False) == (True, "private-opt-in")
        # default trusted proxies are 127.0.0.1,::1
        assert fn("127.0.0.1", True, True, False) == (True, "private-opt-in-proxy")
        assert fn("::1", True, True, False) == (True, "private-opt-in-proxy")
        # remote client cannot spoof X-Forwarded-* to use the proxy branch
        assert fn("192.168.1.5", True, True, False)[0] is False
        assert fn("100.106.202.123", True, True, False)[0] is False
    # trusted proxy allowlist opt-in can include a non-loopback proxy socket
    monkeypatch.setenv("GAMA_DEVICE_AUTH_TRUSTED_PROXIES", "10.0.0.2")
    assert h.device_auth_allowed("10.0.0.2", True, True, False) == (True, "private-opt-in-proxy")
    assert g._device_auth_allowed("10.0.0.2", True, True, False) == (True, "private-opt-in-proxy")
    monkeypatch.delenv("GAMA_DEVICE_AUTH_TRUSTED_PROXIES", raising=False)
    # external builds never allow private/LAN auto-auth, even with the env flag
    for fn in (h.device_auth_allowed, g._device_auth_allowed):
        assert fn("192.168.1.5", True, False, True)[0] is False
        assert fn("100.106.202.123", True, False, True)[0] is False
        assert fn("127.0.0.1", True, True, True)[0] is False
        # bad Host / malformed IP always denied
        assert fn("127.0.0.1", False, False, False)[0] is False
        assert fn("bad", True, False, False)[0] is False
