"""Extracted from gama_harness (checkpoint_create) into gama_core.storage.checkpoint_create; live harness context resolved at call time."""


def checkpoint_create(harness, label=""):
    h = harness
    CHECK_DIR = h.CHECK_DIR
    WORKDIR = h.WORKDIR
    os = h.os
    time = h.time
    import subprocess as _sp
    try:
        os.makedirs(CHECK_DIR, exist_ok=True)
        # CK_THROTTLE_V1: auto-snapshot at most 1x/5min (was 438MB per request)
        try:
            if str(label).startswith("auto_"):
                _ex = sorted([x for x in os.listdir(CHECK_DIR) if x.startswith("ck_") and x.endswith(".tar.gz")])
                if _ex:
                    _last = os.path.join(CHECK_DIR, _ex[-1])
                    if time.time() - os.path.getmtime(_last) < 300:
                        return {"ok": True, "id": _ex[-1], "bytes": os.path.getsize(_last),
                                "label": label, "throttled": True}
        except Exception:
            pass
        ts = time.strftime("%Y%m%d_%H%M%S")
        fn = os.path.join(CHECK_DIR, "ck_%s.tar.gz" % ts)
        cmd = ["tar", "czf", fn, "-C", os.path.dirname(WORKDIR),
               "--exclude=checkpoints", "--exclude=__pycache__", "--exclude=*.tar.gz",
               "--exclude=out", "--exclude=*.log", "--exclude=*.bak*", "--exclude=*.db", "--exclude=*.db-*",
               "--exclude=lsp", "--exclude=_changes", "--exclude=.serena", "--exclude=dist",
               os.path.basename(WORKDIR)]
        pr = _sp.run(cmd, capture_output=True, timeout=180)
        ok = os.path.exists(fn) and pr.returncode in (0, 1) and os.path.getsize(fn) > 0  # tar rc 1 = 'file changed' (upozorenje)
        if ok and label:
            open(fn + ".label", "w").write(str(label)[:200])
        # zadrzi zadnjih 20
        try:
            fsin = sorted([x for x in os.listdir(CHECK_DIR) if x.startswith("ck_") and x.endswith(".tar.gz")])
            for old in fsin[:-20]:
                os.remove(os.path.join(CHECK_DIR, old))
        except Exception:
            pass
        return {"ok": ok, "id": os.path.basename(fn), "bytes": (os.path.getsize(fn) if ok else 0),
                "label": label, "err": (pr.stderr.decode()[-200:] if not ok else "")}
    except Exception as e:
        return {"ok": False, "err": "checkpoint: %s" % str(e)[:200]}

