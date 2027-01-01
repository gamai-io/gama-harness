"""Extracted from gama_harness (checkpoint_restore) into gama_core.storage.checkpoint_restore; live harness context resolved at call time."""


def checkpoint_restore(harness, cid=None):
    h = harness
    CHECK_DIR = h.CHECK_DIR
    WORKDIR = h.WORKDIR
    checkpoint_list = h.checkpoint_list
    os = h.os
    import subprocess as _sp
    try:
        lst = checkpoint_list().get("checkpoints") or []
        if not lst:
            return {"ok": False, "err": "no checkpoint"}
        if not cid:
            cid = lst[0]["id"]
        fp = os.path.join(CHECK_DIR, os.path.basename(cid))
        if not os.path.exists(fp):
            return {"ok": False, "err": "checkpoint does not exist: %s" % cid}
        pr = _sp.run(["tar", "xzf", fp, "-C", os.path.dirname(WORKDIR)], capture_output=True, timeout=180)
        return {"ok": pr.returncode == 0, "restored": cid, "err": pr.stderr.decode()[-300:] if pr.returncode else ""}
    except Exception as e:
        return {"ok": False, "err": "restore: %s" % str(e)[:200]}

