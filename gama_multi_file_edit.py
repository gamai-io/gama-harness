"""Extracted from gama_harness (gama_multi_file_edit); live harness context resolved at call time."""


def multi_file_edit(harness, args):
    """MULTI_FILE_EDIT_V1: {edits:[{path, old, new, replace_all}], dry_run} -> atomic edit."""
    h = harness
    _ct_begin = h._ct_begin
    _ct_end = h._ct_end
    _cwd_effective = h._cwd_effective
    _emit_diff_event = h._emit_diff_event
    _fc_checks_for_paths = h._fc_checks_for_paths
    _fc_record_writes = h._fc_record_writes
    _fmt_after_write = h._fmt_after_write
    _fuzzy_apply = h._fuzzy_apply
    _journal_add = h._journal_add
    _mfe_backup_dir = h._mfe_backup_dir
    _mfe_ok = h._mfe_ok
    os = h.os
    time = h.time
    _a = args if isinstance(args, dict) else {}
    _edits = _a.get("edits")
    _dry = bool(_a.get("dry_run"))
    if not isinstance(_edits, list) or not _edits:
        return {"ok": False, "err": "edits must be a non-empty list of {path, old, new}",
                "errors": ["edits prazan"], "changed": 0, "files": []}
    _errors = []
    _seen = {}
    for _i, _e in enumerate(_edits):
        _tag = "edits[%d]" % _i
        if not isinstance(_e, dict):
            _errors.append("%s: nije objekat" % _tag)
            continue
        _raw = str(_e.get("path") or "").strip()
        _old = _e.get("old")
        _new = _e.get("new")
        _ra = bool(_e.get("replace_all"))
        if not _raw:
            _errors.append("%s: nema path" % _tag)
            continue
        if _old is None or str(_old) == "":
            _errors.append("%s: nema old (prazan old nije dozvoljen)" % _tag)
            continue
        if _new is None:
            _errors.append("%s: nema new" % _tag)
            continue
        _p = _mfe_ok(_raw if os.path.isabs(_raw) else os.path.join(_cwd_effective(), _raw))
        if not _p:
            _errors.append("%s: path van dozvoljenih rootova (%s)" % (_tag, _raw))
            continue
        if not os.path.exists(_p) or os.path.isdir(_p):
            _errors.append("%s: file does not exist (%s)" % (_tag, _p))
            continue
        _st = _seen.get(_p)
        if _st is None:
            try:
                with open(_p, "r", encoding="utf-8", errors="surrogateescape", newline="") as _f:
                    _txt = _f.read()
            except Exception as _re_:
                _errors.append("%s: ne mogu procitati (%s)" % (_tag, str(_re_)[:120]))
                continue
            _crlf = _txt.count("\r\n") > _txt.count("\n") - _txt.count("\r\n")
            if _crlf:
                _txt = _txt.replace("\r\n", "\n")
            _st = {"path": _p, "orig": _txt, "text": _txt, "ops": 0, "crlf": _crlf}
            _seen[_p] = _st
        _fr = _fuzzy_apply(_st["text"], str(_old), str(_new), _ra)
        if not _fr.get("ok"):
            _cand = _fr.get("candidate") or {}
            _errors.append("%s: %s u %s%s" % (
                _tag, _fr.get("err"), os.path.basename(_p),
                (" (najblizi: linija %s, score %s)" % (_cand.get("line"), _cand.get("score"))) if _cand else ""))
            continue
        _st["text"] = _fr["text"]
        _st["ops"] += 1
        if _fr.get("match") != "exact":
            _st.setdefault("fuzzy", []).append({"op": _tag, "match": _fr.get("match"),
                                                "score": _fr.get("score"), "line": _fr.get("line")})
    if _errors:
        return {"ok": False, "err": "validation failed - nothing was changed", "errors": _errors,
                "dry_run": _dry, "changed": 0, "files": []}
    _files = list(_seen.values())
    _files = [_f for _f in _files if _f["ops"]]
    if not _files:
        return {"ok": False, "err": "no changes", "errors": ["no changes"], "changed": 0, "files": []}
    if _dry:
        return {"ok": True, "dry_run": True, "changed": 0, "backup_dir": None,
                "files": [{"path": _f["path"], "changed": False, "would_change": _f["text"] != _f["orig"],
                           "ops": _f["ops"], "bytes": len(_f["text"].encode("utf-8", "surrogateescape")),
                           "fuzzy": _f.get("fuzzy")}
                          for _f in _files]}
    _ts = time.strftime("%Y%m%d_%H%M%S")
    _bak = _mfe_backup_dir(_ts)
    _done = []
    _used_names = {}
    _fc_paths = [f["path"] for f in _files]
    _fc_chk = _fc_checks_for_paths(_fc_paths)  # SWARM_FILE_CONFLICT_V1
    _ch = _ct_begin("multi_file_edit", [f["path"] for f in _files])  # CHANGES_V1
    try:
        for _f in _files:
            _bn = os.path.basename(_f["path"]) or "fajl"
            _k = _used_names.get(_bn, 0) + 1
            _used_names[_bn] = _k
            _bp = os.path.join(_bak, _bn if _k == 1 else "%s.%d" % (_bn, _k))
            with open(_bp, "w", encoding="utf-8", errors="surrogateescape", newline="") as _bf:
                _bf.write(_f["orig"])
            _out_txt = _f["text"].replace("\n", "\r\n") if _f.get("crlf") else _f["text"]
            with open(_f["path"], "w", encoding="utf-8", errors="surrogateescape", newline="") as _wf:
                _wf.write(_out_txt)
            try:  # UNDO_MFE_V1 (2026-11-28): undo za multi_file_edit
                _journal_add(_f["path"], _f["orig"], _f["text"])
                _emit_diff_event(_f["path"], _f["orig"], _f["text"])
            except Exception:
                pass
            _done.append({"path": _f["path"], "changed": True,
                          "bytes": len(_f["text"].encode("utf-8", "surrogateescape")), "backup": _bp})
            if _f.get("fuzzy"):
                _done[-1]["fuzzy"] = _f["fuzzy"]
        _cman = _ct_end(_ch, True)
        _fmt_all = []  # FORMAT_ON_EDIT_V1
        for _d in _done:
            try:
                _fr = _fmt_after_write(_d["path"])
            except Exception:
                _fr = None
            if _fr is not None:
                _d["format"] = _fr
                _fmt_all.append(dict({"path": _d["path"]}, **_fr))
        _mfe_res = {"ok": True, "dry_run": False, "changed": len(_done), "backup_dir": _bak, "files": _done,
                    "format": _fmt_all, "change_id": (_cman or {}).get("id")}
        _fc_warn = _fc_record_writes(_fc_paths, _fc_chk)
        if _fc_warn:
            _mfe_res["file_conflict"] = _fc_warn
        return _mfe_res
    except Exception as _we:
        _rb = []
        _written = {_d["path"] for _d in _done}
        for _f in _files:
            if _f["path"] in _written or os.path.exists(_f["path"]):
                try:
                    with open(_f["path"], "w", encoding="utf-8", errors="surrogateescape") as _rf:
                        _rf.write(_f["orig"])
                    _rb.append(_f["path"])
                except Exception:
                    pass
        return {"ok": False, "err": "write failed: %s" % str(_we)[:200], "rolled_back": _rb,
                "changed": 0, "files": [],
                "change_id": (_ct_end(_ch, False) or {}).get("id")}


