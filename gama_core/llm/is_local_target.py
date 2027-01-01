"""Extracted from gama_harness (_is_local_target) into gama_core.llm.is_local_target; live harness context resolved at call time."""


def _is_local_target(harness, node):
    h = harness
    IS_SELF_localnode = h.IS_SELF_localnode
    _LOCAL_SELF_ALIASES = h._LOCAL_SELF_ALIASES
    _SELF_HOSTNAME = h._SELF_HOSTNAME
    n = str(node or "").lower()
    if n in _LOCAL_SELF_ALIASES:
        return True
    if n and _SELF_HOSTNAME and n == _SELF_HOSTNAME:   # KUCA_REMOTE_FIX_V1: stvarni hostname (npr. host-gateway)
        return True
    if IS_SELF_localnode and n in ("localnode", "localnodeu"):
        return True
    return False

