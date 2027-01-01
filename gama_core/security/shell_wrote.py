"""Extracted from gama_harness (_shell_wrote) into gama_core.security.shell_wrote; live harness context resolved at call time."""


def _shell_wrote(harness, traj):
    """SHELL_WRITE_COUNTS_V1 (2026-12-13): `echo hi > file` via shell IS a write.
    Proof: the task 'create file proba.txt' did the work via shell, but CODE_WORK_GATE
    kept asking for fs_edit for 2+ minutes (nudge 1/3, 2/3...)."""
    h = harness
    _re = h._re
    try:
        for _t in (traj or []):
            if not isinstance(_t, dict) or not _t.get("ok"):
                continue
            if str(_t.get("tool") or "") not in ("run", "shell", "bash", "test_run"):
                continue
            if _t.get("wrote"):
                return True
            _c = str((_t.get("args") or {}).get("cmd") or (_t.get("args") or {}).get("command") or "")
            if _re.search(r"(>|>>|\btee\b|<<\s*['\"]?EOF|\bsed -i\b|\bpython3? -)", _c):
                return True
    except Exception:
        pass
    return False

