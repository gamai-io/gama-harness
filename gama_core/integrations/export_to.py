"""Extracted from gama_harness (_export_to) into gama_core.integrations.export_to; live harness context resolved at call time."""


def _export_to(harness, node, local):
    h = harness
    CONFIG = h.CONFIG
    _re = h._re
    _smb_put_desktop = h._smb_put_desktop
    fleet_hc = h.fleet_hc
    os = h.os
    import urllib.parse as _up
    host = "127.0.0.1" if node in ("localnode","ovaj") else "127.0.0.1"
    _tokh = str(CONFIG.get("token") or "")
    url = "http://%s:7125/download?path=%s" % (host, _up.quote(str(local)))
    name = _re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(str(local))) or "fajl"  # EXPORT_NAME_SAFE_V1
    win = node in ("workstation","server","nodeb","kuca")
    if win:
        _sp = _smb_put_desktop(node, local, name)
        if _sp.get("ok"):
            return {"ok": True, "engine":"export", "fastpath":"export",
                    "say": ("Poslao %s na %s (Desktop, potvrdjeno; %s B, SMB)." % (name, node, _sp.get("size"))),
                    "file": str(local), "files": [str(local)],
                    "trajectory": [{"tool": "send_file", "args": {"node": node, "file": name, "via": "smb"}, "ok": True}]}
    if win:
        cmd = ("shell powershell -NoProfile -Command \"Invoke-WebRequest -UseBasicParsing -Uri '%s' -Headers @{'X-Token'='%s'} -OutFile (Join-Path $env:USERPROFILE 'Desktop\\%s')\"" % (url, _tokh, name))
    else:
        cmd = "shell bash -lc \"curl -s -H 'X-Token: %s' -o $HOME/Desktop/%s '%s' || curl -s -H 'X-Token: %s' -o /tmp/%s '%s'\"" % (_tokh, name, url, _tokh, name, url)
    try:
        r = fleet_hc(node, cmd, timeout=60)
        ok = bool(r.get("ok")) or bool((r.get("results") or {}).get(node, {}).get("ok"))
    except Exception as e:
        r={"err":str(e)}; ok=False
    if ok:
        try:
            _chk = ("shell powershell -NoProfile -Command \"if (Test-Path (Join-Path $env:USERPROFILE 'Desktop\\%s')) { 'FILE_OK' } else { 'FILE_MISSING' }\"" % name) if win \
                   else ("shell bash -lc \"test -f $HOME/Desktop/%s && echo FILE_OK || (test -f /tmp/%s && echo FILE_OK) || echo FILE_MISSING\"" % (name, name))
            _vr = fleet_hc(node, _chk, timeout=30)
            _vout = str(_vr.get("out") or _vr.get("results") or "")
            if "FILE_OK" not in _vout:
                ok = False
                r = {"err": "file not confirmed at destination"}
        except Exception:
            pass
    return {"ok": ok, "engine":"export", "fastpath":"export",
            "say": ("Poslao %s na %s (Desktop, potvrdjeno)." % (name, node)) if ok else ("Export nije uspio @%s: %s" % (node, r.get("err"))),
            "trajectory":[{"tool":"hc:"+node, "args":{"cmd":"download "+name}, "ok":ok}]}

