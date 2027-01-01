"""Extracted from gama_harness (_ct_accept) into gama_core.storage.ct_accept; live harness context resolved at call time."""


def _ct_accept(harness, cid, token=""):
    h = harness
    _CHANGES_LOCK = h._CHANGES_LOCK
    _CT_ID_RE = h._CT_ID_RE
    _ct_index_put = h._ct_index_put
    _ct_read_manifest = h._ct_read_manifest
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
        _st = str(_man.get("status") or "")
        if _st in ("rejected", "rewound"):
            return {"ok": False, "err": "change is already %s" % _st, "id": _man.get("id"), "status": _st}
        _man["status"] = "accepted"
        _man["accepted_ts"] = time.time()
        _ct_write_manifest(_man["id"], _man)
        _ct_index_put(_man)
    return {"ok": True, "id": _man.get("id"), "status": "accepted",
            "files": [str(f.get("path")) for f in (_man.get("files") or [])]}

