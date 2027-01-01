"""Extracted from gama_harness (_watch_sig) into gama_core.runtime.watch_sig; live harness context resolved at call time."""


def _watch_sig(harness, path):
    _h = harness
    os = _h.os
    try:
        import hashlib as _hl
        rp = os.path.realpath(path)
        if os.path.isfile(rp):
            st = os.stat(rp)
            return "%d:%d" % (int(st.st_mtime_ns), st.st_size)
        if os.path.isdir(rp):
            h = []
            for i, (root, dirs, files) in enumerate(os.walk(rp)):
                if i > 200:
                    break
                for f in files[:200]:
                    fp = os.path.join(root, f)
                    try:
                        st = os.stat(fp)
                        h.append("%s:%d:%d" % (os.path.relpath(fp, rp), int(st.st_mtime_ns), st.st_size))
                    except Exception:
                        pass
            return _hl.md5("|".join(sorted(h)).encode()).hexdigest()
    except Exception:
        pass
    return ""

