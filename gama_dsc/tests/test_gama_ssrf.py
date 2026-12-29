"""Legacy SSRF guard and pinning checks."""
import socket

import pytest

import gama_harness as g
import gama_ssrf as ss


def test_reexports_and_ssrf_ok_respects_monkeypatch(monkeypatch):
    assert g._ssrf_check is ss._ssrf_check
    assert g._ssrf_resolve is ss._ssrf_resolve
    assert g._ip_internal is ss._ip_internal
    monkeypatch.setattr(ss, "_ssrf_resolve", lambda host, port=None: ["93.184.216.34"])
    assert g._ssrf_ok("https://x.test") is True
    monkeypatch.setattr(g, "_ssrf_check", lambda url: (False, "blocked", []))
    assert g._ssrf_ok("https://x.test") is False


def test_ssrf_check_matrix(monkeypatch):
    monkeypatch.delenv("GAMA_SSRF_ALLOW_HOSTS", raising=False)
    monkeypatch.delenv("GAMA_SSRF_ALLOW_LOCAL", raising=False)
    assert ss._ssrf_check("ftp://example.com")[0] is False
    assert ss._ssrf_check("http://")[0] is False
    assert ss._ssrf_check("http://localhost/")[0] is False
    assert ss._ssrf_check("http://169.254.169.254/latest/meta-data/")[0] is False
    assert ss._ssrf_check("http://metadata.google.internal/")[0] is False
    assert ss._ssrf_check("http://127.0.0.1.nip.io/")[0] is False
    monkeypatch.setattr(ss, "_ssrf_resolve", lambda host, port=None: [])
    assert ss._ssrf_check("https://example.com")[0] is False
    monkeypatch.setattr(ss, "_ssrf_resolve", lambda host, port=None: ["127.0.0.1"])
    assert ss._ssrf_check("https://example.com")[0] is False
    monkeypatch.setattr(ss, "_ssrf_resolve", lambda host, port=None: ["93.184.216.34", "10.0.0.5"])
    assert ss._ssrf_check("https://example.com")[0] is False
    monkeypatch.setattr(ss, "_ssrf_resolve", lambda host, port=None: ["93.184.216.34"])
    ok, why, ips = ss._ssrf_check("https://example.com/path")
    assert ok is True and why == "" and ips == ["93.184.216.34"]


def test_ssrf_allowlist_and_ip_internal(monkeypatch):
    monkeypatch.setenv("GAMA_SSRF_ALLOW_HOSTS", "internal.example,.corp.lan")
    assert ss._ssrf_host_allowed("internal.example") is True
    assert ss._ssrf_host_allowed("a.internal.example") is True
    assert ss._ssrf_host_allowed("unknown.example") is False
    assert ss._ssrf_check("http://internal.example/x")[0] is True
    monkeypatch.setenv("GAMA_SSRF_ALLOW_LOCAL", "1")
    assert ss._ssrf_strict() is False
    assert ss._ssrf_check("http://10.1.2.3/")[0] is True
    assert ss._ssrf_check("http://169.254.169.254/")[0] is False
    for ip in ("127.0.0.1", "10.0.0.1", "192.168.1.1", "169.254.1.1", "100.64.0.1",
               "::1", "fc00::1", "not-an-ip"):
        assert ss._ip_internal(ip) is True, ip
    assert ss._ip_internal("93.184.216.34") is False


def test_ssrf_pin_install_and_pinned_get(monkeypatch):
    old_gai = socket.getaddrinfo
    old_done = getattr(ss._ssrf_pin_install, "done", False)
    fake_orig_calls = []
    def fake_gai(host, port, family=0, type=0, proto=0, flags=0):
        fake_orig_calls.append(host)
        return [("orig",)]
    try:
        socket.getaddrinfo = fake_gai
        if hasattr(ss._ssrf_pin_install, "done"):
            delattr(ss._ssrf_pin_install, "done")
        ss._ssrf_pin_enter("pin.example", ["93.184.216.34"])
        out = socket.getaddrinfo("pin.example", 80)
        assert out and out[0][4][0] == "93.184.216.34"
        assert socket.getaddrinfo("other.example", 80) == [("orig",)]
        ss._ssrf_pin_clear()
        assert socket.getaddrinfo("pin.example", 80) == [("orig",)]
    finally:
        socket.getaddrinfo = old_gai
        if old_done:
            ss._ssrf_pin_install.done = True
        elif hasattr(ss._ssrf_pin_install, "done"):
            delattr(ss._ssrf_pin_install, "done")
        ss._ssrf_pin_clear()

    seen = {}
    class FakeReq:
        def get(self, url, **kw):
            seen["url"] = url
            seen["kw"] = dict(kw)
            return "resp"
    r = ss._ssrf_pinned_get("https://pin.test/x", ["93.184.216.34"], _requests=FakeReq())
    assert r == "resp" and seen["kw"]["allow_redirects"] is False
    assert getattr(ss._SSRF_TLS, "map", None) is None
