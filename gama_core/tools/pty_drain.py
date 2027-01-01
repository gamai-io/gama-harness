"""Extracted from gama_harness (_pty_drain) into gama_core.tools.pty_drain; live harness context resolved at call time."""


def _pty_drain(harness, fd, tmo):
    h = harness
    time = h.time
    import select as _sel, os as _os
    out = b""
    end = time.time() + max(0.2, float(tmo or 2))
    while time.time() < end:
        try:
            r, _, _ = _sel.select([fd], [], [], min(0.3, max(0.05, end - time.time())))
        except Exception:
            break
        if not r:
            continue
        try:
            d = _os.read(fd, 65536)
        except Exception:
            break
        if not d:
            break
        out += d
    return out.decode("utf-8", "ignore")

