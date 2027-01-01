"""Extracted from gama_harness (gama_empty_args_autofill); live harness context resolved at call time."""


def empty_args_autofill(harness, name, text, messages):
    """EMPTY_ARGS_AUTOFILL_V1 (2026-11-18): the model occasionally sends a tool-call with empty
    args (run/fs_write/shell). For CODE tasks fill them from the last code-block in the assistant
    message — deterministically, without guessing intent. Returns args dict or None."""
    h = harness
    _AUTO_CODE_FILE = h._AUTO_CODE_FILE
    _CUR_SID_V = h._CUR_SID_V
    _is_code_task = h._is_code_task
    _re = h._re
    os = h.os
    time = h.time
    try:
        if name not in ("run", "shell", "fs_write", "fs_edit"):
            return None
        if not _is_code_task(str(text or "")):
            return None
        _asst = ""
        for _m in reversed(messages or []):
            if isinstance(_m, dict) and str(_m.get("role") or "") == "assistant":
                _asst = str(_m.get("content") or "")
                break
        if not _asst:
            return None
        _mm = _re.search(r"```(?:python|py|sh|bash)?\s*\n(.*?)```", _asst, _re.S)
        if not _mm:
            return None
        _code = _mm.group(1).strip("\n")
        if len(_code) < 20:
            return None
        _sid = str(_CUR_SID_V.get() or "")
        if name == "fs_write":
            _fp = "/tmp/auto_%d.py" % int(time.time() * 1000)
            os.makedirs("/tmp", exist_ok=True)
            try:
                open(_fp, "w", encoding="utf-8").write(_code[:20000])
            except Exception:
                return None
            _AUTO_CODE_FILE[_sid] = _fp
            return {"path": _fp, "content": _code}
        if name in ("run", "shell"):
            _fp = _AUTO_CODE_FILE.get(_sid)
            if not _fp:
                _fp = "/tmp/auto_%d.py" % int(time.time() * 1000)
                os.makedirs("/tmp", exist_ok=True)
                try:
                    open(_fp, "w", encoding="utf-8").write(_code[:20000])
                except Exception:
                    return None
                _AUTO_CODE_FILE[_sid] = _fp
            return {"cmd": "python3 -I %s" % _fp}
    except Exception:
        return None
    return None


