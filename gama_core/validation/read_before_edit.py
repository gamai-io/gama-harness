"""Extracted from gama_harness (_read_before_edit) into gama_core.validation.read_before_edit; live harness context resolved at call time."""

import re as _re


def _rbe_patch_paths(args, os, h=None):
    """Parse target file paths from apply_patch args (git diff + codex patch headers)."""
    a = args if isinstance(args, dict) else {}
    parts = []
    for k in ("patch", "input", "diff", "text"):
        v = a.get(k)
        if isinstance(v, str) and v.strip():
            parts.append(v)
    ptxt = "\n".join(parts)
    paths = []
    if ptxt:
        for ln in ptxt.splitlines():
            p = ""
            if ln.startswith("*** "):
                m = _re.match(r"\*\*\* (?:Update|Add|Delete) File:\s*(.+?)\s*$", ln)
                if m:
                    p = m.group(1).strip()
            elif ln.startswith("diff --git "):
                sp = ln.split()
                if len(sp) >= 4:
                    p = sp[3]
                    if p.startswith("b/"):
                        p = p[2:]
            elif ln.startswith("+++ ") or ln.startswith("--- "):
                p = ln[4:].strip().split("\t")[0].strip()
                if p.startswith("a/") or p.startswith("b/"):
                    p = p[2:]
            if not p or p == "/dev/null":
                continue
            if p not in paths:
                paths.append(p)
    base = ""
    for k in ("repo", "cwd", "workdir", "root"):
        v = a.get(k)
        if isinstance(v, str) and v.strip():
            base = v.strip()
            break
    if not base and h is not None:
        try:
            base = str(getattr(h, "WORKDIR", "") or "").strip()
        except Exception:
            base = ""
    out = []
    for p in paths:
        rp = p
        try:
            if hasattr(os, "path") and hasattr(os.path, "expanduser"):
                rp = os.path.expanduser(rp)
            if base and not os.path.isabs(rp):
                rp = os.path.join(base, rp)
        except Exception:
            pass
        if rp not in out:
            out.append(rp)
    return out


def _rbe_target_paths(name, args, os, h=None):
    """Target paths for read-before-edit / stale-read guard by tool name."""
    a = args if isinstance(args, dict) else {}
    nm = str(name or "")
    if nm == "multi_file_edit":
        out = []
        for e in (a.get("edits") or []):
            if isinstance(e, dict):
                p = e.get("path") or e.get("file") or e.get("filePath")
                if p:
                    sp = str(p)
                    if sp not in out:
                        out.append(sp)
        return out
    if nm == "apply_patch":
        out = _rbe_patch_paths(a, os, h)
        if not out:
            p = a.get("path") or a.get("file") or a.get("filePath")
            if p:
                out.append(str(p))
        return out
    p = a.get("path") or a.get("file") or a.get("filePath") or ""
    return [str(p)] if p else []


def _rbe_env_on(name, os_mod=None):
    try:
        _os = os_mod
        return str(_os.environ.get(name, "0")).strip().lower() in ("1", "true", "on", "yes")
    except Exception:
        return False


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
        if str(name) not in ("fs_edit", "fs_write", "multi_file_edit", "apply_patch"):
            return None
        _a = args if isinstance(args, dict) else {}
        _paths = _rbe_target_paths(name, _a, os, h)
        _sid = _cur_sid_any()
        _all_sizes = _rbe_env_on("GAMA_READ_BEFORE_EDIT_ALL", os)
        _full_req = _rbe_env_on("GAMA_READ_BEFORE_EDIT_FULL", os)
        _full_set = getattr(h, "_READ_FULL", None)
        for _p in _paths:
            try:
                _ap = os.path.abspath(_p)
                if not os.path.isfile(_ap):
                    continue
                if not _all_sizes and os.path.getsize(_ap) < 4096:
                    continue
                _was_read = False
                if _full_req and _full_set is not None:
                    _was_read = ((_sid, _ap) in _full_set or
                                 (_sid, os.path.realpath(_ap)) in _full_set)
                else:
                    _was_read = ((_sid, _ap) in _READ_ANY or
                                 (_sid, os.path.realpath(_ap)) in _READ_ANY)
                if _was_read:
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
