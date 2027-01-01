"""Extracted from gama_harness (_env_key) into gama_core.llm.env_key; live harness context resolved at call time."""


def _env_key(harness, name):
    h = harness
    _gamacode_keys_FILE = h._gamacode_keys_FILE
    os = h.os
    v = os.environ.get(name)
    if v:
        return v.strip()
    import os.path as _osp
    for fp in (_gamacode_keys_FILE, "~/.gamacodei/gamai.env"):
        try:
            with open(_osp.expanduser(str(fp or "")), encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith(name + "="):
                        return line.split("=", 1)[1].strip().strip('"').strip("'")
        except Exception:
            pass
    return ""

