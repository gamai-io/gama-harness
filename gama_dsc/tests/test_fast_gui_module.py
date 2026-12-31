"""Offline characterization tests for gama_fast_gui.fast_gui and its harness wrapper."""
import types

import pytest

import gama_fast_gui as fg
import gama_harness as g


def make_harness(*, aliases=None, titles=None, verify=None, fleet=None, emit=None, clock=None):
    calls = {"titles": [], "verify": [], "fleet": [], "emit": [], "sleep": []}
    aliases = {} if aliases is None else aliases
    titles = [] if titles is None else titles
    if verify is None:
        verify = lambda node, command, result, pre: {
            "ok": bool(isinstance(result, dict) and result.get("ok")),
            "verified": bool(isinstance(result, dict) and result.get("ok")),
            "err": result.get("err") if isinstance(result, dict) else None,
        }
    fleet = {} if fleet is None else fleet
    emit = [] if emit is None else emit

    def node_titles(node):
        calls["titles"].append(node)
        if isinstance(titles, Exception):
            raise titles
        return titles(node) if callable(titles) else titles

    def verify_branch(node, command, result, pre):
        calls["verify"].append((node, command, result, pre))
        if isinstance(verify, Exception):
            raise verify
        return verify(node, command, result, pre) if callable(verify) else verify

    def fleet_hc(node, command, **kwargs):
        calls["fleet"].append((node, command, kwargs))
        item = fleet.get(command, {"ok": False, "err": "missing"})
        if isinstance(item, list):
            item = item.pop(0) if item else {"ok": False, "err": "exhausted"}
        if isinstance(item, Exception):
            raise item
        return item

    def emit_gama(event):
        calls["emit"].append(event)
        if isinstance(emit, Exception):
            raise emit

    class Clock:
        def sleep(self, seconds):
            calls["sleep"].append(seconds)

    h = types.SimpleNamespace(
        APP_ALIASES=aliases,
        _node_titles=node_titles,
        _verify_branch=verify_branch,
        emit_gama=emit_gama,
        fleet_hc=fleet_hc,
        time=clock or Clock(),
    )
    return h, calls


def test_known_alias_happy_path_types_and_shape():
    h, calls = make_harness(
        aliases={"calc": ["xcalc"]},
        fleet={
            "open Calc": {"ok": True, "raw": "opened"},
            "activate Calc": {"ok": True},
            "type 2+2": {"ok": True},
        },
    )

    out = fg.fast_gui(h, "n1", "Calc", "2+2")

    assert out == {
        "ok": True,
        "say": "Otvoren Calc @n1 [verified]; ukucano: 2+2",
        "steps": 1,
        "fastpath": "gui",
        "trajectory": [{"tool": "hc:n1", "args": {"cmd": "open Calc"}, "ok": True}],
    }
    assert calls["emit"] == ["🔧 hc n1: open Calc"]
    assert calls["titles"] == []  # known aliases skip the pre-title lookup
    assert calls["verify"] == [("n1", "open Calc", {"ok": True, "raw": "opened"}, None)]
    assert calls["fleet"] == [
        ("n1", "open Calc", {"timeout": 60}),
        ("n1", "activate Calc", {"timeout": 30}),
        ("n1", "type 2+2", {"timeout": 60}),
    ]
    assert calls["sleep"] == [0.6]


@pytest.mark.parametrize("node, app, txt", [("", "", ""), ("node-a", "paint", "hello")])
def test_empty_and_alias_input_variants_are_forwarded_and_return_normal_shape(node, app, txt):
    h, calls = make_harness(titles=["node-a-title"], fleet={"open " + str(app): {"ok": True}})
    out = fg.fast_gui(h, node, app, txt)

    assert set(out) == {"ok", "say", "steps", "fastpath", "trajectory"}
    assert out["ok"] is True
    assert out["steps"] == 1 and out["fastpath"] == "gui"
    assert calls["fleet"][0][1] == "open " + str(app)
    assert calls["fleet"][0][2] == {"timeout": 60}


def test_none_app_is_not_normalized_before_command_concatenation():
    h, calls = make_harness(titles=[])
    with pytest.raises(TypeError, match=r"concatenate str \(not \"NoneType\"\)"):
        fg.fast_gui(h, "node-a", None, None)
    assert calls["emit"] == ["🔧 hc node-a: open None"]


