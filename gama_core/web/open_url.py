"""Extracted from gama_harness (_open_url) into gama_core.web.open_url; live harness context resolved at call time."""


def _open_url(harness, node, brow, url):
    h = harness
    emit_gama = h.emit_gama
    fleet_hc = h.fleet_hc
    try:
        emit_gama("🔧 otvaram %s na %s @%s" % (url, brow, node))
    except Exception:
        pass
    win = node in ("workstation", "server", "nodeb", "kuca")
    exe = {"edge": "msedge", "chrome": "chrome", "brave": "brave", "firefox": "firefox", "opera": "opera"}.get(brow, brow)
    if win:
        cmd = 'shell Start-Process %s "%s"' % (exe, url)
    else:
        cmd = 'shell xdg-open "%s"' % url
    try:
        r = fleet_hc(node, cmd, timeout=90)
        ok = bool(r.get("ok"))
    except Exception as e:
        r = {"err": str(e)}
        ok = False
    say = ("Otvorio %s u %s @%s%s" % (url, brow, node, " ✓" if ok else " (moguce provjeriti)")) if ok else ("Nisam mogao otvoriti %s @%s: %s" % (url, node, r.get("err")))
    return {"ok": ok, "say": say, "steps": 1, "fastpath": "open_url",
            "trajectory": [{"tool": "hc:" + node, "args": {"cmd": cmd}, "ok": ok}]}

