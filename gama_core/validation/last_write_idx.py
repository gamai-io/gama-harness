"""Extracted from gama_harness (_last_write_idx) into gama_core.validation.last_write_idx; live harness context resolved at call time."""


def _last_write_idx(harness, traj):
    """Index of the last CODE/data change. Includes shell writes of code files (heredoc/sed/tee).
    FINAL_ANSWER_MD_IGNORE_V1 (CMP6): writing AGENT_FINAL_ANSWER.md / report .md AFTER the code edit and
    green test must not become "last edit" (otherwise claim-verify/FTV think test was not run after last change)."""
    h = harness
    _shell_code_write = h._shell_code_write
    try:
        _cand = []
        for _k, _t in enumerate(traj or []):
            if not isinstance(_t, dict):
                continue
            _tn = str(_t.get("tool") or "")
            if _tn in ("fs_write", "fs_edit", "multi_file_edit", "apply_patch",
                       "file_put", "write_file"):
                if _t.get("ok"):
                    _a = _t.get("args") or {}
                    _p = str(_a.get("path") or _a.get("file") or _a.get("filename") or "")
                    _cand.append((_k, _p))
            elif _tn in ("run", "shell", "bash") and _t.get("ok"):
                _a = _t.get("args") or {}
                _c = str(_a.get("cmd") or _a.get("command") or "")
                if _c and _shell_code_write(_c, _a.get("cwd") or _a.get("workdir")):
                    _cand.append((_k, ""))  # shell code write counts as code change
        if not _cand:
            return -1
        def _is_doc_aux(_p):
            _pl = str(_p or "").lower()
            return _pl.endswith((".md", ".markdown", ".txt", ".rst", ".log"))
        _non = [_k for _k, _p in _cand if not _p or not _is_doc_aux(_p)]
        return _non[-1] if _non else _cand[-1][0]
    except Exception:
        return -1

