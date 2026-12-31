"""Offline characterization tests for gama_mcp_project and its harness wrapper."""
import json
import os
import types

import gama_mcp_project as m
import gama_harness as g


def _ns(add=None):
    calls = []

    def _mcp_add(a):
        calls.append(a)
        return add(a) if add else {"ok": True, "added": a["name"]}

    return types.SimpleNamespace(_mcp_add=_mcp_add, json=json, os=os), calls


def _write(path, data):
    os.makedirs(os.path.dirname(str(path)), exist_ok=True)
    with open(str(path), "w", encoding="utf-8") as f:
        f.write(data if isinstance(data, str) else json.dumps(data))


SERVERS = {"mcpServers": {
    "a": {"command": "npx", "args": ["-y", "pkg"], "env": {"K": "v"}},
    "b": {"url": "http://x/sse"},
    "c": {"command": ["py", "s.py"], "type": "stdio"},
    "d": "junk",
}}


def test_no_config_for_various_args(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_PROJECT_DIR", str(tmp_path))
    ns, _ = _ns()
    for a in (None, {}, "str", 5, {"project": "  "}):
        r = m.mcp_project(ns, a)
        assert r["ok"] is False
        assert r["err"] == "no .mcp.json in project: %s" % tmp_path


def test_cwd_fallback(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_PROJECT_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    ns, _ = _ns()
    assert m.mcp_project(ns, None)["err"].endswith(os.getcwd())


def test_list_servers_shapes(tmp_path):
    _write(tmp_path / ".mcp.json", SERVERS)
    ns, calls = _ns()
    r = m.mcp_project(ns, {"project": str(tmp_path)})
    assert r["ok"] and r["count"] == 4 and r["path"] == str(tmp_path / ".mcp.json")
    s = {x["name"]: x for x in r["servers"]}
    assert s["a"] == {"name": "a", "type": "stdio", "command": "npx", "args": ["-y", "pkg"], "url": None}
    assert s["b"]["type"] == "url" and s["b"]["url"] == "http://x/sse"
    assert s["d"] == {"name": "d", "type": "stdio", "command": None, "args": None, "url": None}
    assert "hint" in r and calls == []


def test_candidate_order_and_alt_keys(tmp_path):
    _write(tmp_path / "mcp.json", {"servers": {"z": {}}})
    ns, _ = _ns()
    r = m.mcp_project(ns, {"project": str(tmp_path), "action": " LIST "})
    assert r["path"] == str(tmp_path / "mcp.json") and r["servers"][0]["name"] == "z"
    _write(tmp_path / ".gama" / "mcp.json", {"mcp": {"y": {}}})
    r = m.mcp_project(ns, {"project": str(tmp_path)})
    assert r["path"] == str(tmp_path / ".gama" / "mcp.json")
    _write(tmp_path / ".mcp.json", {"mcpServers": {"x": {}}})
    r = m.mcp_project(ns, {"project": str(tmp_path)})
    assert r["path"] == str(tmp_path / ".mcp.json") and r["servers"][0]["name"] == "x"


def test_invalid_json_and_non_dict_servers(tmp_path):
    _write(tmp_path / ".mcp.json", "{bad")
    ns, _ = _ns()
    r = m.mcp_project(ns, {"project": str(tmp_path)})
    assert r["ok"] is False and r["err"].startswith("neispravan JSON:")
    assert r["path"] == str(tmp_path / ".mcp.json")
    _write(tmp_path / ".mcp.json", {"mcpServers": ["x"]})
    r = m.mcp_project(ns, {"project": str(tmp_path)})
    assert r["ok"] and r["count"] == 0 and r["servers"] == []


def test_non_dict_json_root_is_caught(tmp_path):
    _write(tmp_path / ".mcp.json", [1])
    ns, _ = _ns()
    r = m.mcp_project(ns, {"project": str(tmp_path)})
    assert r["ok"] is False and r["err"].startswith("mcp_project:")


def test_add_validation(tmp_path):
    _write(tmp_path / ".mcp.json", SERVERS)
    ns, calls = _ns()
    p = str(tmp_path)
    r = m.mcp_project(ns, {"project": p, "action": "add"})
    assert r["ok"] is False and "no server ''" in r["err"] and r["available"] == ["a", "b", "c", "d"]
    r = m.mcp_project(ns, {"project": p, "action": "add", "name": "nope"})
    assert "no server 'nope'" in r["err"]
    r = m.mcp_project(ns, {"project": p, "action": "add", "name": "a"})
    assert r["ok"] is False and "confirm=true" in r["err"]
    assert calls == []


def test_add_forwards_to_mcp_add(tmp_path):
    _write(tmp_path / ".mcp.json", SERVERS)
    ns, calls = _ns()
    p = str(tmp_path)
    r = m.mcp_project(ns, {"project": p, "action": "add", "name": " a ", "confirm": True, "replace": 1})
    assert r == {"ok": True, "added": "a"}
    assert calls[-1] == {"name": "a", "command": ["npx", "-y", "pkg"], "env": {"K": "v"},
                         "type": None, "url": None, "replace": True, "confirm": True}
    m.mcp_project(ns, {"project": p, "action": "add", "name": "b", "confirm": "yes"})
    assert calls[-1] == {"name": "b", "command": None, "env": None, "type": None,
                         "url": "http://x/sse", "replace": False, "confirm": True}
    m.mcp_project(ns, {"project": p, "action": "add", "name": "c", "confirm": True})
    assert calls[-1]["command"] == ["py", "s.py"] and calls[-1]["type"] == "stdio"
    m.mcp_project(ns, {"project": p, "action": "add", "name": "d", "confirm": True})
    assert calls[-1]["command"] is None and calls[-1]["env"] is None


def test_add_result_passthrough_failure_none_and_exception(tmp_path):
    _write(tmp_path / ".mcp.json", SERVERS)
    a = {"project": str(tmp_path), "action": "add", "name": "a", "confirm": True}
    ns, _ = _ns(lambda x: {"ok": False, "err": "exists"})
    assert m.mcp_project(ns, a) == {"ok": False, "err": "exists"}
    ns, _ = _ns(lambda x: None)
    assert m.mcp_project(ns, a) is None

    def boom(x):
        raise RuntimeError("kaboom")
    ns, _ = _ns(boom)
    assert m.mcp_project(ns, a) == {"ok": False, "err": "mcp_project: kaboom"}


def test_unknown_action_and_default_action(tmp_path):
    _write(tmp_path / ".mcp.json", SERVERS)
    ns, _ = _ns()
    r = m.mcp_project(ns, {"project": str(tmp_path), "action": "Remove"})
    assert r == {"ok": False, "err": "Unknown action: remove (list|add)"}
    assert m.mcp_project(ns, {"project": str(tmp_path), "action": None})["ok"] is True


def test_missing_harness_dep_raises_attribute_error():
    try:
        m.mcp_project(types.SimpleNamespace(), {})
    except AttributeError:
        return
    raise AssertionError("expected AttributeError")


def test_wrapper_forwards_harness_module_and_args(monkeypatch):
    seen = []

    def fake(harness, args):
        seen.append((harness, args))
        return {"ok": "sentinel"}

    monkeypatch.setattr(g, "_mcp_project_core", fake)
    assert g._mcp_project({"action": "list"}) == {"ok": "sentinel"}
    assert seen == [(g, {"action": "list"})]
    assert g._mcp_project(None) == {"ok": "sentinel"}
    assert seen[-1] == (g, None)


def test_wrapper_end_to_end_with_stubbed_mcp_add(tmp_path, monkeypatch):
    _write(tmp_path / ".mcp.json", SERVERS)
    got = []
    monkeypatch.setattr(g, "_mcp_add", lambda a: got.append(a) or {"ok": True})
    r = g._mcp_project({"project": str(tmp_path), "action": "add", "name": "a", "confirm": True})
    assert r == {"ok": True} and got[0]["command"] == ["npx", "-y", "pkg"]
