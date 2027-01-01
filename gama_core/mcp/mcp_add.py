"""Extracted from gama_harness (_mcp_add) into gama_core.mcp.mcp_add; live harness context resolved at call time."""


def _mcp_add(harness, args):
    h = harness
    _GAMAOS_DIR = h._GAMAOS_DIR
    os = h.os
    args = args or {}
    if not bool(args.get("confirm")):
        return {"ok": False, "err": "mcp_add trazi confirm=true (dodavanje servera je trajna izmjena)"}
    _roots = ("workspace", _GAMAOS_DIR, "workspace/config")
    _path_roots = _roots + ("/tmp",)
    _p = str(args.get("path") or "")
    if _p:
        _rp = os.path.realpath(_p)
        if not any(_rp == os.path.realpath(r) or _rp.startswith(os.path.realpath(r).rstrip("/") + "/") for r in _path_roots):
            return {"ok": False, "err": "mcp_add path is not allowed: %s" % _p[:160]}
    _cmd = args.get("command")
    if isinstance(_cmd, list) and _cmd:
        _exe = os.path.basename(str(_cmd[0])).lower()
        if _exe in ("bash", "sh", "cmd", "cmd.exe", "powershell", "powershell.exe", "pwsh",
                    "env", "xargs", "perl", "ruby", "php", "lua", "tclsh", "wish"):
            return {"ok": False, "err": "mcp_add ne dozvoljava shell interpreter"}
        for _a in _cmd[1:]:
            _sa = str(_a)
            if str(_sa).strip() in ("-c", "-e", "--eval", "-p", "--print"):
                return {"ok": False, "err": "mcp_add ne dozvoljava inline eval flag: %s" % str(_sa)[:40]}
            if _sa.endswith((".py", ".js", ".sh", ".ps1")):
                _rp = os.path.realpath(_sa)
                if not any(_rp.startswith(os.path.realpath(r).rstrip("/") + "/") for r in _roots):
                    return {"ok": False, "err": "mcp_add script outside allowed roots: %s" % _sa[:140]}
    try:
        import gama_mcp_native as _MN
        return _MN.add(args.get("name"), command=args.get("command"), env=args.get("env"),
                       type=args.get("type"), url=args.get("url"), oauth=args.get("oauth"),
                       transport=args.get("transport"), headers=args.get("headers"),
                       replace=bool(args.get("replace")), path=args.get("path"))
    except Exception as e:
        return {"ok": False, "err": "mcp_add: %s" % str(e)[:200]}

