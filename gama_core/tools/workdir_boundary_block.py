"""Extracted from gama_harness (gama_workdir_boundary_block); live harness context resolved at call time."""


def workdir_boundary_block(harness, name, args):
    """WORKDIR_BOUNDARY_V1: enforce the prompt's exclusive workdir for fs writes and obvious shell writes."""
    h = harness
    _workdir_directive_root = h._workdir_directive_root
    _workdir_target_allowed = h._workdir_target_allowed
    log = h.log
    re = h.re
    try:
        root, txt = _workdir_directive_root()
        if not root:
            return None
        a = args if isinstance(args, dict) else {}
        _fs_w = ("fs_write", "fs_edit", "multi_file_edit", "apply_patch", "file_put", "write_file")
        bad = []
        if str(name) in _fs_w:
            _paths = []
            for _k in ("path", "file", "filepath", "filename"):
                if a.get(_k):
                    _paths.append(str(a.get(_k)))
            if isinstance(a.get("edits"), list):
                for _e in a.get("edits"):
                    if isinstance(_e, dict):
                        for _k in ("path", "file", "filepath"):
                            if _e.get(_k):
                                _paths.append(str(_e.get(_k)))
            for _p in _paths:
                if not _workdir_target_allowed(_p, root, txt):
                    bad.append(str(_p))
        elif str(name) in ("run", "shell", "bash", "exec", "sandbox_shell", "gama_shell"):
            cmd = str(a.get("cmd") or a.get("command") or "")
            if cmd:
                _wr = bool(re.search(r"(?i)(>|>>|\btee\b|\bcp\b|\bmv\b|\binstall\b|\btouch\b|\bmkdir\b|"
                                     r"\brm\b|\bunlink\b|\btruncate\b|sed\s+-i\b|"
                                     r"\bopen\s*\(|write_text|write_bytes|Path\s*\(|os\.makedirs|os\.remove|"
                                     r"os\.rename|os\.replace|shutil\.|writeFileSync|appendFileSync|fs\.\w+\s*\()", cmd))
                if _wr:
                    for _ap in re.findall(r"(/(?:[^\s`'\"<>|;()]+))", cmd):
                        _ap = _ap.rstrip(".,;:)]")
                        if not _ap or _ap.startswith(("/dev/", "/proc/", "/sys/")):
                            continue
                        if not _workdir_target_allowed(_ap, root, txt):
                            bad.append(_ap)
        if bad:
            _u = ", ".join(dict.fromkeys(bad))[:160]
            log("WORKDIR_BOUNDARY_V1: blokiran %s van %s (targets=%s)" % (name, root[:80], _u), "warn")
            return {"ok": False, "gate": "workdir_boundary", "denied": "workdir_boundary",
                    "err": "WORKDIR_BOUNDARY_V1: radi isključivo u direktoriju %s; odbijen target van njega: %s" % (root, _u)}
        return None
    except Exception:
        return None


