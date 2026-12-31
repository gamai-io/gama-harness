"""Offline characterization tests for gama_hc_ext_cmd.hc_ext_cmd
and the harness wrapper g._hc_ext_cmd."""
import base64
import re
import types

import pytest

import gama_hc_ext_cmd as mod
import gama_harness as g

PS = "shell powershell -NoProfile -EncodedCommand "


def _b64(s):
    return "B64<%s>" % s


def _pssk(s):
    return "SK<%s>" % s


def _sk(s):
    return "KEY(%s)" % s


def _ns(**over):
    d = dict(_WIN_NODES={"win1", "pc"}, _b64ps=_b64, _ps_sk=_pssk, _re=re, _sk=_sk)
    d.update(over)
    return types.SimpleNamespace(**d)


def run(node, cmd, **over):
    return mod.hc_ext_cmd(_ns(**over), node, cmd)


def ps(script):
    return PS + _b64(script)


# ---- node validation ----
def test_node_whitelist_case_and_space():
    assert run(" WIN1 ", "alt_tab") == ps(_pssk("%{TAB}"))
    assert run("pc", "alt_tab") == ps(_pssk("%{TAB}"))


def test_non_whitelisted_and_none_node_is_linux():
    assert run("lin", "alt_tab") == "shell DISPLAY=:1 xdotool key -- alt+Tab"
    assert run(None, "alt_tab") == "shell DISPLAY=:1 xdotool key -- alt+Tab"


def test_whitelist_from_harness_ns():
    assert run("lin", "alt_tab", _WIN_NODES={"lin"}).startswith(PS)


def test_empty_none_unknown_cmd():
    assert run("win1", None) is None
    assert run("win1", "") is None
    assert run("win1", "   ") is None
    assert run("win1", "bogus thing") is None


def test_command_case_and_strip():
    assert run("lin", "  ALT-TAB ") == "shell DISPLAY=:1 xdotool key -- alt+Tab"
    for a in ("prebaci", "switch"):
        assert run("lin", a).endswith("alt+Tab")


# ---- close_all ----
def test_close_all():
    assert run("win1", "close_all") == ps(
        "Get-Process|?{$_.MainWindowHandle -ne 0}|%{$_.CloseMainWindow()|Out-Null};'CLOSE_ALL'")
    out = run("lin", "zatvori sve")
    assert out.startswith("shell DISPLAY=:1 for w in $(wmctrl -l") and out.endswith("echo CLOSE_ALL")


# ---- sys_action ----
@pytest.mark.parametrize("what,exp", [
    ("lock", "rundll32.exe user32.dll,LockWorkStation;'LOCK_OK'"),
    ("zakljucaj", "rundll32.exe user32.dll,LockWorkStation;'LOCK_OK'"),
    ("sleep", "rundll32.exe powrprof.dll,SetSuspendState 0,1,0;'SLEEP_OK'"),
    ("volume_up", _pssk("[char]175")),
    ("volume down", _pssk("[char]174")),
    ("nijemo", _pssk("[char]173")),
    ("pauza", _pssk("[char]179")),
    ("next_track", _pssk("[char]176")),
    ("prev", _pssk("[char]177")),
])
def test_sys_action_windows(what, exp):
    assert run("win1", "sys_action " + what) == ps(exp)
    assert run("win1", "system " + what.upper()) == ps(exp)


def test_sys_action_windows_unknown_none():
    assert run("win1", "sys_action explode") is None


def test_sys_action_notify_quotes_and_default():
    out = run("win1", "sys_action notify it's here")
    assert out == ps("(New-Object -ComObject WScript.Shell).Popup('it''s here',6,'GAMA',64)|Out-Null;'NOTIFY_OK'")
    out = run("win1", "sys_action obavijest")
    assert "Popup('GAMA'," in out


def test_sys_action_linux():
    assert run("lin", "sys_action mute") == "shell pactl set-sink-mute @DEFAULT_SINK@ toggle; echo OK"
    assert run("lin", "system lock") == "shell loginctl lock-session; echo OK"
    assert run("lin", "sys_action volume_up").endswith("+5%; echo OK")
    assert run("lin", "sys_action sleep") is None


# ---- clipboard ----
@pytest.mark.parametrize("cmd,key", [
    ("select_all", "a"), ("oznaci_sve", "a"), ("copy", "c"),
    ("kopiraj", "c"), ("cut", "x"), ("izrezi", "x"), ("paste", "v"), ("zalijepi", "v")])
def test_clipboard(cmd, key):
    assert run("win1", cmd) == ps(_pssk("^" + key))
    assert run("lin", cmd) == "shell DISPLAY=:1 xdotool key -- ctrl+" + key


def test_read_clipboard():
    for c in ("read_sel", "clip_get", "clip", "procitaj_odabrano"):
        assert run("win1", c) == ps("Get-Clipboard -Raw")
        assert run("lin", c) == "shell xclip -o -selection clipboard 2>/dev/null || echo"


# ---- key ----
def test_key_valid():
    assert run("win1", "key ctrl+shift-F5") == ps(_pssk(_sk("ctrl+shift-F5")))
    assert run("lin", "press ctrl+shift+t") == "shell DISPLAY=:1 xdotool key -- ctrl+shift+t"


