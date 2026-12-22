# -*- coding: utf-8 -*-
"""Jedan verdikt iz dokaza (wrapper oko gama_verifier + evidence bundlea)."""
def verify(text, trajectory, out=None, code_task=False, write_intent=False, bundle=None):
    try:
        import gama_verifier as _V
        r = _V.verify(text, trajectory, out or {}, code_task=code_task, write_intent=write_intent)
        if bundle and isinstance(bundle, dict):
            r["denied"] = int(r.get("denied") or 0)
        return r
    except Exception as e:
        return {"status": "unverified", "reason": "verifier error: %s" % str(e)[:80], "gate": ""}
