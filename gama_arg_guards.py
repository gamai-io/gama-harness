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
