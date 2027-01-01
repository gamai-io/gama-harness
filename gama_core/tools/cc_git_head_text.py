"""Extracted from gama_harness (_cc_git_head_text) into gama_core.tools.cc_git_head_text; live harness context resolved at call time."""


def _cc_git_head_text(harness, path):
    h = harness
    os = h.os
    subprocess = h.subprocess
    try:
        _d = os.path.dirname(str(path)) or "."
        _r = subprocess.run(["git", "-C", _d, "rev-parse", "--show-toplevel"],
                            capture_output=True, text=True, timeout=5)
        _root = (_r.stdout or "").strip()
        if _r.returncode != 0 or not _root:
            return None
        _rel = os.path.relpath(str(path), _root)
        _r2 = subprocess.run(["git", "-C", _root, "show", "HEAD:%s" % _rel],
                             capture_output=True, text=True, timeout=8)
        if _r2.returncode == 0:
            return _r2.stdout
    except Exception:
        pass
    return None

