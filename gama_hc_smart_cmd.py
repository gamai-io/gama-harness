"""Extracted from gama_harness (gama_hc_smart_cmd); live harness context resolved at call time."""


def hc_smart_cmd(harness, node, cmd):
    """Return the REPLACED command if it is 'minimize/focus/maximize/close <app>' (via -EncodedCommand), otherwise None."""
    h = harness
    _WIN_NODES = h._WIN_NODES
    _b64ps = h._b64ps
    _hc_ext_cmd = h._hc_ext_cmd
    _re = h._re
    c = (cmd or "").strip()
    if not c:
        return None
    _ext = _hc_ext_cmd(node, c)
    if _ext:
        return _ext
    low = c.lower()
    op = None
    app = ""
    for k in ("minimize", "minimiziraj", "min ", "maximize", "maksimiziraj", "max ", "focus", "activate", "aktiviraj", "close", "zatvori", "restore", "prikazi"):
        kk = k.strip()
        if low == kk or low.startswith(kk + " "):
            op = kk
            app = c[len(kk):].strip()
            break
    if low.startswith("win_snap "):
        rest = c[9:].strip().split(None, 1)
        if rest:
            op = {"min": "minimize", "max": "maximize", "left": "restore", "right": "restore", "full": "restore"}.get(rest[0].lower(), "restore")
        app = rest[1].strip() if len(rest) > 1 else ""
    if not op:
        return None
    if app and not _re.match(r"^[A-Za-z0-9 .,_\-]{1,64}$", app):  # APP_NAME_GUARD_V1 (anti-injection)
        return None
    t = app.replace("'", "''")
    win = (node or "").strip().lower() in _WIN_NODES
    if win:
        common = ("Add-Type -MemberDefinition '[DllImport(\"user32.dll\")]public static extern bool ShowWindow(System.IntPtr h,int c);[DllImport(\"user32.dll\")]public static extern bool SetForegroundWindow(System.IntPtr h);' "
                  "-Name W -Namespace N -ErrorAction SilentlyContinue;"
                  "function F($like){Get-Process|?{$_.MainWindowTitle -like $like -and $_.MainWindowHandle -ne 0}|select -First 1}")
        if op in ("minimize", "minimiziraj"):
            script = common + ";$p=F '*%s*';if($p){[N.W]::ShowWindow($p.MainWindowHandle,6)|Out-Null;'MIN_OK'}else{'NO_WIN'}" % t
        elif op in ("maximize", "maksimiziraj"):
            script = common + ";$p=F '*%s*';if($p){[N.W]::ShowWindow($p.MainWindowHandle,3)|Out-Null;[N.W]::SetForegroundWindow($p.MainWindowHandle)|Out-Null;'MAX_OK'}else{'NO_WIN'}" % t
        elif op in ("close", "zatvori"):
            script = common + ";$p=F '*%s*';if($p){$p.CloseMainWindow()|Out-Null;'CLOSE_OK'}else{'NO_WIN'}" % t
        else:
            script = common + ";$p=F '*%s*';if($p){[N.W]::ShowWindow($p.MainWindowHandle,9)|Out-Null;[N.W]::SetForegroundWindow($p.MainWindowHandle)|Out-Null;'FOCUS_OK'}else{'NO_WIN'}" % t
        return "shell powershell -NoProfile -EncodedCommand " + _b64ps(script)
    # Linux cvorovi: xdotool/wmctrl
    if op in ("minimize", "minimiziraj"):
        return "shell DISPLAY=:1 wmctrl -r '%s' -b add,hidden" % app
    if op in ("close", "zatvori"):
        return "shell DISPLAY=:1 wmctrl -c '%s'" % app
    return "shell DISPLAY=:1 xdotool search --name '%s' windowactivate 2>/dev/null; DISPLAY=:1 wmctrl -r '%s' -b remove,hidden" % (app, app)


