"""Extracted from gama_harness (_scope_task_files) into gama_core.tools.scope_task_files; live harness context resolved at call time."""


def _scope_task_files(harness, sid=""):
    """WRITE_SCOPE_V1: absolute EXISTING local files that the task names.

    URLs from problem statement (github/blob/..., httpbin, docs links) and environment
    paths (venv) are NOT task target files — previously as `own` they blocked a correct
    fs_edit on the actual repo file (proof: SWE-bench mini20 run 17.12).
    """
    h = harness
    _re = h._re
    _scope_repo_root = h._scope_repo_root
    _scope_text_for = h._scope_text_for
    os = h.os
    try:
        t = str(_scope_text_for(sid) or "")
        t = _re.sub(r"(?i)\b(?:https?|ftp)://\S+", " ", t)
        paths = _re.findall(r"(?<![\w:/])/[\w./@+-]+\.[A-Za-z0-9]{1,8}", t)
        _root = _scope_repo_root(sid)
        out = set()
        for x in paths:
            if _re.search(r"(?i)^(?:test_|conftest)", os.path.basename(x)):
                continue
            ap = os.path.abspath(x)
            if _root and not (ap == _root or ap.startswith(_root + os.sep)):
                continue
            if os.path.isfile(ap):
                out.add(ap)
        return out
    except Exception:
        return set()

