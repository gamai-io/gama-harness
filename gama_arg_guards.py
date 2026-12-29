# -*- coding: utf-8 -*-
"""ARG_INJECTION_GUARD_V1 / model id guard (extracted from gama_harness.py).

Pure regex/string validation; re-exported by gama_harness for callers.
"""
import re as _re

_SHELL_BAD = _re.compile(r"[;&|`$<>(){}\n\r]")


def _shell_arg_ok(s):
    """ARG_INJECTION_GUARD_V1: reject args/model with shell metacharacters."""
    return not bool(_SHELL_BAD.search(str(s or "")))


def _model_ok(m):
    """Allow only a safe model id (e.g. provider/model)."""
    m = str(m or "")
    # MODEL_ID_FULLMATCH_V1: $ allows a trailing newline; fullmatch rejects it.
    return (m == "") or bool(_re.fullmatch(r"[A-Za-z0-9/_.:\-]+", m))


def _input_bounds_error(text, max_chars=32000):
    """Return (http_status, body) for oversized/unreadable input, else None (INPUT_BOUNDS_V1 + GAMA_MAX_TEXT)."""
    try:
        _t = str(text or "")
        if len(_t) > 60000:
            return 413, {"ok": False, "err": "text je predugacak (%d znakova, max 60000)" % len(_t)}
        _nonword = len(_re.findall(r"[^\w\s\u0100-\u024f]", _t))
        if len(_t) > 2000 and _nonword > 0.6 * len(_t):
            return 413, {"ok": False, "err": "input is not readable text (previse simbola); posalji normalan zahtjev"}
        _mx = int(max_chars)
        if len(_t) > _mx:
            return 413, {"ok": False, "err": "text prevelik (max %d znakova)" % _mx, "len": len(_t), "max": _mx}
        return None
    except Exception:
        return None
