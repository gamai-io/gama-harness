"""Provider settings: per-provider stored-key test action + settings details fields (HTTP)."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


PROVS = [
    {"name": "main", "base": "https://api.example.test/v1", "key": "sk-test-1234567890abcdef",
     "model": "m1", "tier": "main", "api": "anthropic", "enabled": True},
    {"name": "off", "base": "https://api2.example.test/v1", "key": "sk-test-abcdef1234567890",
     "model": "m2", "tier": "small", "api": "gemini", "enabled": False},
]


@pytest.fixture
def prov_server(tmp_path, monkeypatch):
    monkeypatch.setitem(g.CONFIG, "token", "tok")
    pfile = tmp_path / "providers.json"
    pfile.write_text(json.dumps(PROVS), encoding="utf-8")
    monkeypatch.setattr(g, "_provider_file_path", lambda: str(pfile))
    monkeypatch.setattr(g, "_provider_validate_url", lambda b: (str(b).rstrip("/"), None) if str(b or "").strip() else ("", "Base URL is required."))
    monkeypatch.setattr(g, "_provider_base_local", lambda b: False)
    monkeypatch.setattr(g, "PROVIDERS", [dict(x) for x in PROVS])
    srv = ThreadingHTTPServer(("127.0.0.1", 0), g.HarnessHandler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        yield port, pfile
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=3)


def _req(port, path, method="GET", body=None, token="tok"):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"X-Token": token}
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data,
                                 headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def _err(port, path, method="GET", body=None, token="tok"):
    with pytest.raises(urllib.error.HTTPError) as ei:
        _req(port, path, method=method, body=body, token=token)
    return ei.value.code, json.loads(ei.value.read().decode("utf-8"))


def test_provider_settings_state_has_details(prov_server):
    port, _pfile = prov_server
    st = _req(port, "/settings/providers")
    assert st.get("ok") is True
    provs = st.get("providers") or []
    assert len(provs) == 2
    main = provs[0]
    assert main["name"] == "main" and main["tier"] == "main"
    assert main["api"] == "anthropic" and main["enabled"] is True
    assert main["key_set"] is True and main["active"] is True
    assert main["base"] == "https://api.example.test/v1" and main["model"] == "m1"
    off = provs[1]
    assert off["name"] == "off" and off["tier"] == "small"
    assert off["api"] == "gemini" and off["enabled"] is False
    assert off["key_set"] is True and off["active"] is False
    act = st.get("active") or {}
    assert act.get("name") == "main" and act.get("api") == "anthropic"


def test_provider_test_action_uses_stored_key_and_base(prov_server, monkeypatch):
    port, _pfile = prov_server
    seen = {}

    def fake_test(base, key, model, timeout=12, api="openai"):
        seen.update({"base": base, "key": key, "model": model, "api": api})
        return {"ok": True, "status": 200, "models": [model]}

    monkeypatch.setattr(g, "_provider_test_connection", fake_test)
    r = _req(port, "/settings/providers", "POST", {"action": "test", "name": "main"})
    assert r.get("ok") is True and r.get("models") == ["m1"]
    assert seen["base"] == "https://api.example.test/v1"
    assert seen["model"] == "m1"
    assert seen["key"] == "sk-test-1234567890abcdef"
    assert seen["api"] == "anthropic"
    # explicit api override works
    _req(port, "/settings/providers", "POST", {"action": "test", "name": "off", "api": "openai"})
    assert seen["api"] == "openai" and seen["model"] == "m2"
    assert seen["base"] == "https://api2.example.test/v1"
    # provider test failure returns 400 with err
    monkeypatch.setattr(g, "_provider_test_connection",
                        lambda *a, **k: {"ok": False, "err": "Authentication failed (HTTP 401). Check the API key."})
    code, er = _err(port, "/settings/providers", "POST", {"action": "test", "name": "main"})
    assert code == 400 and er.get("ok") is False and "Authentication failed" in er.get("err", "")
    # unknown provider with no base/model -> validation error 400
    code, er = _err(port, "/settings/providers", "POST", {"action": "test", "name": "no-such"})
    assert code == 400 and "Base URL" in er.get("err", "")
    # auth
    code, er = _err(port, "/settings/providers", "GET", token="bad")
    assert code == 401
    code, er = _err(port, "/settings/providers", "POST", {"action": "test", "name": "main"}, token="bad")
    assert code == 401


def test_settings_never_returns_provider_keys(prov_server):
    port, _pfile = prov_server
    st = _req(port, "/settings/providers")
    blob = json.dumps(st)
    for secret in ("sk-test-1234567890abcdef", "sk-test-abcdef1234567890"):
        assert secret not in blob
    for p in st.get("providers") or []:
        assert "key" not in p
    assert "key" not in (st.get("active") or {})
    assert "key" not in (st.get("env") or {})
