"""Extracted from gama_harness (gama_project_rules_for); live harness context resolved at call time."""


def project_rules_for(harness, text, cap=6000):
    """PROJECT_RULES_V1 (2026-11-28): rules from the PROJECT of the task (not just from cwd).

    Order: <proj>/AGENTS.md, <proj>/CLAUDE.md, <proj>/.cursorrules, <proj>/.gama/rules.md,
    then if project = cwd, also cwd/AGENTS.md. Returns (file_name, text) or ("", "").
    """
    h = harness
    _code_project_dir = h._code_project_dir
    _fs_deny_name = h._fs_deny_name
    _re = h._re
    _safe_mode_on = h._safe_mode_on
    os = h.os
    if _safe_mode_on():
        return ("", "")
    try:
        _proj = ""
        try:
            _proj = os.environ.get("GAMA_PROJECT_DIR") or _code_project_dir(str(text or "")) or ""
        except Exception:
            _proj = ""
        _cands = []
        # PROJECT_RULES_V2 (2026-12-04, jaz iz Claude Code analize): pravila se traze iz PROJEKTA
        _bases = []
        for _b0 in ([_proj] if _proj else []) + [os.getcwd()]:
            if not _b0:
                continue
            _d = os.path.abspath(_b0)
            while True:
                if _d not in _bases:
                    _bases.append(_d)
                _nd = os.path.dirname(_d.rstrip("/"))
                if _nd == _d or not _nd:
                    break
                _d = _nd
        for _base in _bases:
            for _n in ("AGENTS.md", "CLAUDE.md", "CLAUDE.local.md", "GEMINI.md", ".cursorrules", ".clinerules", os.path.join(".gama", "rules.md")):
                _cands.append(os.path.join(_base, _n))
        _seen = set()
        for _fp in _cands:
            try:
                _rp = os.path.realpath(_fp)
                if _rp in _seen or not os.path.isfile(_rp):
                    continue
                _seen.add(_rp)
                _b = open(_rp, encoding="utf-8", errors="replace").read().strip()
                if _b:
                    _parts = [_b]
                    _budget = cap - len(_b)
                    for _im in _re.finditer(r"(?m)^\s*@([\w./\\-]{3,200})\s*$", _b):
                        if _budget <= 200:
                            break
                        _ip = _im.group(1)
                        if not os.path.isabs(_ip):
                            _ip = os.path.join(os.path.dirname(_rp), _ip)
                        try:
                            _irp = os.path.realpath(_ip)
                            _root_imp = os.path.realpath(os.path.dirname(_rp))
                            # IMPORT_CONFINE_V1: imports must stay inside the rules file's dir and not be secrets.
                            if not (_irp == _root_imp or _irp.startswith(_root_imp + os.sep)):
                                continue
                            try:
                                if _fs_deny_name(_irp):
                                    continue
                            except Exception:
                                pass
                            if not (os.path.isfile(_irp) and os.path.getsize(_irp) <= 256 * 1024):
                                continue
                            if _irp not in _seen:
                                _seen.add(_irp)
                                _ib = open(_irp, encoding="utf-8", errors="replace").read().strip()
                                if _ib:
                                    _parts.append("--- %s ---\n%s" % (os.path.basename(_irp), _ib[:max(200, _budget)]))
                                    _budget -= len(_parts[-1])
                        except Exception:
                            continue
                    _b = "\n\n".join(_parts)
                if _b:
                    try:
                        import gama_memory_bank as _MB
                        _mbp = _MB.prompt_block(os.path.dirname(_rp) or (_proj or os.getcwd()),
                                                max_chars=min(4000, max(500, cap - len(_b))))
                        if _mbp:
                            _b = _b + "\n\n## MEMORY BANK\n" + _mbp
                    except Exception:
                        pass
                    return os.path.basename(_fp), _b[:cap]
            except Exception:
                continue
    except Exception:
        pass
    try:
        import gama_memory_bank as _MB2
        _mbp2 = _MB2.prompt_block(os.environ.get("GAMA_PROJECT_DIR") or os.getcwd(),
                                  max_chars=min(4000, cap))
        if _mbp2:
            return "memory-bank.md", _mbp2[:cap]
    except Exception:
        pass
    return "", ""


