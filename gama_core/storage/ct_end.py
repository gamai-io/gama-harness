"""Extracted from gama_harness (_ct_end) into gama_core.storage.ct_end; live harness context resolved at call time."""

try:
    from gama_core.storage import shadow_git as _shadow_git
except Exception:
    _shadow_git = None


def _ct_end(harness, ch, ok=True):
    """CHANGES_V1: write 'after' sha+backup and manifest (index only if ok or there are changes)."""
    h = harness
    _CHANGES_LOCK = h._CHANGES_LOCK
    _ct_index_put = h._ct_index_put
    _ct_iso = h._ct_iso
    _ct_max_bytes = h._ct_max_bytes
    _ct_prune = h._ct_prune
    _ct_shutil = h._ct_shutil
    _ct_write_manifest = h._ct_write_manifest
    _sha256_file = h._sha256_file
    os = h.os
    if not ch:
        return None
    try:
        _dir = ch.get("dir")
        _ad = os.path.join(_dir, "after")
        os.makedirs(_ad, exist_ok=True)
        _changed = 0
        for _i, _rec in enumerate(ch.get("files") or []):
            _rp = _rec.get("path") or ""
            if not _rp:
                continue
            if os.path.isfile(_rp):
                try:
                    _sz2 = os.path.getsize(_rp)
                    _rec["size_after"] = _sz2
                    if _sz2 > _ct_max_bytes():  # CHANGES_SIZE_CAP_V1
                        _rec["too_big"] = _sz2
                    else:
                        _ap = os.path.join(_ad, "%02d_%s" % (_i, os.path.basename(_rp) or "fajl"))
                        _ct_shutil.copyfile(_rp, _ap)
                        _rec["after_path"] = _ap
                        _rec["after_sha"] = _sha256_file(_ap)
                        _rec["size_after"] = os.path.getsize(_ap)
                except Exception:
                    pass
            if _rec.get("before_sha") != _rec.get("after_sha"):
                _changed += 1
        _man = {"id": ch["id"], "ts": ch["ts"], "ts_iso": _ct_iso(ch["ts"]), "sid": ch.get("sid") or "",
                "tool": ch.get("tool") or "", "request_id": ch.get("request_id"),
                "status": ("pending" if ok else "failed"), "ok": bool(ok),
                "changed": _changed, "files": ch.get("files") or []}
        _man["n_files"] = len(_man["files"])
        # BATCH181_SHADOW_GIT: capture after snapshot + additive manifest keys (fail-open).
        try:
            _sb = ch.get("shadow_before") if isinstance(ch, dict) else None
            if isinstance(_sb, dict) and _sb.get("commit") and _shadow_git is not None:
                _sroot = _sb.get("root") or _shadow_git.workspace_root(h)
                _man["shadow_before"] = _sb
                _man["shadow_root"] = _sroot
                _sa = _shadow_git.snapshot(
                    h, _sroot, sid=str(ch.get("sid") or ""),
                    label="after:%s" % str(ch.get("tool") or ""))
                if isinstance(_sa, dict) and _sa.get("ok") and _sa.get("commit"):
                    _man["shadow_after"] = {
                        "id": _sa.get("id"), "commit": _sa.get("commit"),
                        "root": _sa.get("root") or _sroot,
                        "tree": _sa.get("tree"), "ts": _sa.get("ts")}
                    _man["shadow_root"] = _sa.get("root") or _sroot
        except Exception:
            pass
        with _CHANGES_LOCK:
            _ct_write_manifest(ch["id"], _man)
            if ok or _changed:
                _ct_index_put(_man)
                _ct_prune()
        return _man
    except Exception:
        return None

