"""Extracted from gama_harness (_view_gate) into gama_core.validation.view_gate; live harness context resolved at call time."""


def _view_gate(harness, name, args):
    """VIEW_GATE_V1 (2026-12-03, measured): `cat/less/more <file>` that was already read via
    fs_read is pure re-reading (957/1203 view commands were on an already-read file).
    Tier A only: exact `cat <file>` without pipe/redirect. `sed -n` (ranges) and `sed -i` (edit)
    are NOT touched. Fail-open on any doubt.
    """
    h = harness
    _READ_FULL = h._READ_FULL
    _VIEW_CMDS = h._VIEW_CMDS
    _cur_sid_any = h._cur_sid_any
    _cwd_effective = h._cwd_effective
    log = h.log
    os = h.os
    try:
        if str(os.environ.get("GAMA_VIEW_GATE", "1")).strip().lower() in ("0", "false", "off", "no"):
            return None
        if str(name) not in ("run", "shell", "bash", "exec"):
            return None
        _cmd = str((args or {}).get("cmd") or (args or {}).get("command") or "").strip()
        if not _cmd or any(c in _cmd for c in "|><;&`$("):
            return None
        import shlex as _shl
        _av = _shl.split(_cmd)
        if not _av or _av[0] not in _VIEW_CMDS or len(_av) != 2:
            return None
        _p = _av[1]
        _base = str((args or {}).get("cwd") or (args or {}).get("workdir") or _cwd_effective() or os.getcwd())
        _ap = os.path.abspath(_p if os.path.isabs(_p) else os.path.join(_base, _p))
        _sid = _cur_sid_any()
        if (_sid, _ap) in _READ_FULL or (_sid, os.path.realpath(_ap)) in _READ_FULL:
            try:
                log("VIEW_GATE_V1: blokiran %s %s (vec procitan)" % (_av[0], os.path.basename(_ap)))
            except Exception:
                pass
            # legitimate command counted as FAILURE in the trajectory (NO_PROGRESS/RED_LOOP_CAP).
            # Now: skipped without error (ok=True, skipped), with a hint to the model.
            _msg = ("VIEW_GATE_V1: fajl %s si vec procitao kroz fs_read u ovoj sesiji — "
                    "citanje shellom je preskoceno (nista nije izvrseno). Koristi ono sto si "
                    "procitao, ili fs_read sa offset/limit za novi opseg." % os.path.basename(_ap))
            if str(os.environ.get("GAMA_VIEW_GATE_SOFT", "1")).strip().lower() in ("0", "false", "off", "no"):
                return {"ok": False, "blocked": "view_gate", "err": _msg}
            return {"ok": True, "skipped": True, "gate_skip": "view_gate", "blocked": "view_gate",
                    "say": _msg, "note": _msg}
    except Exception:
        return None
    return None