@pytest.mark.parametrize("bad", ["a;b", "a b", "$(x)", "a" * 33, "`id`", "a|b", "a'b", "é"])
def test_key_regex_rejects(bad):
    assert run("win1", "key " + bad) is None
    assert run("lin", "key " + bad) is None


def test_key_max_len_ok_and_missing_arg():
    assert run("lin", "key " + "a" * 32).endswith("a" * 32)
    assert run("lin", "key ") is None  # stripped to "key" -> no match


def test_key_uses_injected_re():
    class R:
        @staticmethod
        def match(p, s):
            return None
    assert run("lin", "key ok", _re=R) is None


# ---- browser_url ----
def test_url():
    assert run("win1", "url http://a/b'c") == ps("Start-Process 'http://a/b''c';'OPEN_URL'")
    assert run("lin", "browser_url http://a/b'c") == \
        "shell DISPLAY=:1 xdg-open 'http://a/bc' >/dev/null 2>&1 & echo OPEN_URL"


# ---- uia ----
def test_uia_list():
    for c in ("uia_list", "uia"):
        out = run("lin", c)
        assert out.startswith(PS + "B64<Add-Type -AssemblyName UIAutomationClient")
        assert out.endswith("select -Unique -First 60>")


def test_uiact_quotes():
    for c in ("uiact", "uia_click", "uiac"):
        out = run("lin", c + " O'K btn")
        assert "NameProperty,'O''K btn')" in out
        assert out.startswith(PS) and "'UIA_OK'" in out and "'NO_EL'" in out
    assert run("lin", "uiact") is None


# ---- win_snap ----
def test_win_snap():
    assert run("win1", "win_snap left") == ps(_pssk("#{LEFT}"))
    assert run("win1", "win_snap FULL") == ps(_pssk("{F11}"))
    assert run("win1", "win_snap") is None  # "win_snap" lacks trailing space
    assert run("win1", "win_snap weird") == ps(_pssk("#{UP}"))


def test_win_snap_title():
    out = run("win1", "win_snap right my app's")
    assert out.startswith(PS + "B64<$p=Get-Process")
    assert "like '*my app''s*'" in out
    assert out.endswith(_pssk("#{RIGHT}") + ">")


def test_win_snap_linux_none():
    assert run("lin", "win_snap left") is None


# ---- drag ----
def test_drag_windows():
    out = run("win1", "drag 10,20 -30,40")
    assert out.startswith(PS) and "SetCursorPos(10,20)" in out
    assert "$x=10+(-30-10)*$i/20;$y=20+(40-20)*$i/20" in out
    assert out.endswith("'DRAG_OK'>")


def test_drag_none_cases():
    assert run("win1", "drag 1 2 3") is None
    assert run("lin", "drag 1 2 3 4") is None


# ---- scroll ----
def test_scroll_windows():
    assert "0,0,-360,0)" in run("win1", "scroll 3")
    assert "0,0,360,0)" in run("win1", "scroll -3")
    assert "0,0,-360,0)" in run("win1", "scroll abc")  # default 3
    assert run("win1", "scroll 1").endswith("'SCROLL_OK'>")


def test_scroll_linux():
    assert run("lin", "scroll 2") == "shell DISPLAY=:1 xdotool click 5"
    assert run("lin", "scroll -2") == "shell DISPLAY=:1 xdotool click 4"
    assert run("lin", "scroll 0") == "shell DISPLAY=:1 xdotool click 4"
    assert run("lin", "scroll x") == "shell DISPLAY=:1 xdotool click 5"


# ---- errors / deps ----
def test_missing_dep_raises():
    ns = _ns()
    del ns._sk
    with pytest.raises(AttributeError):
        mod.hc_ext_cmd(ns, "win1", "alt_tab")


def test_encoder_exception_propagates():
    def boom(s):
        raise ValueError("x")
    with pytest.raises(ValueError):
        run("win1", "alt_tab", _b64ps=boom)


def test_returns_str_or_none():
    for c in ("alt_tab", "scroll 1", "nope", "key a;b"):
        assert run("lin", c) is None or isinstance(run("lin", c), str)


# ---- real harness helpers & wrapper ----
def test_real_harness_encoding_roundtrip():
    out = mod.hc_ext_cmd(g, "win1" if "win1" in g._WIN_NODES else next(iter(g._WIN_NODES)),
                         "read_sel")
    assert out.startswith(PS)
    enc = out[len(PS):]
    assert base64.b64decode(enc).decode("utf-16-le") == "Get-Clipboard -Raw"


def test_wrapper_forwards(monkeypatch):
    seen = {}

    def fake(h, node, cmd):
        seen["a"] = (h, node, cmd)
        return "RET"
    monkeypatch.setattr(g, "_hc_ext_cmd_core", fake)
    assert g._hc_ext_cmd("n", "c") == "RET"
    assert seen["a"][0] is g and seen["a"][1:] == ("n", "c")


def test_wrapper_real_linux():
    node = "definitely-not-a-win-node"
    assert g._hc_ext_cmd(node, "alt_tab") == "shell DISPLAY=:1 xdotool key -- alt+Tab"
    assert g._hc_ext_cmd(node, "zzz") is None
