"""Extracted from gama_harness (_tenant_fs_roots) into gama_core.security.tenant_fs_roots; live harness context resolved at call time."""


def _tenant_fs_roots(harness):
    """PRODUCT_TENANT_FS_V1 (opt-in via GAMA_FS_TENANT_ONLY=1): cwd, WORKDIR, home, ~/.gama, tmp, extras."""
    h = harness
    WORKDIR = h.WORKDIR
    os = h.os
    out = []
    _extras = str(os.environ.get("GAMA_FS_EXTRA_ROOTS") or "")
    for _p in [os.getcwd(), WORKDIR, os.path.expanduser("~/.gama"), "/tmp",
               os.path.expanduser("~"), os.environ.get("GAMA_WORKDIR"),
               os.environ.get("GAMA_PROJECT_DIR")] + [x.strip() for x in _extras.split(os.pathsep) if x.strip()]:
        if not _p:
            continue
        try:
            out.append(os.path.realpath(_p))
        except Exception:
            pass
    return tuple(dict.fromkeys(out))

