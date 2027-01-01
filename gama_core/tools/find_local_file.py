"""Extracted from gama_harness (_find_local_file) into gama_core.tools.find_local_file; live harness context resolved at call time."""


def _find_local_file(harness, name_or_path):
    h = harness
    os = h.os
    if not name_or_path:
        return None
    if os.path.exists(str(name_or_path)):
        return str(name_or_path)
    b=os.path.basename(str(name_or_path))
    for d in ("workspace/out","/tmp","~","~/gama_offer"):
        try:
            p=os.path.join(d,b)
            if os.path.exists(p):
                return p
        except Exception:
            pass
    return None

