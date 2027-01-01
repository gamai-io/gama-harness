"""Extracted from gama_harness (_relocate_artifact) into gama_core.tools.relocate_artifact; live harness context resolved at call time."""


def _relocate_artifact(harness, path, text=""):
    """STOP_ON_FILE_V1 helper: move the artifact to out/ and return the local path."""
    h = harness
    DATA_DIR = h.DATA_DIR
    _pull_remote = h._pull_remote
    log = h.log
    os = h.os
    shutil = h.shutil
    if not path:
        return None
    p = str(path)
    try:
        if os.path.isfile(p):
            d = os.path.join(DATA_DIR, "out")
            os.makedirs(d, exist_ok=True)
            dst = os.path.join(d, os.path.basename(p))
            if os.path.abspath(p) != os.path.abspath(dst):
                shutil.copy2(p, dst)
            return dst
        if p.startswith("/home/") or p.startswith("/opt/"):
            lp = _pull_remote("remote1", p)
            if lp:
                return lp
        return p
    except Exception as e:
        log("relocate greska: %s" % str(e)[:120], "error")
        return p

