"""Offline characterization tests for gama_push_endpoint_ok and its harness wrapper."""
import socket
import types

import pytest

import gama_push_endpoint_ok as m
import gama_harness as g

NS = types.SimpleNamespace()


def _fake_dns(mapping=None, default="93.184.216.34", calls=None):
    def fake(host, port, *a, **k):
        if calls is not None:
            calls.append((host, port))
        addr = (mapping or {}).get(host, default)
        if isinstance(addr, Exception):
            raise addr
        if addr is None:
            return []
        addrs = addr if isinstance(addr, list) else [addr]
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (a_, port)) for a_ in addrs]
    return fake


@pytest.fixture(autouse=True)
def dns(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns())


@pytest.mark.parametrize("ep", [
    "https://push.example.com/path",
    "https://push.example.com",
    "https://push.example.com:8443/x?y=1#z",
    "HTTPS://PUSH.EXAMPLE.COM/Path",
    "  https://push.example.com/  ",
    "https://push.example.com./",
    "https://münchen.example/",
])
def test_allowed(ep):
    assert m.push_endpoint_ok(NS, ep) is True


@pytest.mark.parametrize("ep", [
    "http://push.example.com/",
    "ftp://push.example.com/",
    "//push.example.com/",
    "push.example.com",
    "https://",
    "https:///path",
    "https://user@push.example.com/",
    "https://user:pw@push.example.com/",
    "https://:pw@push.example.com/",
    "https://push.example.com:0/",
    "https://push.example.com:99999/",
    "https://push.example.com:abc/",
    "",
    "   ",
    None,
    0,
    False,
    "https://" + "a" * 2050,
])
def test_blocked_shapes(ep):
    assert m.push_endpoint_ok(NS, ep) is False


@pytest.mark.parametrize("ip", [
    "127.0.0.1", "10.0.0.5", "192.168.1.1", "172.16.0.1", "169.254.169.254",
    "0.0.0.0", "224.0.0.1", "240.0.0.1", "::1", "fe80::1", "fc00::1", "::",
    "ff02::1",
])
def test_blocked_resolved_addresses(monkeypatch, ip):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(default=ip))
    assert m.push_endpoint_ok(NS, "https://push.example.com/") is False


def test_any_bad_address_blocks(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(default=["93.184.216.34", "10.0.0.1"]))
    assert m.push_endpoint_ok(NS, "https://push.example.com/") is False


def test_zone_id_stripped(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(default="fe80::1%eth0"))
    assert m.push_endpoint_ok(NS, "https://push.example.com/") is False


def test_public_ipv6_ok(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(default="2606:4700::1111"))
    assert m.push_endpoint_ok(NS, "https://[2606:4700::1111]/") is True


@pytest.mark.parametrize("ep", [
    "https://localhost/", "https://127.0.0.1/", "https://[::1]/", "https://10.0.0.1/",
    "https://192.168.0.1:8443/",
])
def test_literal_private_hosts_blocked(monkeypatch, ep):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(mapping={
        "localhost": "127.0.0.1", "127.0.0.1": "127.0.0.1", "::1": "::1",
        "10.0.0.1": "10.0.0.1", "192.168.0.1": "192.168.0.1"}))
    assert m.push_endpoint_ok(NS, ep) is False


def test_dns_failure_and_empty(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(default=OSError("nx")))
    assert m.push_endpoint_ok(NS, "https://push.example.com/") is False
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(default=None))
    assert m.push_endpoint_ok(NS, "https://push.example.com/") is False


def test_bad_address_string_returns_false(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(default="not-an-ip"))
    assert m.push_endpoint_ok(NS, "https://push.example.com/") is False


def test_host_normalised_and_port_passed(monkeypatch):
    calls = []
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns(calls=calls))
    m.push_endpoint_ok(NS, "HTTPS://Push.Example.COM.:8443/")
    m.push_endpoint_ok(NS, "https://push.example.com/")
    assert calls == [("push.example.com", 8443), ("push.example.com", 443)]


def test_non_str_stringified():
    class E:
        def __str__(self):
            return "https://push.example.com/"
    assert m.push_endpoint_ok(NS, E()) is True
    assert m.push_endpoint_ok(NS, ["x"]) is False
    assert m.push_endpoint_ok(NS, {}) is False


def test_harness_namespace_unused():
    assert m.push_endpoint_ok(None, "https://push.example.com/") is True


def test_result_is_strict_bool():
    for ep in ("https://push.example.com/", "http://x/", None):
        assert type(m.push_endpoint_ok(NS, ep)) is bool


def test_wrapper_forwards_harness_module(monkeypatch):
    seen = []

    def fake(h, ep):
        seen.append((h, ep))
        return "sentinel"

    monkeypatch.setattr(g, "_push_endpoint_ok_core", fake)
    assert g._push_endpoint_ok("https://x/") == "sentinel"
    assert seen[0][0] is g and seen[0][1] == "https://x/"


def test_wrapper_real_behavior():
    assert g._push_endpoint_ok("https://push.example.com/") is True
    assert g._push_endpoint_ok("http://push.example.com/") is False
    assert g._push_endpoint_ok(None) is False
