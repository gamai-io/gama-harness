"""Extracted from gama_harness (gama_mcp_project); live harness context resolved at call time."""


def mcp_project(harness, args):
    """MCP_PROJECT_V1: procitaj .mcp.json iz projekta i (uz confirm) dodaj server u registry."""
    h = harness
    _mcp_add = h._mcp_add
    json = h.json
    os = h.os
    try:
        _a = args if isinstance(args, dict) else {}
        _proj = str(_a.get("project") or "").strip() or os.environ.get("GAMA_PROJECT_DIR") or os.getcwd()
        _cands = [os.path.join(_proj, ".mcp.json"), os.path.join(_proj, ".gama", "mcp.json"),
                  os.path.join(_proj, "mcp.json")]
        _path = next((x for x in _cands if os.path.isfile(x)), "")
        if not _path:
            return {"ok": False, "err": "no .mcp.json in project: %s" % _proj}
        try:
            _data = json.load(open(_path, "r", encoding="utf-8"))
        except Exception as e:
            return {"ok": False, "err": "neispravan JSON: %s" % str(e)[:150], "path": _path}
        _servers = _data.get("mcpServers") or _data.get("mcp") or _data.get("servers") or {}
        if not isinstance(_servers, dict):
            _servers = {}
        _act = str(_a.get("action") or "list").strip().lower()
        if _act == "list":
            _out = []
            for _n, _v in _servers.items():
                _v = _v if isinstance(_v, dict) else {}
                _out.append({"name": str(_n), "type": _v.get("type") or ("url" if _v.get("url") else "stdio"),
                             "command": _v.get("command"), "args": _v.get("args"), "url": _v.get("url")})
            return {"ok": True, "path": _path, "count": len(_out), "servers": _out,
                    "hint": "Dodaj sa mcp_project action=add name=<ime> confirm=true"}
        if _act == "add":
            _name = str(_a.get("name") or "").strip()
            if not _name or _name not in _servers:
                return {"ok": False, "err": "no server '%s' in %s" % (_name, _path),
                        "available": list(_servers)[:20]}
            if not bool(_a.get("confirm")):
                return {"ok": False, "err": "mcp_project add trazi confirm=true (trajna izmjena registryja)"}
            _e = _servers.get(_name) if isinstance(_servers.get(_name), dict) else {}
            _cmd = _e.get("command")
            if _cmd:
                _cmd = ([_cmd] + list(_e.get("args") or [])) if isinstance(_cmd, str) else list(_cmd)
            return _mcp_add({"name": _name, "command": _cmd, "env": _e.get("env"),
                             "type": _e.get("type"), "url": _e.get("url"),
                             "replace": bool(_a.get("replace")), "confirm": True})
        return {"ok": False, "err": "Unknown action: %s (list|add)" % _act}
    except Exception as e:
        return {"ok": False, "err": "mcp_project: %s" % str(e)[:200]}


