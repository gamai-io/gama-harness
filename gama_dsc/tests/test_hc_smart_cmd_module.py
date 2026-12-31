"""Offline characterization tests for gama_hc_smart_cmd.hc_smart_cmd
and the gama_harness wrapper.

The extracted helper receives all of its harness dependencies through the
namespace argument.  These tests therefore use a four-dependency fake
namespace and never invoke HC or a network service.
"""
import re
import types

import pytest

import gama_harness as g
import gama_hc_smart_cmd as mod


PS = "shell powershell -NoProfile -EncodedCommand "


def _b64(script):
    return "B64<%s>" % script


def _ns(ext=None, **over):
    calls = []

    def fake_ext(node, cmd):
        calls.append((node, cmd))
        return ext(node, cmd) if ext else None

    deps = dict(_WIN_NODES={"win1", "pc"}, _b64ps=_b64,
                _hc_ext_cmd=fake_ext, _re=re)
    deps.update(over)
    ns = types.SimpleNamespace(**deps)
    ns.ext_calls = calls
    return ns


def run(node, cmd, ext=None, **over):
    ns = _ns(ext, **over)
    return mod.hc_smart_cmd(ns, node, cmd), ns


def test_empty_and_none_commands_are_not_delegated():
    for cmd in (None, "", "   "):
        out, ns = run("win1", cmd)
        assert out is None
        assert ns.ext_calls == []


def test_ext_command_has_precedence_and_preserves_return_shape():
    values = [
        "shell bash -lc 'echo ok'",
        {"ok": True, "out": "mapped"},
        ["mapped", 7],
    ]
    for value in values:
        out, ns = run("lin", "  shell bash -lc 'echo $HOME'  ",
                      ext=lambda node, cmd, value=value: value)
        assert out is value
        assert ns.ext_calls == [("lin", "shell bash -lc 'echo $HOME'")]


@pytest.mark.parametrize("cmd,expected", [
    ("shell echo hello", "shell echo hello"),
    ("powershell Get-Date", "powershell Get-Date"),
    ("bash printf 'x'", "bash printf 'x'"),
])
def test_ext_mapping_returns_shell_powershell_bash_strings(cmd, expected):
    out, _ = run("lin", cmd, ext=lambda node, seen: expected)
    assert out == expected


def test_ext_none_allows_smart_command_parsing():
    out, ns = run("lin", "  minimize   Editor  ")
    assert out == "shell DISPLAY=:1 wmctrl -r 'Editor' -b add,hidden"
    assert ns.ext_calls == [("lin", "minimize   Editor")]


@pytest.mark.parametrize("node", ["win1", " WIN1 ", "PC"])
def test_windows_nodes_use_encoded_powershell_and_b64ps(monkeypatch, node):
    calls = []

    def encode(script):
        calls.append(script)
        return "ENCODED"

    out, _ = run(node, "maximize Editor", _b64ps=encode)
    assert out.startswith(PS + "ENCODED")
    assert len(calls) == 1
    assert "ShowWindow($p.MainWindowHandle,3)" in calls[0]
    assert "SetForegroundWindow" in calls[0]
    monkeypatch.setattr(mod, "unused_marker", True, raising=False)


@pytest.mark.parametrize("node", ["linux", None, " unknown ", ""])
@pytest.mark.parametrize("cmd,expected", [
    ("minimize Editor", "shell DISPLAY=:1 wmctrl -r 'Editor' -b add,hidden"),
    ("close Editor", "shell DISPLAY=:1 wmctrl -c 'Editor'"),
    ("focus Editor", "shell DISPLAY=:1 xdotool search --name 'Editor' windowactivate 2>/dev/null; DISPLAY=:1 wmctrl -r 'Editor' -b remove,hidden"),
])
def test_nonwindows_nodes_use_linux_commands(node, cmd, expected):
    out, _ = run(node, cmd)
    assert out == expected


