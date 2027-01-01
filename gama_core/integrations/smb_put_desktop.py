"""Extracted from gama_harness (_smb_put_desktop) into gama_core.integrations.smb_put_desktop; live harness context resolved at call time."""


def _smb_put_desktop(harness, node, local, name):
    """Copy the file to the Windows node's Desktop via SMB (C$). Returns {ok,size,err}."""
    h = harness
    _node_ts_ip = h._node_ts_ip
    _smb_cfg = h._smb_cfg
    os = h.os
    cfg = (_smb_cfg().get(str(node).lower()) or {})
    if not cfg or not os.path.isfile(str(local)):
        return {"ok": False, "err": "SMB is not configured"}
    try:
        import io as _io
        from impacket.smbconnection import SMBConnection
        _host = cfg.get("host") or _node_ts_ip(node)
        c = SMBConnection(_host, _host, timeout=20)
        c.login(cfg.get("user") or "", cfg.get("pass") or "")
        _dir = (cfg.get("dir") or ("Users\\" + str(cfg.get("user") or "") + "\\Desktop")).strip("\\/")
        _remote = "\\" + _dir + "\\" + str(name)
        _data = open(str(local), "rb").read()
        c.putFile(cfg.get("share") or "C$", _remote, _io.BytesIO(_data).read)
        _size = 0
        for _e in c.listPath(cfg.get("share") or "C$", _remote):
            if _e.get_longname() == str(name):
                _size = _e.get_filesize()
        c.close()
        if _size != len(_data):
            return {"ok": False, "err": "velicina ne odgovara (%s != %s)" % (_size, len(_data))}
        return {"ok": True, "size": _size, "via": "smb", "path": (cfg.get("share") or "C$") + ":" + _remote}
    except Exception as _e:
        return {"ok": False, "err": "smb: %s" % str(_e)[:160]}

