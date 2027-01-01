"""Extracted from gama_harness (_nt4_vault_f) into gama_core.tools.nt4_vault_f; live harness context resolved at call time."""


def _nt4_vault_f(harness, args=None):
    h = harness
    _nt4_vault_key = h._nt4_vault_key
    try:
        from cryptography.fernet import Fernet
    except Exception as _e:
        return None
    _k = _nt4_vault_key()
    if not _k:
        return None
    try:
        return Fernet(_k.encode("ascii"))
    except Exception:
        return None