def test_unknown_app_uses_node_titles_as_pre_and_no_text_actions():
    h, calls = make_harness(
        aliases={},
        titles=["Desktop node-a"],
        verify={"ok": True, "verified": False, "verify_windows": True, "err": "uncertain"},
        fleet={"open mystery": {"ok": True}},
    )

    out = fg.fast_gui(h, "node-a", "mystery", "")

    assert out["say"] == "Otvoren mystery @node-a [NEVERIFIED]"
    assert calls["titles"] == ["node-a"]
    assert calls["verify"] == [("node-a", "open mystery", {"ok": True}, ["Desktop node-a"])]
    assert calls["fleet"] == [("node-a", "open mystery", {"timeout": 60})]
    assert calls["sleep"] == []


def test_open_failure_falls_back_to_run_exe_and_reverifies():
    def titles(node):
        return ["node-title", "xcalc"]

    def verify(node, command, result, pre):
        return {"ok": False, "err": "open failed"}

    h, calls = make_harness(
        titles=titles,
        verify=verify,
        fleet={
            "open calc": {"ok": False, "err": "no open"},
            "run calc": {"ok": False, "err": "no run"},
            "run calc.exe": {"ok": True, "err": None},
        },
    )

    out = fg.fast_gui(h, "n1", "calc", None)

    assert out["ok"] is True
    assert out["say"] == "Otvoren calc @n1 [verified]"
    assert calls["fleet"] == [
        ("n1", "open calc", {"timeout": 60}),
        ("n1", "run calc", {"timeout": 60}),
        ("n1", "run calc.exe", {"timeout": 60}),
    ]
    # _reverify calls _node_titles and is guarded independently from the initial pre lookup.
    assert calls["titles"] == ["n1", "n1"]


def test_failure_uses_calculator_candidate_and_preserves_error_shape():
    h, calls = make_harness(
        fleet={
            "open zbroj": {"ok": False, "err": "not found"},
            "run xcalc": {"ok": True, "err": "candidate"},
        },
    )

    out = fg.fast_gui(h, "n2", "zbroj", None)

    assert out["ok"] is True
    assert out["say"] == "Otvoren xcalc @n2"
    assert calls["fleet"] == [
        ("n2", "open zbroj", {"timeout": 60}),
        ("n2", "run zbroj", {"timeout": 60}),
        ("n2", "run zbroj.exe", {"timeout": 60}),
        ("n2", "run xcalc", {"timeout": 60}),
    ]


def test_total_failure_and_fleet_exception_return_deterministic_failure_shape():
    h, _ = make_harness(fleet={"open app": {"ok": False, "err": "down"}})
    out = fg.fast_gui(h, "n3", "app", None)
    assert out == {
        "ok": False,
        "say": "Greska otvaranja app @n3: down",
        "steps": 1,
        "fastpath": "gui",
        "trajectory": [{"tool": "hc:n3", "args": {"cmd": "open app"}, "ok": False}],
    }

    h2, calls2 = make_harness(fleet={"open app": RuntimeError("network")})
    with pytest.raises(RuntimeError, match="network"):
        fg.fast_gui(h2, "n3", "app", None)
    assert calls2["emit"] == ["🔧 hc n3: open app"]


def test_emit_and_reverify_title_errors_are_tolerated():
    h, calls = make_harness(
        aliases={"app": ["app"]},
        titles=RuntimeError("titles unavailable"),
        emit=RuntimeError("event sink unavailable"),
        fleet={
            "open app": {"ok": False},
            "run app": {"ok": True},
        },
    )
    out = fg.fast_gui(h, "n4", "app", "")

    assert out["ok"] is True and out["say"] == "Otvoren app @n4"
    assert calls["emit"] == ["🔧 hc n4: open app"]
    # The fallback's _reverify catches the title exception and reports unverified.
    assert calls["titles"] == ["n4"]


def test_verify_branch_exception_is_not_swallowed():
    h, _ = make_harness(verify=ValueError("bad verification"), fleet={"open app": {"ok": True}})
    with pytest.raises(ValueError, match="bad verification"):
        fg.fast_gui(h, "n5", "app", None)


def test_harness_wrapper_forwards_namespace_and_arguments(monkeypatch):
    if getattr(g._fast_gui, "__name__", "") != "_fast_gui":
        pytest.skip("external profile overrides _fast_gui")
    seen = {}

    def fake(harness, node, app, txt):
        seen["args"] = (harness, node, app, txt)
        return {"ok": "sentinel"}

    monkeypatch.setattr(g, "_fast_gui_core", fake)
    assert g._fast_gui("n", "a", "t") == {"ok": "sentinel"}
    assert seen["args"] == (g, "n", "a", "t")
