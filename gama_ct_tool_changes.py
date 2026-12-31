"""Extracted from gama_harness (gama_ct_tool_changes); live harness context resolved at call time."""


def ct_tool_changes(harness, args):
    """CHANGES_TOOL_V1: list|get|undo|redo nad CHANGES_V1 snapshotima (per-edit undo/redo)."""
    h = harness
    _ct_get = h._ct_get
    _ct_index_load = h._ct_index_load
    _ct_index_put = h._ct_index_put
    _ct_list = h._ct_list
    _ct_owner_for = h._ct_owner_for
    _ct_read_manifest = h._ct_read_manifest
    _ct_restore = h._ct_restore
    _ct_safe_path = h._ct_safe_path
    _ct_shutil = h._ct_shutil
    _ct_write_manifest = h._ct_write_manifest
    _cur_sid_now = h._cur_sid_now
    _sha256_file = h._sha256_file
    os = h.os
    time = h.time
    try:
        a = args or {}
        op = str(a.get("op") or "list").strip().lower()
        sid = str(a.get("sid") or _cur_sid_now() or "")  # CORE_PARITY_V1: /undo must be scoped to the requested sid
        if op == "list":
            return _ct_list(int(a.get("limit") or 10))
        if op == "get":
            return _ct_get(str(a.get("id") or ""))
        if op in ("undo", "redo"):
            cid = str(a.get("id") or "")
            if not cid:
                items = sorted(_ct_index_load(), key=lambda x: float(x.get("ts") or 0), reverse=True)
                _allow = ("undone",) if op == "redo" else ("applied", "ok", "pending", "done")
                cand = [x for x in items if (not sid or str(x.get("sid")) == sid) and str(x.get("status")) in _allow]
                if not cand:
                    return {"ok": False, "err": "no changes in this session"}
                cid = cand[0].get("id")
            man = _ct_read_manifest(cid)
            if not man:
                return {"ok": False, "err": "change does not exist", "id": cid}
            _own = str(man.get("owner") or "")
            _msid = str(man.get("sid") or "")
            if (sid and _msid and _msid != sid) or (_own and sid and _ct_owner_for(sid) != _own):
                return {"ok": False, "err": "change pripada drugoj sesiji", "id": cid}
            files = man.get("files") or []
            if op == "undo":
                r = _ct_restore(files)
                if r.get("ok"):
                    man["status"] = "undone"; man["undone_ts"] = time.time()
                    _ct_write_manifest(cid, man); _ct_index_put(man)
                return dict(r, op="undo", id=cid)
            out = []
            for f in files:
                pth = _ct_safe_path(f.get("path"))
                if not pth:
                    continue
                ap = f.get("after_path")
                if ap and os.path.isfile(ap):
                    if f.get("existed") and f.get("before_sha") and os.path.isfile(pth) and _sha256_file(pth) != f.get("before_sha"):
                        return {"ok": False, "conflict": True, "path": pth, "err": "file changed after undo"}
                    _ct_shutil.copyfile(ap, pth); out.append(pth)
                else:
                    try:
                        if os.path.isfile(pth):
                            os.remove(pth); out.append(pth)
                    except Exception:
                        pass
            man["status"] = "redone"; man["redone_ts"] = time.time()
            _ct_write_manifest(cid, man); _ct_index_put(man)
            return {"ok": True, "op": "redo", "id": cid, "files": out}
        return {"ok": False, "err": "op must be list|get|undo|redo"}
    except Exception as e:
        return {"ok": False, "err": "changes: %s" % str(e)[:200]}


