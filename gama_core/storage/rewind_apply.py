"""Extracted from gama_harness (_rewind_apply) into gama_core.storage.rewind_apply; live harness context resolved at call time."""


def _rewind_apply(harness, sid, n=1, turn_index=None, restore_files=True, truncate_history=True):
    """Truncate SESSIONS[sid] to messages_len of the selected turn and restore files from the fsundo checkpoint."""
    h = harness
    _rewind_apply_unlocked = h._rewind_apply_unlocked
    _rewind_sid_lock = h._rewind_sid_lock
    # REWIND_APPLY_SID_LOCK_V1: serijalizuj apply/snapshot za isti sid; drugi sidovi ne cekaju.
    with _rewind_sid_lock(str(sid or "default")):
        return _rewind_apply_unlocked(sid, n=n, turn_index=turn_index,
                                      restore_files=restore_files, truncate_history=truncate_history)

