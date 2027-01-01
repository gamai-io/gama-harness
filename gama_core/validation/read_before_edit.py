"""Extracted from gama_harness (_read_before_edit) into gama_core.validation.read_before_edit; live harness context resolved at call time."""


def _read_before_edit(harness, name, args):
    """READ_BEFORE_EDIT_V1 (2026-12-03): don't allow editing a large, UNREAD file.

    opencode/Claude practice: read before editing. Measured: agents often edited the wrong
    function (5495), without even reading the body. Gate applies only to existing files >4 KB;
    new files and small files pass. Fail-open on any doubt.
    """
    h = harness
    _READ_ANY = h._READ_ANY
    _cur_sid_any = h._cur_sid_any
    log = h.log
    os = h.os
    try:
        if str(os.environ.get("GAMA_READ_BEFORE_EDIT", "1")).strip().lower() in ("0", "false", "off", "no"):
            return None
        if str(name) not in ("fs_edit", "fs_write", "multi_file_edit"):
            return None
        _a = args if isinstance(args, dict) else {}
        _paths = []
        if str(name) == "multi_file_edit":
            for _e in (_a.get("edits") or []):
                if isinstance(_e, dict) and _e.get("path"):
                    _paths.append(str(_e.get("path")))
        else:
            _p = str(_a.get("path") or _a.get("file") or "")
            if _p:
                _paths.append(_p)
        _sid = _cur_sid_any()
        for _p in _paths:
            try:
                _ap = os.path.abspath(_p)
                if not os.path.isfile(_ap) or os.path.getsize(_ap) < 4096:
                    continue
                if (_sid, _ap) in _READ_ANY or (_sid, os.path.realpath(_ap)) in _READ_ANY:
                    continue
                log("READ_BEFORE_EDIT_V1: blokiran %s %s (nije procitan)" % (name, os.path.basename(_ap)))
                return {"ok": False, "blocked": "read_before_edit",
                        "err": ("READ_BEFORE_EDIT_V1: nisi procitao %s (%d B). Prvo ga procitaj "
                                "(fs_read path=%s, po potrebi offset/limit), pa tek onda mijenjaj — "
                                "inace rizikujes da promijeniti pogresnu funkciju."
                                % (os.path.basename(_ap), os.path.getsize(_ap), _ap))}
            except Exception:
                continue
    except Exception:
        return None
    return None

