# -*- coding: utf-8 -*-
"""SELF_RESTART_GUARD_V1 (extracted from gama_harness.py): harness never restarts/kills its own service from tool loop.

Pure regex/string guard; re-exported by gama_harness for existing callers.
"""
import re as _re

# SELF_RESTART_GUARD_V1 (2026-10-21, CODE_BENCH): harness NIKAD ne restartuje/ubija sam sebe iz tool-loopa.
# The model executed a restart of its own service in the tool loop and crashed the bench -> hard guard at the execution layer.
_SELF_UNIT_RE = _re.compile(r"gama[ _\-]*harness", _re.I)
_SELF_VERBS = r"(restart|try-restart|force-reload|reload|stop|start|kill|mask|disable|killall)"

def _self_restart_block(cmd):
    """Return an err string if the command restarts/kills its own service (gama-harness), otherwise ""."""
    _s0 = str(cmd or "")
    if not _s0.strip() or not _SELF_UNIT_RE.search(_s0):
        return ""
    _s = _s0.lower()
    _v = _SELF_VERBS
    # SELF_RESTART_PATH_OK_V1 (21.12.2026): "sh workspace/out/dev/app/start.sh"
    _pats = (
        r"systemctl[^\n;&|]*\b" + _v + r"\b[^\n;&|]*gama[ _\-]*harness",
        r"service\s+[^\s]+[^\n;&|]*\b" + _v + r"\b[^\n;&|]*gama[ _\-]*harness",
        r"service\s+gama[ _\-]*harness[^\n;&|]*\b" + _v + r"\b",
        r"supervisorctl[^\n;&|]*\b" + _v + r"\b[^\n;&|]*gama[ _\-]*harness",
        r"docker[^\n;&|]*\b(restart|stop|kill|rm|pause|unpause)\b[^\n;&|]*gama[ _\-]*harness",
        r"\b(pkill|killall)\b[^\n;&|]*(?:gama[ _\-]*harness|gama_harness\.py)",
        r"\bkill\b[^\n;&|]*(?:gama[ _\-]*harness|gama_harness\.py)",
    )
    for _p in _pats:
        try:
            if _re.search(_p, _s):
                return "zabranjeno: restart sopstvenog servisa"
        except Exception:
            continue
    return ""
