"""Extracted from gama_harness (checkpoint_list) into gama_core.storage.checkpoint_list; live harness context resolved at call time."""


def checkpoint_list(harness):
    h = harness
    CHECK_DIR = h.CHECK_DIR
    os = h.os
    try:
        os.makedirs(CHECK_DIR, exist_ok=True)
        out = []
        for fn in sorted(os.listdir(CHECK_DIR), reverse=True):
            if fn.startswith("ck_") and fn.endswith(".tar.gz"):
                fp = os.path.join(CHECK_DIR, fn)
                lab = ""
                try:
                    if os.path.exists(fp + ".label"):
                        lab = open(fp + ".label").read().strip()
                except Exception:
                    pass
                out.append({"id": fn, "ts": os.path.getmtime(fp), "bytes": os.path.getsize(fp), "label": lab})
        return {"ok": True, "checkpoints": out[:20]}
    except Exception as e:
        return {"ok": False, "err": str(e)[:150]}

