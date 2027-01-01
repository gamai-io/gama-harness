"""Extracted from gama_harness (_lsp_rename) into gama_core.tools.lsp_rename; live harness context resolved at call time."""


def _lsp_rename(harness, args):
    """CORE_C_V1: semantic rename via gama_lsp_manager (py/ts/js/c/cpp/go/rust).
    Dry-run default; apply only with apply+confirm (write), .bak_lsp_<ts> per file."""
    h = harness
    _lsp_call = h._lsp_call
    _lsp_mgr = h._lsp_mgr
    _lsp_rn_root = h._lsp_rn_root
    _no_limit = h._no_limit
    os = h.os
    time = h.time
    _a = args if isinstance(args, dict) else {}
    _file = str(_a.get("file") or "").strip()
    _name = str(_a.get("new_name") or "").strip()
    if not _file:
        return {"ok": False, "err": "file je obavezan"}
    if not _name:
        return {"ok": False, "err": "new_name je obavezan"}
    try:
        _line = int(_a.get("line"))
        _col = int(_a.get("col"))
    except Exception:
        return {"ok": False, "err": "line/col moraju biti brojevi"}
    _apply = bool(_a.get("apply"))
    _confirm = bool(_a.get("confirm")) or _no_limit()
    if _apply and not _confirm:
        return {"ok": False, "gated": True, "mode": "apply",
                "err": "apply requires confirm=true (write action)"}
    _abs, _gerr = _lsp_rn_root(_file)
    if _gerr:
        return {"ok": False, "err": _gerr}
    if not os.path.isfile(_abs):
        return {"ok": False, "err": "file does not exist: %s" % _abs}
    _M = _lsp_mgr()
    if not _M:
        return {"ok": False, "err": "gama_lsp_manager is not available"}
    _t0 = time.time()
    _res, _err = _lsp_call(_M.rename, 20, _abs, _line, _col, _name, bool(_apply), 18)
    if _err:
        return {"ok": False, "err": "lsp_rename: %s" % _err, "mode": "apply" if _apply else "dry-run",
                "file": _abs}
    if not isinstance(_res, dict):
        return {"ok": False, "err": "unexpected response"}
    _out = dict(_res)
    if _out.get("error") and not _out.get("err"):
        _out["err"] = _out.pop("error")
    _out["file"] = _out.get("file") or _abs
    _out["mode"] = _out.get("mode") or ("apply" if _apply else "dry-run")
    _out["lang"] = _out.get("lang") or _M.language_of(_abs)
    _out["changes"] = _out.get("changes") or []
    _out["edit_count"] = int(_out.get("edit_count") or sum(
        len(c.get("edits") or []) for c in _out["changes"] if isinstance(c, dict)))
    # diff (readable, no writing): file:line  old -> new
    _diff = []
    for _c in _out["changes"]:
        if not isinstance(_c, dict):
            continue
        for _e in (_c.get("edits") or []):
            _diff.append("%s:%s:%s  %r -> %r" % (_c.get("file"), _e.get("line"), _e.get("col"),
                                                 _e.get("old"), _e.get("new")))
    _out["diff"] = _diff
    # applied + backups iz manager write izvjestaja
    _backups = []
    _write = _out.get("write") if isinstance(_out.get("write"), dict) else {}
    for _f in (_write.get("files") or []):
        if not isinstance(_f, dict):
            continue
        if _f.get("applied") and _f.get("backup"):
            _backups.append({"file": _f.get("file"), "backup": _f.get("backup")})
    _out["backups"] = _backups
    if _apply:
        _out["applied"] = bool(_out.get("applied")) and bool(_out["changes"])
    else:
        _out["applied"] = False
        _out.pop("write", None)
    _out["ms"] = int((time.time() - _t0) * 1000)
    return _out

