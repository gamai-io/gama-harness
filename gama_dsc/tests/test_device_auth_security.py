# -*- coding: utf-8 -*-
"""DEVICE_AUTH_LOOPBACK_V1 + hash-only UI token security tests."""
import json
import pathlib
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import gama_harness as g

ROOT = pathlib.Path(__file__).resolve().parents[2]


def test_device_auth_policy_loopback_and_private_opt_in(monkeypatch):
    monkeypatch.delenv("GAMA_DEVICE_AUTH_ALLOW_PRIVATE", raising=False)
    assert g._device_auth_allowed("127.0.0.1", True, False, False)[0] is True
    assert g._device_auth_allowed("::1", True, False, True)[0] is True
    assert g._device_auth_allowed("127.0.0.1", True, True, False)[0] is False
    assert g._device_auth_allowed("192.168.1.5", True, False, False)[0] is False
    assert g._device_auth_allowed("100.106.202.123", True, False, False)[0] is False
    monkeypatch.setenv("GAMA_DEVICE_AUTH_ALLOW_PRIVATE", "1")
    assert g._device_auth_allowed("192.168.1.5", True, False, False)[0] is True
    assert g._device_auth_allowed("100.106.202.123", True, False, False)[0] is True
    assert g._device_auth_allowed("127.0.0.1", True, True, False)[0] is True
    # remote client cannot spoof X-Forwarded-* to use the proxy branch
    assert g._device_auth_allowed("192.168.1.5", True, True, False)[0] is False
    assert g._device_auth_allowed("100.106.202.123", True, True, False)[0] is False
    # trusted proxy allowlist opt-in can include a non-loopback proxy socket
    monkeypatch.setenv("GAMA_DEVICE_AUTH_TRUSTED_PROXIES", "10.0.0.2")
    assert g._device_auth_allowed("10.0.0.2", True, True, False)[0] is True
    monkeypatch.delenv("GAMA_DEVICE_AUTH_TRUSTED_PROXIES")
    # external builds never allow private/LAN auto-auth, even with the env flag
    assert g._device_auth_allowed("192.168.1.5", True, False, True)[0] is False
    assert g._device_auth_allowed("100.106.202.123", True, False, True)[0] is False
    assert g._device_auth_allowed("127.0.0.1", True, True, True)[0] is False
    # bad Host always denied
    assert g._device_auth_allowed("127.0.0.1", False, False, False)[0] is False
    assert g._device_auth_allowed("bad", True, False, False)[0] is False


def test_device_auth_loopback_ttl_and_scopes(monkeypatch):
    monkeypatch.setitem(g.CONFIG, "token", "tok")
    monkeypatch.setenv("GAMA_PROFILE", "external")
    seen = {}
    monkeypatch.setattr(g, "_eph_issue", lambda sid, scopes=None, ttl=43200.0: (
        seen.update({"sid": sid, "scopes": scopes, "ttl": ttl}) or "ephtok123"))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), g.HarnessHandler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        req = urllib.request.Request("http://127.0.0.1:%d/device/auth?did=test1" % port, method="GET")
        with urllib.request.urlopen(req, timeout=10) as r:
            out = json.loads(r.read().decode("utf-8"))
        assert out["ok"] is True and out["token"] == "ephtok123"
        assert out["ttl_s"] == 43200
        assert seen["ttl"] == 43200.0 and seen["sid"] == "local-user"
        assert {"read", "chat", "write", "admin", "approvals"} <= set(seen["scopes"])
    finally:
        srv.shutdown(); srv.server_close(); th.join(timeout=3)


def test_ui_token_is_fragment_only_and_referrer_policy():
    app = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
    assert 'searchParams.get("token")' not in app
    assert 'hp.get("token")' in app and 'String(u.hash || "")' in app
    html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
    assert "/ui#token=..." in html
    assert "/ui?token=" not in html and "/ui?token=" not in app
    hdr = g._security_headers()
    assert hdr.get("Referrer-Policy") == "no-referrer"
