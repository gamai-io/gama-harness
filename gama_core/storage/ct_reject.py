"""Extracted from gama_harness (_ct_reject) into gama_core.storage.ct_reject; live harness context resolved at call time."""


def _ct_reject(harness, cid, token=""):
    h = harness
    _CHANGES_LOCK = h._CHANGES_LOCK
    _CT_ID_RE = h._CT_ID_RE
    _ct_index_put = h._ct_index_put
    _ct_read_manifest = h._ct_read_manifest
    _ct_restore = h._ct_restore
    _ct_write_manifest = h._ct_write_manifest
    _sid_owner_hash = h._sid_owner_hash
    time = h.time
    if not _CT_ID_RE.match(str(cid or "")):
        return {"ok": False, "err": "neispravan change id", "id": str(cid or "")[:64]}
    with _CHANGES_LOCK:
        _man = _ct_read_manifest(cid)
        if not _man:
            return {"ok": False, "err": "change does not exist", "id": str(cid or "")[:64]}
        if token and _man.get("owner") and _sid_owner_hash(token, _man.get("sid")) != str(_man.get("owner")):
            return {"ok": False, "err": "change does not exist", "id": str(cid or "")[:64]}
        _r = _ct_restore(_man.get("files") or [])
        if not _r.get("ok"):
            return {"ok": False, "conflict": True, "id": _man.get("id"),
                    "restored": _r.get("restored") or [], "removed": _r.get("removed") or [],
                    "conflicts": _r.get("conflicts") or [], "status": _man.get("status"),
                    "err": "conflict: file changed after change (nothing was changed)"}
        _man["status"] = "rejected"
        _man["rejected_ts"] = time.time()
        _ct_write_manifest(_man["id"], _man)
        _ct_index_put(_man)
    return {"ok": True, "id": _man.get("id"), "status": "rejected", "conflict": False,
            "restored": _r.get("restored"), "removed": _r.get("removed")}

