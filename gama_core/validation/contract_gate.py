"""Extracted from gama_harness (gama_contract_gate); live harness context resolved at call time."""


def contract_gate(harness, sid, out):
    """Returns {ok, violations, contract, files} or None if the contract has nothing verifiable."""
    h = harness
    _contract_check_files = h._contract_check_files
    _contract_get = h._contract_get
    _deliverable_problems = h._deliverable_problems
    _re = h._re
    _shell_cmd_writes = h._shell_cmd_writes
    os = h.os
    try:
        c = _contract_get(sid)
        if not c or not (c.get("limits") or c.get("required") or c.get("deliverables")):
            return None
        _missing_del = [str(p) for p in (c.get("deliverables") or []) if str(p or "").strip() and not os.path.isfile(str(p))]
        files = []
        # CONTRACT_WRITES_ONLY_V1 (2026-12-15, root-cause audit): contract limit smije gledati
        try:
            import gama_turnplan as _TPcw
            _wtools = set(_TPcw.WRITE_TOOLS) | {"run", "shell", "bash", "test_run"}
        except Exception:
            _wtools = {"fs_write", "fs_edit", "apply_patch", "file_put", "write_file", "multi_file_edit",
                       "run", "shell", "bash", "test_run"}
        for t in ((out or {}).get("trajectory") or []):
            if not isinstance(t, dict) or not t.get("ok"):
                continue
            _tn = str(t.get("tool") or t.get("name") or "")
            if _tn not in _wtools:
                continue
            a0 = t.get("args") or t.get("arg") or {}
            if isinstance(a0, dict):
                _cmd0 = str(a0.get("cmd") or a0.get("command") or a0.get("script") or "")
                if _tn in ("run", "shell", "bash", "test_run") and not _shell_cmd_writes(_cmd0):
                    continue
                for k in ("path", "file", "dst"):
                    v = a0.get(k)
                    if isinstance(v, str) and os.path.isfile(v):
                        files.append(v)
                for k in ("cmd", "command", "script"):
                    v = a0.get(k)
                    if isinstance(v, str) and v:
                        for p in _re.findall(r"(/[\w./@+-]+\.(?:csv|tsv|xlsx|xlsm|docx|pdf|json|txt|md))", v)[:6]:
                            if os.path.isfile(p):
                                files.append(p)
        for k in ("file", "path"):
            v = (out or {}).get(k)
            if isinstance(v, str) and os.path.isfile(v):
                files.append(v)
        files = list(dict.fromkeys(files))
        _vdel = [{"kind": "deliverable", "where": os.path.basename(p), "expected": p, "actual": "nije nadjen",
                   "hint": "write the requested file to the specified path"} for p in _missing_del[:3]]
        try:  # CONTRACT_DELIV_STUB_V1 (CMP6): postojeci placeholder/stub se tretira kao nedovrsen deliverable
            for _dpv in (c.get("deliverables") or []):
                if not _dpv or _dpv in _missing_del or not os.path.isfile(str(_dpv)):
                    continue
                _prv = _deliverable_problems([str(_dpv)])
                if _prv:
                    _vdel.append({"kind": "deliverable", "where": os.path.basename(str(_dpv)),
                                  "expected": str(_dpv), "actual": "stub/placeholder",
                                  "hint": str((_prv[0] or {}).get("why") or "popuni deliverable sadrzajem")})
        except Exception:
            pass
        if not files and not _vdel:
            return None
        viol = _vdel + _contract_check_files(files, c)
        return {"ok": not viol, "violations": viol, "files": [os.path.basename(x) for x in files[:5]],
                "checked": {"limits": len(c.get("limits") or []), "required": len(c.get("required") or []),
                            "deliverables": len(c.get("deliverables") or [])}}
    except Exception:
        return None


