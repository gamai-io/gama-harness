"""Extracted from gama_harness (gama_udiff_repair); live harness context resolved at call time."""


def udiff_repair(harness, patch, repo, apply=True):
    """UDIFF_REPAIR_V1: apply hunks line-by-line with fuzzy context (without git apply)."""
    _h = harness
    _ct_begin = _h._ct_begin
    _ct_end = _h._ct_end
    _fuzzy_apply = _h._fuzzy_apply
    _mfe_backup_dir = _h._mfe_backup_dir
    _nt_in_roots = _h._nt_in_roots
    _udiff_parse = _h._udiff_parse
    os = _h.os
    time = _h.time
    spec = _udiff_parse(patch)
    if not spec:
        return {"ok": False, "err": "no parsed hunks", "files": []}
    _edits, _errs = [], []
    for rel, hunks in spec.items():
        p = _nt_in_roots(os.path.join(repo, rel))
        _rr = os.path.realpath(repo)
        if not p or not (p == _rr or p.startswith(_rr.rstrip("/") + "/")):
            _errs.append("%s: putanja van repoa" % rel)
            continue
        text = ""
        _crlf_f = False
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8", errors="surrogateescape", newline="") as _f:
                    text = _f.read()
                _crlf_f = text.count("\r\n") > text.count("\n") - text.count("\r\n")
                if _crlf_f:
                    text = text.replace("\r\n", "\n")
            except Exception as _e:
                _errs.append("%s: citanje palo (%s)" % (rel, str(_e)[:100]))
                continue
        orig = text
        drift, ok_file = 0, True
        for h in hunks:
            _ob = "".join(h["old"])
            _nb = "".join(h["new"])
            if not _ob:
                lines = text.splitlines(keepends=True)
                at = max(0, min(len(lines), int(h["start"]) - 1))
                ins = _nb if (not _nb or _nb.endswith(("\n", "\r"))) else _nb + "\n"
                text = "".join(lines[:at]) + ins + "".join(lines[at:])
                drift += len(ins.splitlines())
                continue
            _fr = _fuzzy_apply(text, _ob, _nb, False,
                               hint_line=int(h.get("start_old") or h["start"]) + drift)
            if not _fr.get("ok"):
                _errs.append("%s %s: %s" % (rel, h["header"], _fr.get("err")))
                ok_file = False
                break
            text = _fr["text"]
            drift += len(_nb.splitlines()) - len(_ob.splitlines())
        if not ok_file:
            continue
        _edits.append({"path": p, "text": text, "orig": orig, "rel": rel, "crlf": _crlf_f})
    if _errs or not _edits:
        return {"ok": False, "err": "udiff_repair not applied", "errors": _errs[:10], "files": []}
    if not apply:
        return {"ok": True, "applied": False, "mode": "udiff_repair", "check_only": True,
                "would_apply": [e["rel"] for e in _edits]}
    _bakdir = _mfe_backup_dir(time.strftime("%Y%m%d_%H%M%S"))
    _ch = _ct_begin("apply_patch", [e["path"] for e in _edits])
    _done = []
    try:
        for e in _edits:
            bp = os.path.join(_bakdir, "udiff_" + (os.path.basename(e["path"]) or "fajl"))
            with open(bp, "w", encoding="utf-8", errors="surrogateescape", newline="") as _f:
                _f.write(e["orig"])
            _etxt = e["text"].replace("\n", "\r\n") if e.get("crlf") else e["text"]
            with open(e["path"], "w", encoding="utf-8", errors="surrogateescape", newline="") as _f:
                _f.write(_etxt)
            _done.append({"path": e["path"], "changed": True, "backup": bp,
                          "bytes": len(e["text"].encode("utf-8", "surrogateescape"))})
        _cman = _ct_end(_ch, True)
        return {"ok": True, "applied": True, "mode": "udiff_repair", "check_only": False,
                "files": _done, "backup_dir": _bakdir, "change_id": (_cman or {}).get("id")}
    except Exception as _we:
        for e in _edits:
            try:
                with open(e["path"], "w", encoding="utf-8", errors="surrogateescape") as _f:
                    _f.write(e["orig"])
            except Exception:
                pass
        _ct_end(_ch, False)
        return {"ok": False, "err": "udiff_repair write failed: %s" % str(_we)[:200], "files": []}


