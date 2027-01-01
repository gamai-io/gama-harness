"""Extracted from gama_harness (file_get) into gama_core.tools.file_get; live harness context resolved at call time."""


def file_get(harness, node, remote_path, max_txt=200000):
    """Read a file from the node (SFTP). Return both b64 and text (if it is text)."""
    h = harness
    _FS_DENY_ABS = h._FS_DENY_ABS
    _FS_DENY_SEG = h._FS_DENY_SEG
    _fs_deny_name = h._fs_deny_name
    _is_local_target = h._is_local_target
    _local_file_blocked = h._local_file_blocked
    _sftp = h._sftp
    os = h.os
    _n = str(node or "").strip().lower()
    try:
        _rp = str(remote_path or "")
        if _rp in _FS_DENY_ABS or any(_rp.startswith(x + "/") for x in _FS_DENY_ABS):
            return {"ok": False, "node": node, "path": remote_path, "err": "reading secrets is not allowed"}
        if any(p in _FS_DENY_SEG for p in _rp.split("/") if p) or _fs_deny_name(_rp):
            return {"ok": False, "node": node, "path": remote_path, "err": "reading secrets is not allowed"}
    except Exception:
        pass
    if _is_local_target(_n) or _n in ("", "local", "localhost", "127.0.0.1", "self", "ovaj", "ova", "ovo", "lokalno", "tu"):
        try:
            _p = os.path.expanduser(str(remote_path or ""))
            if _local_file_blocked(_p):
                return {"ok": False, "node": node or "local", "path": remote_path, "err": "reading secrets is not allowed"}
            with open(_p, "rb") as _ff:
                data = _ff.read()
            out = {"ok": True, "node": node or "local", "path": _p, "bytes": len(data), "via": "local",
                   "b64": __import__("base64").b64encode(data).decode("ascii")}
            try:
                out["text"] = data[:max_txt].decode("utf-8")
            except Exception:
                out["text"] = data[:max_txt].decode("latin-1", "replace")
            return out
        except Exception as e:
            return {"ok": False, "node": node or "local", "path": remote_path, "err": "local: %s" % str(e)[:200], "via": "local"}
    try:
        sf = _sftp(node)
        with sf.open(remote_path, "rb") as f:
            data = f.read()
        sf.close()
        out = {"ok": True, "node": node, "path": remote_path, "bytes": len(data),
               "b64": __import__("base64").b64encode(data).decode("ascii")}
        try:
            out["text"] = data[:max_txt].decode("utf-8")
        except Exception:
            out["text"] = data[:max_txt].decode("latin-1", "replace")
        return out
    except Exception as e:
        return {"ok": False, "node": node, "path": remote_path, "err": "sftp: %s" % str(e)[:200]}

