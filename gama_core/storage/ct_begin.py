"""Extracted from gama_harness (gama_ct_begin); live harness context resolved at call time."""

try:
    from gama_core.storage import shadow_git as _shadow_git
except Exception:
    _shadow_git = None


def ct_begin(harness, tool, paths, meta=None):
    """CHANGES_V1: 'before' snapshot for all files the tool touches. Return change dict or None."""
    h = harness
    _ct_base = h._ct_base
    _ct_max_bytes = h._ct_max_bytes
    _ct_on = h._ct_on
    _ct_owner_for = h._ct_owner_for
    _ct_req_get = h._ct_req_get
    _ct_safe_path = h._ct_safe_path
    _ct_shutil = h._ct_shutil
    _cur_sid_any = h._cur_sid_any
    _cur_sid_now = h._cur_sid_now
    _fs_ok = h._fs_ok
    _llm_ctx_get = h._llm_ctx_get
    _sha256_file = h._sha256_file
    log = h.log
    os = h.os
    time = h.time
    try:
        if str(os.environ.get("GAMA_CT_DEBUG", "0")).strip() in ("1", "true", "on", "yes"):
            log("CT_BEGIN_DBG tool=%s paths=%s sid=%s" % (str(tool), str(list(paths or []))[:70], str(_cur_sid_now() or "")[:24]))
    except Exception:
        pass
    if not _ct_on():
        return None
    try:
        _paths = []
        for _p in (paths or []):
            _rp = _ct_safe_path(_p)
            # otherwise /undo_turn and /rewind cannot restore those changes.
            if not _rp and _p:
                try:
                    _rp = _fs_ok(os.path.abspath(str(_p)), create=True) or None
                except Exception:
                    _rp = None
            if not _rp:
                continue
            if _rp not in _paths:
                _paths.append(_rp)
        if not _paths:
            return None
        _ts = time.time()
        _cid = "chg_%s_%s" % (time.strftime("%Y%m%d_%H%M%S", time.localtime(_ts)), os.urandom(3).hex())
        _dir = os.path.join(_ct_base(), _cid)
        _bd = os.path.join(_dir, "before")
        os.makedirs(_bd, exist_ok=True)
        _files = []
        for _i, _rp in enumerate(_paths):
            _rec = {"path": _rp, "existed": os.path.isfile(_rp), "before_sha": None, "after_sha": None,
                    "before_path": None, "after_path": None, "size_before": None, "size_after": None}
            if _rec["existed"]:
                try:
                    _sz = os.path.getsize(_rp)
                    _rec["size_before"] = _sz
                    if _sz > _ct_max_bytes():
                        _rec["too_big"] = _sz
                        _rec["before_error"] = "prevelik (>%d MB)" % int(_ct_max_bytes() // (1024 * 1024))
                    else:
                        _bp = os.path.join(_bd, "%02d_%s" % (_i, os.path.basename(_rp) or "fajl"))
                        _ct_shutil.copyfile(_rp, _bp)
                        _rec["before_path"] = _bp
                        _rec["before_sha"] = _sha256_file(_bp)
                        _rec["size_before"] = os.path.getsize(_bp)
                        if not _rec["before_sha"]:
                            _rec["before_error"] = True
                except Exception as _ce:
                    _rec["before_error"] = str(_ce)[:120]
            _files.append(_rec)
        _sid0 = str(_cur_sid_now() or "")
        if not _sid0:
            try:
                _sid0 = str(_cur_sid_any() or "")
            except Exception:
                _sid0 = ""
        if not _sid0:
            try:
                _sid0 = str(_llm_ctx_get("sid") or "")
            except Exception:
                _sid0 = ""
        _res = {"id": _cid, "ts": _ts, "sid": _sid0, "owner": _ct_owner_for(_sid0), "tool": str(tool or ""),
                "files": _files, "request_id": _ct_req_get(), "status": "pending", "dir": _dir,
                "meta": (meta if isinstance(meta, dict) else None)}
        # BATCH181_SHADOW_GIT: opt-in shadow snapshot before tool batch (fail-open).
        try:
            if _shadow_git is not None and _shadow_git.enabled(h):
                _sroot = _shadow_git.workspace_root(h)
                _ssnap = _shadow_git.snapshot(h, _sroot, sid=_sid0, label="before:%s" % str(tool or ""))
                if isinstance(_ssnap, dict) and _ssnap.get("ok") and _ssnap.get("commit"):
                    _res["shadow_before"] = {
                        "id": _ssnap.get("id"), "commit": _ssnap.get("commit"),
                        "root": _ssnap.get("root") or _sroot,
                        "tree": _ssnap.get("tree"), "ts": _ssnap.get("ts")}
        except Exception:
            pass
        return _res
    except Exception:
        return None


