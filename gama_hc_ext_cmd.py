"""Extracted from gama_harness (gama_hc_ext_cmd); live harness context resolved at call time."""


def hc_ext_cmd(harness, node, cmd):
    """Extend HC to everything: alt_tab, win_snap, sys_action, clipboard, key, uia_list/uiact, browser_url, drag, scroll."""
    h = harness
    _WIN_NODES = h._WIN_NODES
    _b64ps = h._b64ps
    _ps_sk = h._ps_sk
    _re = h._re
    _sk = h._sk
    c = (cmd or "").strip()
    low = c.lower()
    win = (node or "").strip().lower() in _WIN_NODES
    # ---- alt_tab ----
    if low in ("alt_tab", "alt-tab", "prebaci", "switch"):
        if win:
            return "shell powershell -NoProfile -EncodedCommand " + _b64ps(_ps_sk("%{TAB}"))
        return "shell DISPLAY=:1 xdotool key -- alt+Tab"
    # ---- close_all ----
    if low in ("close_all", "zatvori sve"):
        if win:
            sc = "Get-Process|?{$_.MainWindowHandle -ne 0}|%{$_.CloseMainWindow()|Out-Null};'CLOSE_ALL'"
            return "shell powershell -NoProfile -EncodedCommand " + _b64ps(sc)
        return "shell DISPLAY=:1 for w in $(wmctrl -l|awk '{print $1}'); do wmctrl -i -c $w; done; echo CLOSE_ALL"
    # ---- sys_action ----
    if low.startswith("sys_action ") or low.startswith("system "):
        what = c.split(None, 1)[1].strip().lower()
        if win:
            if what in ("lock", "zakljucaj", "lock_workstation"):
                sc = "rundll32.exe user32.dll,LockWorkStation;'LOCK_OK'"
            elif what.startswith("notify") or what.startswith("obavijest"):
                msg = c.split(None, 2)[2] if len(c.split(None, 2)) > 2 else "GAMA"
                sc = "(New-Object -ComObject WScript.Shell).Popup('%s',6,'GAMA',64)|Out-Null;'NOTIFY_OK'" % msg.replace("'", "''")
            elif what in ("sleep", "spavaj", "stanby"):
                sc = "rundll32.exe powrprof.dll,SetSuspendState 0,1,0;'SLEEP_OK'"
            elif what in ("volume_up", "pojacaj", "vol_up", "volume up"):
                sc = _ps_sk("[char]175")
            elif what in ("volume_down", "smanji", "vol_down", "volume down"):
                sc = _ps_sk("[char]174")
            elif what in ("mute", "iskljuci_zvuk", "nijemo"):
                sc = _ps_sk("[char]173")
            elif what in ("play", "play_pause", "pauza", "pusti", "medija"):
                sc = _ps_sk("[char]179")
            elif what in ("next", "sljedeca", "next_track"):
                sc = _ps_sk("[char]176")
            elif what in ("prev", "prethodna", "prev_track"):
                sc = _ps_sk("[char]177")
            else:
                sc = None
            if sc:
                return "shell powershell -NoProfile -EncodedCommand " + _b64ps(sc)
        else:
            m = {"volume_up": "pactl set-sink-volume @DEFAULT_SINK@ +5%", "volume_down": "pactl set-sink-volume @DEFAULT_SINK@ -5%",
                 "mute": "pactl set-sink-mute @DEFAULT_SINK@ toggle", "lock": "loginctl lock-session"}
            if what in m:
                return "shell " + m[what] + "; echo OK"
        return None
    # ---- clipboard ----
    _CLIP = {"select_all": "ctrl+a", "oznaci_sve": "ctrl+a", "ctrl_a": "ctrl+a",
             "copy": "ctrl+c", "kopiraj": "ctrl+c", "cut": "ctrl+x", "izrezi": "ctrl+x",
             "paste": "ctrl+v", "zalijepi": "ctrl+v"}
    if low in _CLIP:  # CLIP_PLATFORM_V1: Windows SendKeys, Linux xdotool
        if win:
            return "shell powershell -NoProfile -EncodedCommand " + _b64ps(_ps_sk("^" + _CLIP[low][-1]))
        return "shell DISPLAY=:1 xdotool key -- " + _CLIP[low]
    if low in ("read_sel", "procitaj_odabrano", "clip_get", "clip"):
        if win:
            sc = "Get-Clipboard -Raw"
            return "shell powershell -NoProfile -EncodedCommand " + _b64ps(sc)
        return "shell xclip -o -selection clipboard 2>/dev/null || echo"
    # ---- key <combo> ----
    if low.startswith("key ") or low.startswith("press "):
        combo = c.split(None, 1)[1].strip()
        if not _re.match(r'^[A-Za-z0-9+_\-]{1,32}$', combo):  # KEY_GUARD_V1 (anti-injection)
            return None
        if win:
            return "shell powershell -NoProfile -EncodedCommand " + _b64ps(_ps_sk(_sk(combo)))
        return "shell DISPLAY=:1 xdotool key -- %s" % combo.replace("+", "+")
    # ---- browser_url ----
    if low.startswith("browser_url ") or low.startswith("url "):
        u = c.split(None, 1)[1].strip()
        if win:
            return "shell powershell -NoProfile -EncodedCommand " + _b64ps("Start-Process '%s';'OPEN_URL'" % u.replace("'", "''"))
        return "shell DISPLAY=:1 xdg-open '%s' >/dev/null 2>&1 & echo OPEN_URL" % u.replace("'", "")
    # ---- uia_list / uiact ----
    if low in ("uia_list", "uia"):
        sc = ("Add-Type -AssemblyName UIAutomationClient;Add-Type -AssemblyName UIAutomationTypes;"
              "$r=[System.Windows.Automation.AutomationElement]::RootElement;"
              "$all=$r.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition);"
              "$all|%{$_.Current.Name}|?{$_ -and $_.Length -gt 1}|select -Unique -First 60")
        return "shell powershell -NoProfile -EncodedCommand " + _b64ps(sc)
    if low.startswith("uiact ") or low.startswith("uia_click ") or low.startswith("uiac "):
        nm = c.split(None, 1)[1].strip().replace("'", "''")
        sc = ("Add-Type -AssemblyName UIAutomationClient;Add-Type -AssemblyName UIAutomationTypes;"
              "$r=[System.Windows.Automation.AutomationElement]::RootElement;"
              "$c=New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty,'%s');"
              "$e=$r.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$c);"
              "if($e){try{$ip=$e.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern);$ip.Invoke();'UIA_OK'}catch{'NO_INVOKE'}}else{'NO_EL'}" % nm)
        return "shell powershell -NoProfile -EncodedCommand " + _b64ps(sc)
    # ---- win_snap dir [title] ----
    if low.startswith("win_snap "):
        rest = c[9:].strip().split(None, 1)
        d = (rest[0] if rest else "max").lower()
        title = rest[1].strip() if len(rest) > 1 else ""
        km = {"left": "#{LEFT}", "right": "#{RIGHT}", "max": "#{UP}", "up": "#{UP}", "min": "#{DOWN}", "down": "#{DOWN}", "full": "{F11}"}
        if win:
            sc = _ps_sk(km.get(d, "#{UP}"))
            if title:
                sc = ("$p=Get-Process|?{$_.MainWindowTitle -like '*%s*' -and $_.MainWindowHandle -ne 0}|select -First 1;"
                      "if($p){$null=[N.W]::SetForegroundWindow($p.MainWindowHandle)};" % title.replace("'", "''")) + sc
            return "shell powershell -NoProfile -EncodedCommand " + _b64ps(sc)
        return None
    # ---- drag x1,y1 x2,y2 ----
    if low.startswith("drag "):
        import re as _rr
        nums = _rr.findall(r"-?\d+", c)
        if len(nums) >= 4 and win:
            x1, y1, x2, y2 = nums[:4]
            sc = ("Add-Type -MemberDefinition '[DllImport(\"user32.dll\")]public static extern bool SetCursorPos(int x,int y);[DllImport(\"user32.dll\")]public static extern void mouse_event(uint f,uint dx,uint dy,uint d,uint e);' -Name M -Namespace N;"
                  "[N.M]::SetCursorPos(%s,%s)|Out-Null;Start-Sleep -Milliseconds 120;[N.M]::mouse_event(2,0,0,0,0);"
                  "for($i=0;$i -le 20;$i++){$x=%s+(%s-%s)*$i/20;$y=%s+(%s-%s)*$i/20;[N.M]::SetCursorPos([int]$x,[int]$y)|Out-Null;Start-Sleep -Milliseconds 15};"
                  "[N.M]::mouse_event(4,0,0,0,0);'DRAG_OK'" % (x1, y1, x1, int(x2), int(x1), y1, int(y2), int(y1)))
            return "shell powershell -NoProfile -EncodedCommand " + _b64ps(sc)
        return None
    # ---- scroll N ----
    if low.startswith("scroll "):
        try:
            n = int(c.split()[1])
        except Exception:
            n = 3
        data = -120 * n
        if win:
            sc = ("Add-Type -MemberDefinition '[DllImport(\"user32.dll\")]public static extern void mouse_event(uint f,uint dx,uint dy,uint d,uint e);' -Name M -Namespace N;"
                  "[N.M]::mouse_event(0x0800,0,0,%d,0);'SCROLL_OK'" % data)
            return "shell powershell -NoProfile -EncodedCommand " + _b64ps(sc)
        return "shell DISPLAY=:1 xdotool click %d" % (5 if n > 0 else 4)
    return None


