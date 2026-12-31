"""Offline characterization tests for gama_plugin_admin.plugin_admin and harness wrapper g.plugin_admin."""
import os
import re
import threading
import types

import pytest

import gama_plugin_admin as pam
import gama_harness as g


def _ns(tmp_path, **kw):
    s = {"calls": [], "logs": [], "writes": [], "scans": []}
    ns = types.SimpleNamespace()
    ns.PLUGINS = {}
    ns.PLUGIN_DIR = str(tmp_path)
    ns.PLUGIN_SKIPPED = {}
    ns.PLUGIN_TOOLS = {}
    ns._PLUGIN_LOCK = threading.Lock()
    ns._disabled = set()
    ns._write_ok = True
    ns._scan_result = {"ok": True, "skipped": 0}
    ns._re = re
    ns.os = os
    ns._s = s

    def _dis():
        s["calls"].append("disabled_set")
        return set(ns._disabled)

    def _wr(dis):
        s["writes"].append(set(dis))
        if ns._write_ok:
            ns._disabled = set(dis)
        return ns._write_ok

    def _log(msg, level="info"):
        s["logs"].append((msg, level))

    def _mr():
        s["calls"].append("maybe_reload")

    def _scan(verbose=False):
        s["scans"].append(verbose)
        return dict(ns._scan_result)

    ns._plugin_disabled_set = _dis
    ns._plugin_disabled_write = _wr
    ns._plugin_log = _log
    ns._plugin_maybe_reload = _mr
    ns._plugin_scan = _scan
    for k, v in kw.items():
        setattr(ns, k, v)
    return ns


def _populated(tmp_path):
    ns = _ns(tmp_path)
    ns.PLUGINS = {
        "beta": {"version": "2", "description": "d" * 300,
                 "tools": [{"side_effect": "write"}, {"side_effect": "write"}, {}]},
        "alpha": {"version": "1", "tools": []},
        "junk": "not a dict",
    }
    ns.PLUGIN_TOOLS = {"b_tool": {"plugin": "beta", "side_effect": "write", "timeout_s": 5,
                                  "command": ["x"], "schema": {"a": 1}},
                       "a_tool": {"plugin": "alpha"},
                       "z_tool": {"plugin": "other"}}
    ns.PLUGIN_SKIPPED = {"bad": "no manifest"}
    return ns


def test_rebind_after_maybe_reload_is_observed(tmp_path):
    ns = _populated(tmp_path)

    def mr():
        ns.PLUGINS = {"new": {"version": "9", "tools": []}}
        ns.PLUGIN_TOOLS = {"new_tool": {"plugin": "new"}}
        ns.PLUGIN_SKIPPED = {"old": "x"}
    ns._plugin_maybe_reload = mr
    r = pam.plugin_admin(ns, "list")
    assert [p["name"] for p in r["plugins"]] == ["new"]
    assert r["tools"] == ["new_tool"]
    assert r["skipped"] == [{"name": "old", "reason": "x"}]


def test_rebind_after_scan_is_observed(tmp_path):
    ns = _populated(tmp_path)

    def scan(verbose=False):
        ns.PLUGIN_TOOLS = {"new_tool": {"plugin": "alpha"}}
        return {"ok": True}
    ns._plugin_scan = scan
    r = pam.plugin_admin(ns, "reload")
    assert r["tool_names"] == ["new_tool"]


def test_list_shape(tmp_path):
    ns = _populated(tmp_path)
    ns._disabled = {"alpha"}
    r = pam.plugin_admin(ns)
    assert r["ok"] and r["action"] == "list" and r["count"] == 2
    assert [p["name"] for p in r["plugins"]] == ["alpha", "beta"]
    a, b = r["plugins"]
    assert a["enabled"] is False and b["enabled"] is True
    assert a["tools"] == ["a_tool"] and b["tools"] == ["b_tool"]
    assert a["side_effects"] == [] and b["side_effects"] == ["none", "write"]
    assert len(b["description"]) == 200 and b["version"] == "2"
    assert b["dir"] == os.path.join(str(tmp_path), "beta")
    assert r["skipped"] == [{"name": "bad", "reason": "no manifest"}]
    assert r["tools"] == ["a_tool", "b_tool", "z_tool"]
    assert r["dir"] == str(tmp_path)
    assert ns._s["calls"][0] == "maybe_reload"


def test_list_empty_and_defaults(tmp_path):
    ns = _ns(tmp_path)
    for kw in ({}, {"action": ""}, {"action": None}, {"action": "  LIST "}):
        r = pam.plugin_admin(ns, **kw)
        assert r["ok"] and r["action"] == "list" and r["count"] == 0
        assert r["plugins"] == [] and r["skipped"] == [] and r["tools"] == []


def test_reload(tmp_path):
    ns = _populated(tmp_path)
    ns._scan_result = {"ok": True, "loaded": 2}
    r = pam.plugin_admin(ns, "reload")
    assert r == {"ok": True, "loaded": 2, "action": "reload",
                 "tool_names": ["a_tool", "b_tool", "z_tool"]}
    assert ns._s["scans"] == [True]


@pytest.mark.parametrize("act", ["enable", "disable"])
def test_enable_disable(tmp_path, act):
    ns = _populated(tmp_path)
    ns._disabled = {"beta"} if act == "enable" else set()
    ns._scan_result = {"skipped": "3"}
    r = pam.plugin_admin(ns, act, "beta")
    assert r == {"ok": True, "action": act, "name": "beta", "enabled": act == "enable",
                 "tools": ["b_tool"], "skipped": 3}
    assert ns._s["writes"] == [set() if act == "enable" else {"beta"}]
    assert ns._s["scans"] == [True]


