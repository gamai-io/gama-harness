"""Extracted from gama_harness (gama_file_list); live harness context resolved at call time."""


def file_list(harness, node, path=".", timeout=60):
    h = harness
    SSH = h.SSH
    _sftp = h._sftp
    try:
        if node in ("", "local", "localhost", "127.0.0.1", "self", "ovaj", "ova", "ovo", "lokalno", "tu", "localnode"):
            import os as _os
            items = []
            for nm in sorted(_os.listdir(path)):
                fp = _os.path.join(path, nm)
                try:
                    stt = _os.stat(fp)
                except Exception:
                    stt = None
                items.append({"name": nm, "size": (stt.st_size if stt else 0), "dir": _os.path.isdir(fp)})
            return {"ok": True, "node": (node or "local"), "path": path, "items": items[:200], "count": len(items), "via": "local"}
        if SSH is not None:
            # FILE_LIST_SFTP_V1: prefer SFTP listdir/stat (no shell interpolation); fallback is quoted.
            try:
                import stat as _stat_f
                _sf = _sftp(node)
                _items = []
                for _nm in sorted(_sf.listdir(path)):
                    if _nm in (".", ".."):
                        continue
                    _fp = (str(path).rstrip("/") + "/" + _nm) if str(path).rstrip("/") else "/" + _nm
                    try:
                        _st = _sf.stat(_fp)
                        _isdir = bool(_stat_f.S_ISDIR(_st.st_mode))
                        _sz = int(getattr(_st, "st_size", 0) or 0)
                    except Exception:
                        _isdir, _sz = False, 0
                    _items.append({"name": _nm, "size": _sz, "dir": _isdir})
                try:
                    _sf.close()
                except Exception:
                    pass
                return {"ok": True, "node": node, "path": path, "items": _items[:200],
                        "count": len(_items), "via": "sftp"}
            except Exception:
                pass
            import shlex as _shlex_fl
            out = SSH.exec(node, "ls -1p -- %s 2>/dev/null" % _shlex_fl.quote(str(path)), timeout=timeout)
            if isinstance(out, dict):
                txt = out.get("stdout") or out.get("out") or ""
            else:
                txt = str(out)
            names = [x for x in str(txt).splitlines() if x.strip()]
            items = [{"name": x.rstrip("/"), "dir": x.endswith("/")} for x in names]
            return {"ok": True, "node": node, "path": path, "items": items[:200], "count": len(items), "via": "ssh"}
        return {"ok": False, "node": node, "path": path, "err": "access denied"}
    except Exception as e:
        return {"ok": False, "node": node, "path": path, "err": str(e)[:160]}


