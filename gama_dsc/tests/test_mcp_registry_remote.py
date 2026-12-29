"""MCP registry Slice 1: OAuth schema parity, transport/headers, SSRF URL policy, mcp_add wiring."""
import json

import pytest

import gama_harness as g
import gama_mcp_native as native
import gama_mcp_oauth as moauth
import gama_mcp_scopes as mscopes
import gama_ssrf


@pytest.fixture(autouse=True)
def _public_dns(monkeypatch):
    monkeypatch.setattr(gama_ssrf, "_ssrf_resolve", lambda host, port=None: ["93.184.216.34"])
    monkeypatch.delenv("GAMA_MCP_ALLOW_LOOPBACK", raising=False)
    monkeypatch.delenv("GAMA_SSRF_ALLOW_HOSTS", raising=False)


def test_oauth_schema_parity_with_oauth_module(tmp_path, monkeypatch):
    monkeypatch.setenv("MCP_TOKEN_X", "secret-value")
    oauth_cfg = {
        "authorization_endpoint": "https://id.example.com/authorize",
        "token_endpoint": "https://id.example.com/token",
        "client_id": "client-123",
        "client_secret_ref": "env:MCP_TOKEN_X",
        "token_auth_method": "client_secret_post",
        "scopes": ["read", "write"],
        "redirect_uri": "http://127.0.0.1:9000/cb",
        "audience": "https://api.example.com",
        "resource": "https://api.example.com/mcp",
    }
    clean = native._validate_oauth(oauth_cfg)
    assert clean["authorization_endpoint"] == oauth_cfg["authorization_endpoint"]
    assert clean["client_secret_ref"] == "env:MCP_TOKEN_X"
    with pytest.raises(native.NativeError):
        native._validate_oauth({"client_secret": "literal-secret"})
    with pytest.raises(native.NativeError):
        native._validate_oauth({"client_secret_ref": "env:ANTHROPIC_API_KEY"})
    with pytest.raises(native.NativeError):
        native._validate_oauth({"authorization_endpoint": "http://example.com/x"})
    with pytest.raises(native.NativeError):
        native._validate_oauth({"token_auth_method": "bogus"})

    reg = tmp_path / "mcp_servers.json"
    res = native.add("oauthsrv", type="remote", url="https://mcp.example.com/mcp",
                     oauth=oauth_cfg, path=str(reg))
    assert res["ok"] is True
    cfg = moauth._load_config("oauthsrv", path=str(reg))
    assert cfg["client_id"] == "client-123"
    assert cfg["authorize_url"] == "https://id.example.com/authorize"


def test_transport_headers_roundtrip_and_masks(tmp_path):
    reg = tmp_path / "mcp_servers.json"
    r = native.add("rem", type="remote", url="https://mcp.example.com/mcp",
                   transport="sse", headers={"Authorization": "env:MCP_TOKEN_X",
                                             "X-Trace": "vault:trace.txt"}, path=str(reg))
    assert r["ok"] is True
    assert r["server"]["transport"] == "sse"
    assert r["server"]["header_keys"] == ["Authorization", "X-Trace"]
    assert "env:MCP_TOKEN_X" not in json.dumps(r)
    listed = native.list_servers(path=str(reg))
    row = [x for x in listed["servers"] if x["name"] == "rem"][0]
    assert row["valid"] is True and row["transport"] == "sse"
    with pytest.raises(native.NativeError):
        native.add("badtr", type="remote", url="https://mcp.example.com/mcp",
                   transport="websocket", path=str(reg))
    with pytest.raises(native.NativeError):
        native.add("badhdr", type="remote", url="https://mcp.example.com/mcp",
                   headers={"Authorization": "Bearer literal"}, path=str(reg))
    with pytest.raises(native.NativeError):
        native.add("badhdr2", type="remote", url="https://mcp.example.com/mcp",
                   headers={"Bad Header": "env:MCP_TOKEN_X"}, path=str(reg))
    with pytest.raises(native.NativeError):
        native.add("badcmd", type="remote", url="https://mcp.example.com/mcp",
                   command=["python3", "x.py"], path=str(reg))


def test_url_ssrf_policy_matrix(monkeypatch):
    assert native._safe_url("https://mcp.example.com/mcp") is True
    for bad in ("https://127.0.0.1/x", "https://169.254.169.254/latest", "https://10.0.0.1/mcp",
                "https://[::1]/mcp", "http://example.com/mcp", "https://user:pw@example.com/mcp",
                "https://foo.local/mcp", "https://1.2.3.4.nip.io/mcp"):
        assert native._safe_url(bad) is False, bad
    assert native._safe_url("http://localhost:9000/mcp") is False
    assert native._safe_url("http://localhost:9000/mcp", allow_loopback_http=True) is True
    monkeypatch.setattr(gama_ssrf, "_ssrf_resolve", lambda host, port=None: ["10.0.0.5"])
    assert native._safe_url("https://mcp.example.com/mcp") is False
    monkeypatch.setenv("GAMA_SSRF_ALLOW_HOSTS", ".internal.lan")
    assert native._safe_url("https://mcp.internal.lan/mcp") is True


def test_scopes_transport_headers_parity():
    raw = {"type": "remote", "url": "https://mcp.example.com/mcp", "transport": "sse",
           "headers": {"Authorization": "env:MCP_TOKEN_X"}}
    ent = mscopes._validate_entry("s", raw)
    assert ent["transport"] == "sse" and ent["headers"] == {"Authorization": "env:MCP_TOKEN_X"}
    with pytest.raises(mscopes.ScopesError):
        mscopes._validate_entry("s", dict(raw, transport="bogus"))
    with pytest.raises(mscopes.ScopesError):
        mscopes._validate_entry("s", dict(raw, headers={"Authorization": "Bearer x"}))
    with pytest.raises(mscopes.ScopesError):
        mscopes._validate_entry("s", dict(raw, url="https://127.0.0.1/mcp"))


def test_harness_mcp_add_forwards_fields(monkeypatch):
    captured = {}

    def fake_add(*a, **k):
        captured.update(k)
        return {"ok": True}

    monkeypatch.setattr(native, "add", fake_add)
    r = g._mcp_add({"name": "n1", "confirm": True, "type": "remote",
                    "url": "https://mcp.example.com/mcp", "transport": "sse",
                    "headers": {"Authorization": "env:MCP_TOKEN_X"},
                    "oauth": {"authorization_endpoint": "https://id.example.com/a"}})
    assert r["ok"] is True
    assert captured.get("transport") == "sse"
    assert captured.get("headers") == {"Authorization": "env:MCP_TOKEN_X"}
    assert captured.get("oauth", {}).get("authorization_endpoint") == "https://id.example.com/a"
    r2 = g._mcp_add({"name": "n2", "url": "https://mcp.example.com/mcp"})
    assert r2.get("ok") is False and "confirm" in r2.get("err", "")
