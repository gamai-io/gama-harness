"""Extracted from gama_harness (_pull_remote) into gama_core.integrations.pull_remote; live harness context resolved at call time."""


def _pull_remote(harness, node, rpath):
    """download the file from the node (base64) into local out/ and return the path."""
    h = harness
    DATA_DIR = h.DATA_DIR
    SSH = h.SSH
    _LAST_FILE = h._LAST_FILE
    log = h.log
    os = h.os
    import base64 as _b64, shlex as _sh
    try:
        if SSH is None: return None
        r=SSH.exec(node, "base64 -w0 "+_sh.quote(str(rpath)), timeout=90)
        b64="".join((r.get("stdout") or "").split())
        if not b64: return None
        data=_b64.b64decode(b64)
        d=os.path.join(DATA_DIR, "out"); os.makedirs(d,exist_ok=True)
        local=os.path.join(d, os.path.basename(str(rpath)))
        _part=local+".part"; open(_part,"wb").write(data); os.replace(_part,local); _LAST_FILE[0]=local
        return local
    except Exception as e:
        log("pull_remote greska: %s"%str(e)[:120]); return None

