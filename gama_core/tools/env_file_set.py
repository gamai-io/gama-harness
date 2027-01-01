"""Extracted from gama_harness (_env_file_set) into gama_core.tools.env_file_set; live harness context resolved at call time."""


def _env_file_set(harness, key, val):
    """Upisi/azuriraj KEY=VALUE u /etc/gama-harness.env (rootless -> helper env_set)."""
    h = harness
    _helper_call = h._helper_call
    os = h.os
    if os.geteuid() != 0:
        _hr = _helper_call("env_set", key=str(key), value=str(val))
        if isinstance(_hr, dict) and _hr.get("ok"):
            return True
        raise RuntimeError(str((_hr or {}).get("err") or "rootless: env_set helper nije dostupan"))
    fp = "/etc/gama-harness.env"
    lines = []
    try:
        if os.path.exists(fp):
            lines = open(fp, encoding="utf-8").read().splitlines()
    except Exception:
        lines = []
    out, seen = [], False
    for ln in lines:
        if ln.startswith(key + "="):
            out.append("%s=%s" % (key, val)); seen = True
        else:
            out.append(ln)
    if not seen:
        out.append("%s=%s" % (key, val))
    tmp = fp + ".tmp.%d" % os.getpid()
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    os.replace(tmp, fp)

