# -*- coding: utf-8 -*-
"""HC input guards (extracted from gama_harness.py).

Pure regex/string validation; re-exported by gama_harness for callers.
"""
import re as _re

_HC_PROG_RE = _re.compile(r"^[A-Za-z0-9 ._\\/:+-]{1,200}$")
_HC_PROG_BAD = (";", "&", "|", "$", "`", "(", ")", "<", ">", "\n", "\r", "%", "!")
_HC_TEXT_BAD = ("`", "$", ";", "&", "|", "<", ">")


def _hc_guard_prog(prog):
    """Return (clean_prog, None) or (None, error). Allows only the program name and arguments."""
    p = str(prog or "").strip()
    if not p:
        return None, {"ok": False, "err": "no program"}
    if len(p) > 200 or not _HC_PROG_RE.match(p) or any(b in p for b in _HC_PROG_BAD):
        return None, {"ok": False, "err": "nedozvoljen znak"}
    return p, None


def _hc_guard_text(txt, maxlen=20000):
    """Return (clean_text, None) or (None, error). Blocks shell metacharacters, allows diacritics."""
    t = str("" if txt is None else txt)
    if len(t) > int(maxlen):
        return None, {"ok": False, "err": "tekst predugacak (max %d)" % int(maxlen)}
    if any(b in t for b in _HC_TEXT_BAD):
        return None, {"ok": False, "err": "nedozvoljen znak"}
    return t, None
