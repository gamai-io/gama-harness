"""Extracted from gama_harness (_media_post) into gama_core.media.media_post; live harness context resolved at call time."""


def _media_post(harness, path, fields, ext):
    h = harness
    CONFIG = h.CONFIG
    DATA_DIR = h.DATA_DIR
    os = h.os
    requests = h.requests
    time = h.time
    if requests is None:
        return {"ok": False, "err": "requests is not installed"}
    base = str(CONFIG.get("media_base") or "http://127.0.0.1:8096").rstrip("/")
    try:
        r = requests.post(base + path, data=fields, timeout=15)  # IMG_LOCAL_FALLBACK_V1: kratko, pa lokalni fallback
        if r.ok and r.content:
            d = os.path.join(DATA_DIR, "out")
            try:
                os.makedirs(d, exist_ok=True)
            except Exception:
                pass
            p = os.path.join(d, "m_%d.%s" % (int(time.time()), ext))
            with open(p, "wb") as f:
                f.write(r.content)
            return {"ok": True, "path": p, "bytes": len(r.content), "file_marker": "[FILE: %s]" % p}
        return {"ok": False, "err": "media http %s" % r.status_code}
    except Exception as e:
        return {"ok": False, "err": "media: %s" % e}

