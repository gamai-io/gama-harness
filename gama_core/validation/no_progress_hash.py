"""Extracted from gama_harness (_no_progress_hash) into gama_core.validation.no_progress_hash; live harness context resolved at call time."""


def _no_progress_hash(harness, name, args, result):
    h = harness
    hashlib = h.hashlib
    json = h.json
    try:
        blob = json.dumps({"tool": name, "args": args, "result": result},
                          ensure_ascii=False, sort_keys=True, default=str)
    except Exception:
        blob = "%s|%s|%s" % (name, args, result)
    return hashlib.sha256(blob.encode("utf-8", "replace")).hexdigest()[:32]

