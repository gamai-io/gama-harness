"""Extracted from gama_harness (_ct_get) into gama_core.storage.ct_get; live harness context resolved at call time."""


def _ct_get(harness, cid, include_diff=True, token=""):
    h = harness
    _ct_file_diff = h._ct_file_diff
    _ct_read_manifest = h._ct_read_manifest
    _sid_owner_hash = h._sid_owner_hash
    _man = _ct_read_manifest(cid)
    if not _man:
        return {"ok": False, "err": "change does not exist", "id": str(cid or "")[:64]}
    if token and _man.get("owner") and _sid_owner_hash(token, _man.get("sid")) != str(_man.get("owner")):
        return {"ok": False, "err": "change does not exist", "id": str(cid or "")[:64]}
    _files = []
    for _f in (_man.get("files") or []):
        if not isinstance(_f, dict):
            continue
        _rec = {k: _f.get(k) for k in ("path", "existed", "before_sha", "after_sha", "before_path",
                                       "after_path", "size_before", "size_after")}
        if include_diff:
            _rec["diff"] = _ct_file_diff(_f.get("path"), _f.get("before_path"), _f.get("after_path"),
                                         bool(_f.get("existed")))
        _files.append(_rec)
    _r = {k: v for k, v in _man.items() if k != "files"}
    _r["files"] = _files
    _r["ok"] = True
    return _r

