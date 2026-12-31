"""Extracted from gama_harness (gama_claimed_symbols_missing); live harness context resolved at call time."""


def claimed_symbols_missing(harness, say, traj, text=None):
    """CLAIM_SYMBOL_GATE_V1 (2026-11-27): claim "extracted function X" must exist in the file.

    Proof of error: "extract normalize(row) ... run tests" -> answer claims that
    `normalize` was extracted, pytest passes (tests don't call it), and `def normalize` is NOT in lib.py.
    Returns a list of names that were claimed but do not exist as def in the modified files.
    """
    h = harness
    _code_project_dir = h._code_project_dir
    _re = h._re
    os = h.os
    try:
        _files = []
        for _t in (traj or []):
            if not isinstance(_t, dict) or not _t.get("ok"):
                continue
            if str(_t.get("tool") or "") not in ("fs_write", "fs_edit", "apply_patch", "multi_file_edit",
                                                 "write_file", "file_put"):
                continue
            _p = str((_t.get("args") or {}).get("path") or ( _t.get("args") or {}).get("file") or "")
            if _p and os.path.isfile(_p):
                _files.append(_p)
        _repo = None
        try:
            if text:
                _repo = os.environ.get("GAMA_PROJECT_DIR") or _code_project_dir(text)
        except Exception:
            _repo = None
        if not _files and not _repo:
            return []
        _src = ""
        for _fp in _files[-8:]:
            try:
                with open(_fp, "r", encoding="utf-8", errors="replace") as _f:
                    _src += "\n" + _f.read()
            except Exception:
                continue
        if not _src:
            return []
        _names = set()
        for _m in _re.finditer(r"(?i)(?:izdvoj\w*|napravio\w*|napravi\w*|dodao\w*|dodat\w*|kreira\w*|"
                               r"defini\w*|implementira\w*)\s+(?:novu\s+|novi\s+)?"
                               r"(?:funkcij\w*|metod\w*|helper\w*)\s+`?([A-Za-z_][A-Za-z0-9_]{2,})`?", str(say or "")):
            _names.add(_m.group(1))
        # (`max(...)`, `Typer(...)`, `argparse.ArgumentParser(...)`) as a claim that it is
        # SYMBOL_ANY_LANG_V1: def (Python), func (Go), function/fn (JS/Rust), const X = (JS/TS)
        _def_re = (r"(?m)^\s*(?:(?:async\s+)?def|func|function|fn|defp|pub\s+fn|public\s+\w+|"
                   r"static\s+\w+|private\s+\w+|protected\s+\w+)\s+%s\b|"
                   r"^\s*(?:const|let|var)\s+%s\s*=\s*(?:async\s*)?\(|"
                   r"^\s*%s\s*[:=]\s*(?:async\s*)?\(")
        _missing = [n for n in _names
                    if not _re.search(_def_re % (_re.escape(n), _re.escape(n), _re.escape(n)), _src)]
        if _missing and _repo and os.path.isdir(_repo):
            _seen = 0
            _found = set()
            for _root, _dirs, _fs in os.walk(_repo):
                _dirs[:] = [d for d in _dirs if d not in (".git", "__pycache__", ".venv", "venv", "node_modules")]
                for _fn in _fs:
                    if not _fn.endswith(".py"):
                        continue
                    _seen += 1
                    if _seen > 300:
                        break
                    try:
                        with open(os.path.join(_root, _fn), "r", encoding="utf-8", errors="replace") as _f:
                            _bt = _f.read()
                    except Exception:
                        continue
                    for _n in list(_missing):
                        if _re.search(r"(?m)^\s*(?:async\s+)?def\s+%s\b" % _re.escape(_n), _bt):
                            _found.add(_n)
                if _seen > 300 or len(_found) == len(_missing):
                    break
            _missing = [n for n in _missing if n not in _found]
        return _missing[:5]
    except Exception:
        return []


