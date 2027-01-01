"""Extracted from gama_harness (_window_local) into gama_core.integrations.window_local; live harness context resolved at call time."""


def _window_local(harness, op, title=""):
    """WINDOW_X11_V1: local X11 window control via xdotool (Xvfb :1 works without a WM)."""
    h = harness
    _local_shell = h._local_shell
    import shlex as _shq
    q = _shq.quote(str(title or ""))
    if op == "list":
        cmd = ("export DISPLAY=:1; for id in $(xdotool search --onlyvisible --name '.+' 2>/dev/null); "
               "do n=$(xdotool getwindowname \"$id\" 2>/dev/null); "
               "[ -n \"$n\" ] && printf '%s|%s\\n' \"$id\" \"$n\"; done")
    elif op == "open":
        cmd = "export DISPLAY=:1; nohup " + str(title or "") + " >/dev/null 2>&1 &"
    elif op in ("min", "minimize", "minimiziraj"):
        cmd = ("export DISPLAY=:1; for id in $(xdotool search --onlyvisible --name %s 2>/dev/null); "
               "do xdotool windowunmap \"$id\"; done; echo MIN_OK" % q)
    elif op in ("max", "maximize", "maksimiziraj"):
        cmd = ("export DISPLAY=:1; set -- $(xdotool getdisplaygeometry 2>/dev/null); w=${1:-1600}; h=${2:-1000}; "
               "for id in $(xdotool search --name %s 2>/dev/null); "
               "do xdotool windowmap \"$id\"; xdotool windowmove \"$id\" 0 0; "
               "xdotool windowsize \"$id\" \"$w\" \"$h\"; xdotool windowraise \"$id\"; done; echo MAX_OK" % q)
    elif op in ("close", "zatvori"):
        cmd = ("export DISPLAY=:1; n=0; for id in $(xdotool search --name %s 2>/dev/null); "
               "do xdotool windowkill \"$id\" 2>/dev/null; n=$((n+1)); done; echo CLOSE_OK $n" % q)
    else:
        cmd = ("export DISPLAY=:1; for id in $(xdotool search --name %s 2>/dev/null); "
               "do xdotool windowmap \"$id\"; xdotool windowraise \"$id\"; "
               "xdotool windowfocus \"$id\" 2>/dev/null; done; echo FOCUS_OK" % q)
    return _local_shell(cmd, timeout=20)

