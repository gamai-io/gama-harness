"""Extracted from gama_harness (gama_ct_tool_changes); live harness context resolved at call time."""

try:
    from gama_core.storage import shadow_git as _shadow_git
except Exception:
    _shadow_git = None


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

    def _shadow_rels(files, sroot):
        """Manifest file paths relative to shadow root. Fail-closed on invalid."""
        try:
            root_abs = os.path.abspath(str(sroot or ""))
            rels = []
            for f in (files or []):
                if not isinstance(f, dict):
                    continue
                raw_p = f.get("path")
                if not raw_p:
                    continue
                pth = _ct_safe_path(raw_p)
                if not pth:
                    continue
                pth_abs = os.path.abspath(str(pth))
                try:
                    rel = os.path.relpath(pth_abs, root_abs)
                except Exception:
                    return (None, "path outside shadow root")
                if not rel or rel in (".", "..") or rel.startswith(".." + os.sep) or rel.startswith("../"):
                    return (None, "path outside shadow root")
                if rel not in rels:
                    rels.append(rel)
            return (rels, "")
        except Exception as e:
            return (None, str(e)[:120])

    def _after_backup_unusable(f):
        try:
            ap = f.get("after_path")
            if ap:
                return not os.path.isfile(ap)
            if f.get("after_sha") is not None or f.get("size_after") is not None:
                return True
            return False
        except Exception:
            return False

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
                # BATCH181_SHADOW_GIT: fallback only when before backups are missing/too_big,
                # never on a real sha/path conflict; fail-closed on current sha mismatch.
                try:
                    _sb = man.get("shadow_before") if isinstance(man.get("shadow_before"), dict) else None
                    _sroot = man.get("shadow_root") or (_sb.get("root") if _sb else "") or ""
                    if _sb and _sb.get("commit") and _sroot and _shadow_git is not None:
                        _conf = r.get("conflicts") if isinstance(r.get("conflicts"), list) else []
                        _sha_conf = False
                        _backup_missing = False
                        for _c in _conf:
                            if not isinstance(_c, dict):
                                continue
                            _reason = str(_c.get("reason") or "")
                            if ("file changed after" in _reason or "path not allowed" in _reason
                                    or "sha after revert" in _reason
                                    or _c.get("sha_now") is not None or _c.get("sha_expected") is not None):
                                _sha_conf = True
                            if ("before backup" in _reason or "undo nije snimljen" in _reason
                                    or "undo not saved" in _reason or "prevelik" in _reason):
                                _backup_missing = True
                        if _backup_missing and not _sha_conf:
                            _conflict = None
                            for _f in files:
                                if not isinstance(_f, dict):
                                    continue
                                _pth = _ct_safe_path(_f.get("path"))
                                if not _pth:
                                    continue
                                _cur = _sha256_file(_pth) if os.path.isfile(_pth) else None
                                _exp = _f.get("after_sha")
                                if _cur != _exp:
                                    _conflict = {"ok": False, "conflict": True, "path": _pth,
                                                 "reason": "file changed after the change",
                                                 "sha_now": _cur, "sha_expected": _exp}
                                    break
                            if _conflict is not None:
                                return _conflict
                            _rels, _rerr = _shadow_rels(files, _sroot)
                            if _rels is None:
                                return dict(r, op="undo", id=cid, shadow_err=_rerr)
                            _sr = _shadow_git.restore_paths(h, _sroot, str(_sb.get("commit")), _rels)
                            if isinstance(_sr, dict) and _sr.get("ok"):
                                man["status"] = "undone"; man["undone_ts"] = time.time()
                                man["undone_via"] = "shadow_git"
                                _ct_write_manifest(cid, man); _ct_index_put(man)
                                return {"ok": True, "op": "undo", "id": cid, "via": "shadow_git",
                                        "restored": _sr.get("restored") or [],
                                        "removed": _sr.get("removed") or [],
                                        "missing": _sr.get("missing") or []}
                except Exception:
                    pass
                return dict(r, op="undo", id=cid)
            # op == redo: backup path primary; shadow fallback when any after backup missing/too_big
            _sa = man.get("shadow_after") if isinstance(man.get("shadow_after"), dict) else None
            _sb = man.get("shadow_before") if isinstance(man.get("shadow_before"), dict) else None
            _sroot = man.get("shadow_root") or ((_sa or {}).get("root") if _sa else "") or ((_sb or {}).get("root") if _sb else "") or ""
            _needs_shadow = any(isinstance(_f, dict) and _after_backup_unusable(_f) for _f in files)
            if (_needs_shadow and _sa and _sa.get("commit") and _sroot
                    and _shadow_git is not None):
                try:
                    # conflict guard: current state must still equal 'before'
                    for _f in files:
                        if not isinstance(_f, dict):
                            continue
                        _pth = _ct_safe_path(_f.get("path"))
                        if not _pth:
                            continue
                        _cur = _sha256_file(_pth) if os.path.isfile(_pth) else None
                        if _f.get("existed"):
                            if _f.get("before_sha") is not None:
                                if _cur != _f.get("before_sha"):
                                    return {"ok": False, "conflict": True, "path": _pth,
                                            "err": "file changed after undo"}
                        else:
                            if _f.get("before_sha") is not None:
                                if _cur != _f.get("before_sha"):
                                    return {"ok": False, "conflict": True, "path": _pth,
                                            "err": "file changed after undo"}
                            elif _cur is not None:
                                return {"ok": False, "conflict": True, "path": _pth,
                                        "err": "file changed after undo"}
                    _rels, _rerr = _shadow_rels(files, _sroot)
                    if _rels is None:
                        return {"ok": False, "err": _rerr, "op": "redo", "id": cid}
                    _sr = _shadow_git.restore_paths(h, _sroot, str(_sa.get("commit")), _rels)
                    if isinstance(_sr, dict) and _sr.get("ok"):
                        man["status"] = "redone"; man["redone_ts"] = time.time()
                        man["redone_via"] = "shadow_git"
                        _ct_write_manifest(cid, man); _ct_index_put(man)
                        _out = list(_sr.get("restored") or []) + list(_sr.get("removed") or [])
                        return {"ok": True, "op": "redo", "id": cid, "files": _out,
                                "via": "shadow_git",
                                "restored": _sr.get("restored") or [],
                                "removed": _sr.get("removed") or [],
                                "missing": _sr.get("missing") or []}
                    return {"ok": False, "op": "redo", "id": cid,
                            "err": (_sr.get("err") if isinstance(_sr, dict) else "") or "shadow restore failed"}
                except Exception as _se:
                    return {"ok": False, "err": "changes: %s" % str(_se)[:200]}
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
