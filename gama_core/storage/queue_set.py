"""Extracted from gama_harness (_queue_set) into gama_core.storage.queue_set; live harness context resolved at call time."""


def _queue_set(harness, sid, items):
    h = harness
    _QUEUE_LOCK = h._QUEUE_LOCK
    _queue_load_all = h._queue_load_all
    _queue_save_all = h._queue_save_all
    _secret_scrub = h._secret_scrub
    os = h.os
    time = h.time
    _sid = str(sid or "").strip()
    if not _sid:
        return False
    with _QUEUE_LOCK:
        _d = _queue_load_all()
        if items:
            _clean = []
            for _it in (items or [])[:50]:
                if isinstance(_it, dict) and (str(_it.get("text") or "").strip() or _it.get("files")):
                    _fl = []
                    for _f in (_it.get("files") if isinstance(_it.get("files"), list) else [])[:8]:
                        if isinstance(_f, dict):
                            _fl.append({"filename": os.path.basename(str(_f.get("filename") or ""))[:200],
                                        "path": str(_f.get("path") or "")[:500],
                                        "is_image": bool(_f.get("is_image")),
                                        "is_audio": bool(_f.get("is_audio")),
                                        "mime": str(_f.get("mime") or "")[:100]})
                    _clean.append({"id": str(_it.get("id") or "")[:64],
                                   "text": _secret_scrub(str(_it.get("text") or ""))[:8000],
                                   "files": _fl,
                                   "ts": _it.get("ts") or int(time.time() * 1000)})
            _d[_sid] = _clean
        else:
            _d.pop(_sid, None)
        if len(_d) > 2000:
            for _k in list(_d.keys())[:-2000]:
                _d.pop(_k, None)
        return _queue_save_all(_d)

