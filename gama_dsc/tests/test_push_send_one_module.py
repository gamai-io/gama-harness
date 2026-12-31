"""Offline characterization tests for gama_push_send_one.push_send_one and its harness wrapper."""

import base64
import json
import sys
import types
import urllib.parse

import pytest

import gama_harness as g
import gama_push_send_one as gps


def b64u(value):
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


class FakeRequests:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def post(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if self.error is not None:
            raise self.error
        return self.response


class FakeResponse:
    def __init__(self, status_code):
        self.status_code = status_code


def make_crypto_material():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    ua_private = ec.generate_private_key(ec.SECP256R1())
    ua_public = ua_private.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    vapid_private = ec.generate_private_key(ec.SECP256R1())
    vapid_pem = vapid_private.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("ascii")
    vapid_public = vapid_private.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return (
        {"endpoint": "https://push.example.test/send", "keys": {
            "p256dh": b64u(ua_public), "auth": b64u(b"a" * 16)
        }},
        {"priv": vapid_pem, "pub": b64u(vapid_public), "sub": "mailto:test@example.test"},
    )


def make_harness(endpoint_ok=True, random_bytes=b"r" * 16):
    calls = []

    def endpoint_check(endpoint):
        calls.append(("endpoint", endpoint))
        return endpoint_ok

    namespace = types.SimpleNamespace(
        _b64u_dec=lambda value: base64.urlsafe_b64decode(str(value or "") + "=" * (-len(str(value or "")) % 4)),
        _b64u_enc=b64u,
        _push_endpoint_ok=endpoint_check,
        json=json,
        os=types.SimpleNamespace(urandom=lambda n: random_bytes),
    )
    namespace.calls = calls
    return namespace


def install_requests(monkeypatch, fake_requests):
    monkeypatch.setitem(sys.modules, "requests", fake_requests)


def test_valid_send_encrypts_signs_and_forwards(monkeypatch):
    sub, vapid = make_crypto_material()
    requests = FakeRequests(FakeResponse(201))
    install_requests(monkeypatch, requests)
    h = make_harness()
    split_calls = []
    real_urlsplit = urllib.parse.urlsplit

    def fake_urlsplit(value):
        split_calls.append(value)
        return real_urlsplit(value)

    monkeypatch.setattr(urllib.parse, "urlsplit", fake_urlsplit)

    result = gps.push_send_one(h, sub, {"title": "č", "n": 2}, vapid)

    assert result == (True, 201, "")
    assert h.calls == [("endpoint", sub["endpoint"])]
    assert split_calls == [sub["endpoint"]]
    assert len(requests.calls) == 1
    (endpoint,), kwargs = requests.calls[0]
    assert endpoint == sub["endpoint"]
    assert kwargs["timeout"] == 10 and kwargs["allow_redirects"] is False
    assert kwargs["headers"]["TTL"] == "86400"
    assert kwargs["headers"]["Content-Encoding"] == "aes128gcm"
    assert kwargs["headers"]["Content-Type"] == "application/octet-stream"
    assert kwargs["headers"]["Urgency"] == "normal"
    assert kwargs["headers"]["Authorization"].startswith("vapid t=")
    assert kwargs["headers"]["Authorization"].endswith(", k=" + vapid["pub"])
    assert kwargs["data"][:16] == b"r" * 16
    assert len(kwargs["data"]) > 16 + 4 + 1 + 65


@pytest.mark.parametrize("status, expected", [(200, True), (201, True), (202, True), (204, False), (410, False)])
def test_http_status_shapes(monkeypatch, status, expected):
    sub, vapid = make_crypto_material()
    requests = FakeRequests(FakeResponse(status))
    install_requests(monkeypatch, requests)

    assert gps.push_send_one(make_harness(), sub, "payload", vapid) == (expected, status, "")


@pytest.mark.parametrize("sub", [None, "subscription", 7, {}])
def test_invalid_subscription_shapes_fail_before_http(monkeypatch, sub):
    requests = FakeRequests(FakeResponse(200))
    install_requests(monkeypatch, requests)
    h = make_harness()

    with pytest.raises((ValueError, AttributeError)):
        gps.push_send_one(h, sub, None, {})
    assert requests.calls == []


def test_endpoint_validation_and_key_validation(monkeypatch):
    sub, vapid = make_crypto_material()
    requests = FakeRequests(FakeResponse(200))
    install_requests(monkeypatch, requests)

    with pytest.raises(ValueError, match="invalid or non-public push endpoint"):
        gps.push_send_one(make_harness(endpoint_ok=False), sub, {}, vapid)
    bad_keys = dict(sub, keys={"p256dh": "bad", "auth": "bad"})
    with pytest.raises(ValueError, match="invalid subscription keys"):
        gps.push_send_one(make_harness(), bad_keys, {}, vapid)
    assert requests.calls == []


@pytest.mark.parametrize("payload", [{"a": 1}, "text", None, [1, 2]])
def test_payload_variants_are_accepted(monkeypatch, payload):
    sub, vapid = make_crypto_material()
    requests = FakeRequests(FakeResponse(202))
    install_requests(monkeypatch, requests)

    assert gps.push_send_one(make_harness(), sub, payload, vapid) == (True, 202, "")
    assert requests.calls[0][1]["data"]


@pytest.mark.parametrize("vapid", [None, {}, {"priv": "not-pem", "pub": "p"}])
def test_vapid_variants_raise_after_validation(monkeypatch, vapid):
    sub, _ = make_crypto_material()
    requests = FakeRequests(FakeResponse(200))
    install_requests(monkeypatch, requests)

    with pytest.raises((AttributeError, TypeError, KeyError, ValueError)):
        gps.push_send_one(make_harness(), sub, {}, vapid)
    assert requests.calls == []


@pytest.mark.parametrize("error", [TimeoutError("slow"), OSError("offline")])
def test_http_errors_propagate_without_network_fallback(monkeypatch, error):
    sub, vapid = make_crypto_material()
    requests = FakeRequests(error=error)
    install_requests(monkeypatch, requests)

    with pytest.raises(type(error), match=str(error)):
        gps.push_send_one(make_harness(), sub, {}, vapid)
    assert len(requests.calls) == 1


def test_harness_wrapper_forwards_all_arguments_and_result(monkeypatch):
    seen = []
    sentinel = {"ok": True}

    def fake_core(harness, sub, payload_obj, vapid):
        seen.append((harness, sub, payload_obj, vapid))
        return sentinel

    monkeypatch.setattr(g, "_push_send_one_core", fake_core)
    sub, vapid = make_crypto_material()
    payload = {"x": None}

    assert g._push_send_one(sub, payload, vapid) is sentinel
    assert len(seen) == 1
    assert seen[0][0] is g
    assert seen[0][1:] == (sub, payload, vapid)


def test_harness_wrapper_preserves_none_result(monkeypatch):
    monkeypatch.setattr(g, "_push_send_one_core", lambda *args: None)
    assert g._push_send_one("sub", "payload", "vapid") is None