def test_enable_disable_missing_name_and_plugin(tmp_path):
    ns = _populated(tmp_path)
    assert pam.plugin_admin(ns, "enable", "") == {"ok": False, "err": "missing name"}
    assert pam.plugin_admin(ns, "disable", "nope") == {"ok": False, "err": "no plugin 'nope'"}
    assert ns._s["writes"] == [] and ns._s["scans"] == []


def test_disable_known_via_skipped_or_dir(tmp_path):
    ns = _populated(tmp_path)
    assert pam.plugin_admin(ns, "disable", "bad")["ok"] is True
    (tmp_path / "ondisk").mkdir()
    r = pam.plugin_admin(ns, "disable", "ondisk")
    assert r["ok"] and r["tools"] == [] and r["skipped"] == 0
    assert ns._disabled == {"bad", "ondisk"}


def test_write_failure(tmp_path):
    ns = _populated(tmp_path)
    ns._write_ok = False
    r = pam.plugin_admin(ns, "disable", "alpha")
    assert r == {"ok": False, "err": "Cannot write _plugins_disabled.json"}
    assert ns._s["scans"] == []


def test_info_ok(tmp_path):
    ns = _populated(tmp_path)
    ns._disabled = {"beta"}
    r = pam.plugin_admin(ns, "info", "beta")
    assert r["ok"] and r["action"] == "info" and r["name"] == "beta"
    assert r["enabled"] is False
    assert r["manifest"] == ns.PLUGINS["beta"] and r["manifest"] is not ns.PLUGINS["beta"]
    assert r["tools"] == {"b_tool": {"side_effect": "write", "timeout_s": 5,
                                     "command": ["x"], "schema": {"a": 1}}}
    assert r["dir"] == os.path.join(str(tmp_path), "beta")


def test_info_errors(tmp_path):
    ns = _populated(tmp_path)
    assert pam.plugin_admin(ns, "info") == {"ok": False, "err": "missing name"}
    assert pam.plugin_admin(ns, "info", "bad") == {"ok": False, "name": "bad", "skipped": True,
                                                    "reason": "no manifest"}
    assert pam.plugin_admin(ns, "info", "ghost") == {"ok": False, "err": "no plugin 'ghost'"}
    # non-dict manifest and empty manifest both count as missing
    assert pam.plugin_admin(ns, "info", "junk")["err"] == "no plugin 'junk'"
    ns.PLUGINS["empty"] = {}
    assert pam.plugin_admin(ns, "info", "empty")["err"] == "no plugin 'empty'"


def test_unknown_action(tmp_path):
    ns = _ns(tmp_path)
    r = pam.plugin_admin(ns, "  Frobnicate ")
    assert r == {"ok": False,
                 "err": "Unknown action 'frobnicate' (list|reload|enable|disable|info)"}


@pytest.mark.parametrize("bad", ["a/b", "a b", "x..y", "..", "n" * 81, "a;b", "é"])
def test_invalid_names(tmp_path, bad):
    ns = _populated(tmp_path)
    assert pam.plugin_admin(ns, "info", bad) == {"ok": False, "err": "invalid plugin name"}
    assert ns._s["calls"] == [] and ns._s["writes"] == []


def test_valid_name_boundary_and_whitespace(tmp_path):
    ns = _ns(tmp_path)
    ns.PLUGINS["a" * 80] = {"v": 1}
    assert pam.plugin_admin(ns, "info", "a" * 80)["ok"] is True
    ns.PLUGINS["a-b_c.1"] = {"v": 1}
    assert pam.plugin_admin(ns, "info", "  a-b_c.1 ")["name"] == "a-b_c.1"


def test_state_not_mutated_by_list_info(tmp_path):
    ns = _populated(tmp_path)
    before = (dict(ns.PLUGINS), dict(ns.PLUGIN_TOOLS), dict(ns.PLUGIN_SKIPPED))
    pam.plugin_admin(ns, "list")
    pam.plugin_admin(ns, "info", "beta")
    assert (ns.PLUGINS, ns.PLUGIN_TOOLS, ns.PLUGIN_SKIPPED) == before


def test_exception_logged_and_wrapped(tmp_path):
    ns = _ns(tmp_path)

    def boom():
        raise RuntimeError("x" * 500)

    ns._plugin_maybe_reload = boom
    r = pam.plugin_admin(ns, "list")
    assert r["ok"] is False and r["err"] == "plugin_admin: " + "x" * 200
    assert ns._s["logs"] == [("plugin_admin greska: " + "x" * 160, "error")]


def test_scan_exception_in_reload(tmp_path):
    ns = _ns(tmp_path)

    def bad_scan(verbose=False):
        raise ValueError("scan fail")

    ns._plugin_scan = bad_scan
    r = pam.plugin_admin(ns, "reload")
    assert r == {"ok": False, "err": "plugin_admin: scan fail"}
    assert ns._s["logs"][0][1] == "error"


def test_lock_released_after_call(tmp_path):
    ns = _populated(tmp_path)
    pam.plugin_admin(ns, "list")
    pam.plugin_admin(ns, "info", "beta")
    assert ns._PLUGIN_LOCK.acquire(blocking=False)
    ns._PLUGIN_LOCK.release()


def test_wrapper_defaults_and_forwarding(monkeypatch):
    seen = []

    def fake(harness, action="list", name=""):
        seen.append((harness, action, name))
        return {"ok": True}

    monkeypatch.setattr(g, "plugin_admin_core", fake)
    assert g.plugin_admin() == {"ok": True}
    assert g.plugin_admin("info", "p") == {"ok": True}
    assert g.plugin_admin(name="q", action="enable") == {"ok": True}
    assert seen == [(g, "list", ""), (g, "info", "p"), (g, "enable", "q")]
