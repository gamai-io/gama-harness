"""Extracted from gama_harness (gama_file_put); live harness context resolved at call time."""


def file_put(harness, node, remote_path, content=None, b64=None):
    """Write a file to the node (SFTP): content (text) or b64."""
    h = harness
    _file_put_blocked = h._file_put_blocked
    _is_local_target = h._is_local_target
    _sftp = h._sftp
    os = h.os
    _n = str(node or "").strip().lower()
    if _is_local_target(_n) or _n in ("", "local", "localhost", "127.0.0.1", "self", "ovaj", "ova", "ovo", "lokalno", "tu"):
        # FILE_PUT_LOCAL_V1
        try:
            import base64 as _b
            _p = os.path.expanduser(str(remote_path or ""))
            _blk = _file_put_blocked(_p, local=True)
            if _blk:
                return {"ok": False, "node": node or "local", "path": remote_path, "err": _blk}
            data = _b.b64decode(b64) if b64 else str(content if content is not None else "").encode("utf-8")
            _d = os.path.dirname(_p)
            if _d:
                os.makedirs(_d, exist_ok=True)
            _flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
            if hasattr(os, "O_NOFOLLOW"):
                _flags |= os.O_NOFOLLOW
            _fd = os.open(_p, _flags, 0o666)
            try:
                with os.fdopen(_fd, "wb") as _ff:
                    _ff.write(data)
            except Exception:
                try:
                    os.close(_fd)
                except Exception:
                    pass
                raise
            return {"ok": True, "node": node or "local", "path": _p, "bytes": len(data), "via": "local"}
        except Exception as e:
            return {"ok": False, "node": node or "local", "path": remote_path, "err": "local: %s" % str(e)[:200], "via": "local"}
    try:
        import base64 as _b
        _blk_r = _file_put_blocked(remote_path, local=False)
        if _blk_r:
            return {"ok": False, "node": node, "path": remote_path, "err": _blk_r}
        data = _b.b64decode(b64) if b64 else str(content if content is not None else "").encode("utf-8")
        sf = _sftp(node)
        with sf.open(remote_path, "wb") as f:
            f.write(data)
        sf.close()
        return {"ok": True, "node": node, "path": remote_path, "bytes": len(data)}
    except Exception as e:
        return {"ok": False, "node": node, "path": remote_path, "err": "sftp: %s" % str(e)[:200]}


