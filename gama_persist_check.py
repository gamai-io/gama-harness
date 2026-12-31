"""Extracted from gama_harness (gama_persist_check); live harness context resolved at call time."""


def persist_check(harness, out, t0):
    """PERSIST_CHECK_V1 (2026-12-02): fs_write/fs_edit that claims ok, but the file was not changed.

    Finding from SWE analysis (task 5103): the agent reported `fs_edit ok`, but there was no
    change in the repo (working copy/sandbox was not applied). Such a "success" is a lie and must
    be turned into ok=false with the exact reason.
    """
    h = harness
    _gate_fail = h._gate_fail
    _harbor_bridge_active = h._harbor_bridge_active
    _re = h._re
    log = h.log
    os = h.os
    try:
        if not isinstance(out, dict):
            return out
        if _harbor_bridge_active():
            return out
        _traj = out.get("trajectory") or []
        _phantom = []
        for _idx, _t in enumerate(_traj):
            if not isinstance(_t, dict) or not _t.get("ok"):
                continue
            if str(_t.get("tool")) not in ("fs_write", "fs_edit", "multi_file_edit", "apply_patch", "file_put"):
                continue
            _a = _t.get("args") or {}
            _paths = []
            if str(_t.get("tool")) == "multi_file_edit":
                for _e in (_a.get("edits") or []):
                    if isinstance(_e, dict):
                        _paths.append(str(_e.get("path") or ""))
            else:
                _paths.append(str(_a.get("path") or _a.get("file") or ""))
            for _p in _paths:
                if not _p or not os.path.isabs(_p) or _p in _phantom:
                    continue
                try:
                    if not os.path.exists(_p):
                        # TEMP_REMOVED_V1 (QBank): a temp/probe/fixture file intentionally removed or
                        # moved by a later shell step is not a phantom write.
                        _bn = os.path.basename(_p)
                        _later_cmds = []
                        for _x in _traj[_idx + 1:]:
                            if not isinstance(_x, dict):
                                continue
                            if str(_x.get("tool") or "") not in ("shell", "run", "bash", "exec", "sandbox_shell"):
                                continue
                            _xa = _x.get("args") or {}
                            _later_cmds.append(str(_xa.get("cmd") or _xa.get("command") or ""))
                        _later = "\n".join(_later_cmds)
                        if _bn and _bn in _later and _re.search(r"(?i)(\brm\b|\bmv\b|unlink|move|delete|os\.remove|shutil\.rmtree|cleanup|trap\b)", _later):
                            continue
                        _phantom.append(_p)
                    elif os.path.getmtime(_p) < (float(t0) - 1.0):
                        _phantom.append(_p)
                except Exception:
                    continue
        if _phantom:
            out["ok"] = False
            out["phantom_write"] = _phantom[:5]
            _gate_fail(out, "phantom_write")
            _msg = ("Izmjena NIJE perzistirana na disk (fajlovi bez novog mtime): %s. "
                    "Ovo nije uspjeh — ponovi upis i provjeri sadrzaj." % ", ".join(_phantom[:3]))
            out["say"] = (_msg + "\n" + str(out.get("say") or ""))[:4000]
            try:
                log("PERSIST_CHECK_V1: phantom write %s" % ",".join(_phantom[:3]), "warn")
            except Exception:
                pass
        return out
    except Exception:
        return out


