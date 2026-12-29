"""Native MCP registry wiring into stdio default_servers/remote_servers."""
import json

import gama_mcp_stdio as ms


def test_default_servers_merges_registry_local_and_extra_wins(tmp_path, monkeypatch):
    reg = tmp_path / "mcp_servers.json"
    reg.write_text(json.dumps({"servers": {
        "local1": {"type": "local", "command": ["python3", "a.py"], "environment": {"A": "1"}, "enabled": True},
        "disabled": {"type": "local", "command": ["python3", "b.py"], "enabled": False},
        "remote1": {"type": "remote", "url": "https://mcp.example.com/mcp", "transport": "streamable-http", "enabled": True},
        "remote_off": {"type": "remote", "url": "https://mcp2.example.com/mcp", "enabled": False},
        "local_env": {"type": "local", "command": ["python3", "reg.py"], "enabled": True},
    }}), encoding="utf-8")
    monkeypatch.setenv("GAMA_MCP_SERVERS_PATH", str(reg))
    monkeypatch.setenv("GAMA_EXTRA_MCP", json.dumps([
        {"name": "local_env", "command": ["python3", "extra.py"], "environment": {"E": "2"}},
        {"name": "extra_only", "command": ["python3", "x.py"]},
    ]))
    srv = ms.default_servers()
    assert srv["local1"] == (["python3", "a.py"], {"A": "1"})
    assert srv["local_env"] == (["python3", "extra.py"], {"E": "2"})
    assert "extra_only" in srv
    assert "disabled" not in srv
    assert "remote1" not in srv and "remote2" not in srv

    rem = ms.remote_servers()
    assert "remote1" in rem and rem["remote1"]["url"] == "https://mcp.example.com/mcp"
    assert "remote_off" not in rem
    assert "local1" not in rem


def test_default_servers_tolerates_bad_registry(tmp_path, monkeypatch):
    reg = tmp_path / "mcp_servers.json"
    reg.write_text("{broken", encoding="utf-8")
    monkeypatch.setenv("GAMA_MCP_SERVERS_PATH", str(reg))
    monkeypatch.delenv("GAMA_EXTRA_MCP", raising=False)
    assert ms.default_servers() == {}
    assert ms.remote_servers() == {}
