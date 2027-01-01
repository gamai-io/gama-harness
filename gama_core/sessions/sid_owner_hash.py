"""Extracted from gama_harness (_sid_owner_hash) into gama_core.sessions.sid_owner_hash; live harness context resolved at call time."""


def _sid_owner_hash(harness, token, sid):
    h = harness
    try:
        import hashlib as _hl
        return _hl.sha256(("gama-sid|" + str(sid or "") + "|" + str(token or "")).encode("utf-8", "replace")).hexdigest()
    except Exception:
        return ""