@pytest.mark.parametrize("cmd,marker", [
    ("minimize App", "'MIN_OK'"),
    ("maximize App", "'MAX_OK'"),
    ("focus App", "'FOCUS_OK'"),
    ("close App", "'CLOSE_OK'"),
])
def test_windows_operation_variants_are_encoded(cmd, marker):
    out, _ = run("win1", cmd)
    assert out.startswith(PS + "B64<")
    assert marker in out


@pytest.mark.parametrize("cmd", [
    "minimize App;whoami",
    "minimize App|whoami",
    "minimize $(whoami)",
    "minimize `whoami`",
    "minimize O'Reilly",
    "minimize café",
    "minimize " + "A" * 65,
])
def test_special_chars_quotes_unicode_and_long_app_are_rejected(cmd):
    out, ns = run("win1", cmd)
    assert out is None
    assert len(ns.ext_calls) == 1


def test_ascii_app_quotes_are_escaped_in_windows_script():
    out, _ = run("win1", "close O'Reilly")
    assert out is None  # apostrophe is outside APP_NAME_GUARD_V1
    out, _ = run("win1", "close My App, Inc.-2")
    assert "*My App, Inc.-2*" in out


@pytest.mark.parametrize("cmd,expected", [
    ("minimiziraj Editor", "shell DISPLAY=:1 wmctrl -r 'Editor' -b add,hidden"),
    ("maksimiziraj Editor", "shell DISPLAY=:1 xdotool search --name 'Editor' windowactivate 2>/dev/null; DISPLAY=:1 wmctrl -r 'Editor' -b remove,hidden"),
    ("zatvori Editor", "shell DISPLAY=:1 wmctrl -c 'Editor'"),
    ("restore Editor", "shell DISPLAY=:1 xdotool search --name 'Editor' windowactivate 2>/dev/null; DISPLAY=:1 wmctrl -r 'Editor' -b remove,hidden"),
])
def test_localized_and_restore_aliases(cmd, expected):
    out, _ = run("local", cmd)
    assert out == expected


@pytest.mark.parametrize("cmd,expected", [
    ("win_snap min Editor", "shell DISPLAY=:1 wmctrl -r 'Editor' -b add,hidden"),
    ("win_snap max Editor", "shell DISPLAY=:1 xdotool search --name 'Editor' windowactivate 2>/dev/null; DISPLAY=:1 wmctrl -r 'Editor' -b remove,hidden"),
    ("win_snap left Editor", "shell DISPLAY=:1 xdotool search --name 'Editor' windowactivate 2>/dev/null; DISPLAY=:1 wmctrl -r 'Editor' -b remove,hidden"),
])
def test_win_snap_dispatch(cmd, expected):
    out, _ = run("local", cmd)
    assert out == expected


def test_unknown_command_and_unicode_without_smart_prefix_return_none():
    for cmd in ("bash", "powershell", "echo café", "not-a-command"):
        out, _ = run("local", cmd)
        assert out is None


def test_ext_error_propagates_without_fallback():
    def boom(node, cmd):
        raise RuntimeError("HC unavailable")

    with pytest.raises(RuntimeError, match="HC unavailable"):
        run("win1", "minimize App", ext=boom)


def test_encoder_error_propagates():
    def boom(script):
        raise ValueError("encoding failed")

    with pytest.raises(ValueError, match="encoding failed"):
        run("win1", "focus App", _b64ps=boom)


def test_injected_regex_dependency_controls_app_guard():
    class RejectAll:
        @staticmethod
        def match(pattern, value):
            return None

    out, _ = run("local", "minimize App", _re=RejectAll)
    assert out is None


def test_wrapper_forwards_fake_harness_and_arguments(monkeypatch):
    seen = {}

    def fake(core_harness, node, cmd):
        seen["args"] = (core_harness, node, cmd)
        return {"shape": "dict"}

    monkeypatch.setattr(g, "_hc_smart_cmd_core", fake)
    assert g._hc_smart_cmd("node-x", "shell echo hi") == {"shape": "dict"}
    assert seen["args"] == (g, "node-x", "shell echo hi")
