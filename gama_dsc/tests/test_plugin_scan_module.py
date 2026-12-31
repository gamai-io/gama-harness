import json
import os
import shutil
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

from gama_plugin_scan import plugin_scan


def _mf(name, tools=None, **kw):
    d = {"name": name, "tools": tools if tools is not None else [{"name": "t1", "command": ["echo", 1]}]}
    d.update(kw)
    return d


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.logs = []
        self.calls = []
        self.safe = False
        self.disabled = set()
        self.sync_exc = None
        self.validate_errs = {}
        h = types.SimpleNamespace()
        h.PLUGINS = {"stale": {}}
        h.PLUGIN_DIR = self.tmp
        h.PLUGIN_MAX_TIMEOUT = 60.0
        h.PLUGIN_SKIPPED = {"stale": "x"}
        h.PLUGIN_TOOLS = {"stale__tool": {}}
        h._PLUGIN_LOCK = threading.RLock()
        h._plugin_disabled_set = lambda: self.disabled
        h._plugin_log = lambda msg, level="info": self.logs.append((level, msg))
        h._plugin_refresh_sig = lambda: self.calls.append("sig")
        h._plugin_sync_tools = self._sync
        h._plugin_validate = lambda mf, d: self.validate_errs.get(d, [])
        h._safe_mode_on = lambda: self.safe
        h.json = json
        h.os = os
        self.h = h

    def _sync(self):
        self.calls.append("sync")
        if self.sync_exc:
            raise self.sync_exc

    def write(self, d, mf, raw=False):
        p = os.path.join(self.tmp, d)
        os.makedirs(p, exist_ok=True)
        with open(os.path.join(p, "plugin.json"), "w", encoding="utf-8") as f:
            f.write(mf if raw else json.dumps(mf))


class TestPluginScan(Base):
    def test_rebind_after_disabled_set_is_observed(self):
        self.write("a", _mf("a"))

        def disabled():
            self.h.PLUGIN_SKIPPED = {"live": "x"}
            return set()
        self.h._plugin_disabled_set = disabled
        r = plugin_scan(self.h)
        self.assertEqual(r["skipped"], 1)
        self.assertIn("live", self.h.PLUGIN_SKIPPED)

    def test_safe_mode_clears_and_returns_none(self):
        self.safe = True
        self.write("a", _mf("a"))
        self.assertIsNone(plugin_scan(self.h))
        self.assertEqual((self.h.PLUGINS, self.h.PLUGIN_TOOLS, self.h.PLUGIN_SKIPPED), ({}, {}, {}))
        self.assertEqual(self.calls, ["sig"])
        self.assertEqual(self.logs, [])

    def test_corrupt_disabled_fail_closed(self):
        self.disabled = {"__corrupt__"}
        self.write("a", _mf("a"))
        self.assertIsNone(plugin_scan(self.h))
        self.assertEqual(self.h.PLUGINS, {})
        self.assertEqual(self.calls, ["sig"])
        self.assertEqual(self.logs[0][0], "error")
        self.assertIn("korumpirana", self.logs[0][1])

    def test_missing_dir(self):
        self.h.PLUGIN_DIR = os.path.join(self.tmp, "nope")
        r = plugin_scan(self.h)
        self.assertEqual(r, {"ok": True, "found": 0, "plugins": 0, "enabled": 0, "tools": 0, "skipped": 0})
        self.assertEqual(self.calls, ["sync", "sig"])
        self.assertEqual(self.h.PLUGINS, {})

    def test_empty_dir_verbose_log(self):
        r = plugin_scan(self.h)
        self.assertEqual(r["found"], 0)
        self.assertEqual(len(self.logs), 1)
        self.assertIn("scan gotov: 0 manifesta", self.logs[0][1])

    def test_not_verbose_no_log(self):
        plugin_scan(self.h, verbose=False)
        self.assertEqual(self.logs, [])

    def test_listdir_error_logged(self):
        with mock.patch.object(os, "listdir", side_effect=OSError("boom")):
            r = plugin_scan(self.h, verbose=False)
        self.assertEqual(r["found"], 0)
        self.assertEqual(self.logs[0][0], "error")
        self.assertIn("boom", self.logs[0][1])
        self.assertEqual(self.calls, ["sync", "sig"])

    def test_ignores_files_and_dirs_without_manifest(self):
        open(os.path.join(self.tmp, "file.txt"), "w").close()
        os.makedirs(os.path.join(self.tmp, "nomf"))
        r = plugin_scan(self.h)
        self.assertEqual(r["found"], 0)

    def test_valid_plugin_tool_shape(self):
        self.write("a", _mf("a", [{"name": "t1", "description": "d" * 2000, "parameters": {"type": "object"},
                                   "command": ["echo", 1], "timeout_s": 500, "side_effect": " WRITE "}],
                            permissions={"net": True}))
        r = plugin_scan(self.h)
        self.assertEqual(r, {"ok": True, "found": 1, "plugins": 1, "enabled": 1, "tools": 1, "skipped": 0})
        t = self.h.PLUGIN_TOOLS["plugin__a__t1"]
        self.assertEqual(t["plugin"], "a")
        self.assertEqual(t["tool"], "t1")
        self.assertEqual(len(t["description"]), 1200)
        self.assertEqual(t["schema"], {"type": "object"})
        self.assertEqual(t["command"], ["echo", "1"])
        self.assertEqual(t["timeout_s"], 60.0)
        self.assertEqual(t["side_effect"], "write")
        self.assertEqual(t["permissions"], {"net": True})
        self.assertNotIn("stale", self.h.PLUGINS)
        self.assertEqual(self.calls, ["sync", "sig"])
        self.assertIn("1 manifesta, 1 aktivnih plugina, 1 alata, 0 preskoceno", self.logs[-1][1])

    def test_tool_defaults_and_schema_fallback(self):
        self.write("a", _mf("a", [{"name": "t", "schema": {"x": 1}}]))
        plugin_scan(self.h)
        t = self.h.PLUGIN_TOOLS["plugin__a__t"]
        self.assertEqual(t["schema"], {"x": 1})
        self.assertEqual(t["timeout_s"], 20.0)
        self.assertEqual(t["side_effect"], "none")
        self.assertEqual(t["command"], [])
        self.assertEqual(t["description"], "")
        self.assertEqual(t["permissions"], {})

    def test_timeout_below_max_kept(self):
        self.write("a", _mf("a", [{"name": "t", "timeout_s": 5}]))
        plugin_scan(self.h)
        self.assertEqual(self.h.PLUGIN_TOOLS["plugin__a__t"]["timeout_s"], 5.0)

    def test_duplicate_tool_names_first_wins(self):
        self.write("a", _mf("a", [{"name": "t", "description": "one"}, {"name": "t", "description": "two"}]))
        r = plugin_scan(self.h)
        self.assertEqual(r["tools"], 1)
        self.assertEqual(self.h.PLUGIN_TOOLS["plugin__a__t"]["description"], "one")

    def test_null_tools(self):
        self.write("a", {"name": "a", "tools": None})
        r = plugin_scan(self.h)
        self.assertEqual((r["plugins"], r["tools"]), (1, 0))

    def test_invalid_json_skipped(self):
        self.write("bad", "{not json", raw=True)
        self.write("ok", _mf("ok"))
        r = plugin_scan(self.h)
        self.assertEqual((r["found"], r["plugins"], r["skipped"]), (2, 1, 1))
        self.assertTrue(self.h.PLUGIN_SKIPPED["bad"].startswith("JSON greska: "))
        self.assertIn(("warning", "preskocen 'bad': " + self.h.PLUGIN_SKIPPED["bad"]), self.logs)
        self.assertNotIn("bad", self.h.PLUGINS)

    def test_validation_errors_joined_and_truncated(self):
        self.write("v", _mf("v"))
        self.validate_errs["v"] = ["e1", "e2"]
        plugin_scan(self.h)
        self.assertEqual(self.h.PLUGIN_SKIPPED["v"], "e1; e2")
        self.assertEqual(self.h.PLUGINS, {})
        self.validate_errs["v"] = ["x" * 400]
        plugin_scan(self.h)
        self.assertEqual(len(self.h.PLUGIN_SKIPPED["v"]), 300)

    def test_validate_receives_manifest_and_dirname(self):
        self.write("dirname", _mf("other"))
        seen = []
        self.h._plugin_validate = lambda mf, d: seen.append((mf["name"], d)) or []
        plugin_scan(self.h)
        self.assertEqual(seen, [("other", "dirname")])
        self.assertIn("plugin__dirname__t1", self.h.PLUGIN_TOOLS)

    def test_disabled_plugin_registered_but_no_tools(self):
        self.disabled = {"a"}
        self.write("a", _mf("a"))
        self.write("b", _mf("b"))
        r = plugin_scan(self.h)
        self.assertEqual(r, {"ok": True, "found": 2, "plugins": 2, "enabled": 1, "tools": 1, "skipped": 0})
        self.assertIn("a", self.h.PLUGINS)
        self.assertNotIn("plugin__a__t1", self.h.PLUGIN_TOOLS)
        self.assertTrue(any("'a' je disabled" in m for _, m in self.logs))

    def test_sorted_order_of_scan(self):
        for n in ("c", "a", "b"):
            self.write(n, _mf(n))
        plugin_scan(self.h)
        self.assertEqual(list(self.h.PLUGINS), ["a", "b", "c"])

    def test_sync_error_propagates_without_sig(self):
        self.sync_exc = RuntimeError("sync fail")
        self.write("a", _mf("a"))
        with self.assertRaises(RuntimeError):
            plugin_scan(self.h)
        self.assertEqual(self.calls, ["sync"])
        self.assertIn("a", self.h.PLUGINS)

    def test_lock_held_during_and_released_after(self):
        held = []
        self.h._plugin_refresh_sig = lambda: held.append(self.h._PLUGIN_LOCK._is_owned())
        plugin_scan(self.h)
        self.assertEqual(held, [True])
        self.assertFalse(self.h._PLUGIN_LOCK._is_owned())

    def test_live_dicts_same_objects(self):
        ids = (id(self.h.PLUGINS), id(self.h.PLUGIN_TOOLS), id(self.h.PLUGIN_SKIPPED))
        self.write("a", _mf("a"))
        plugin_scan(self.h)
        self.assertEqual(ids, (id(self.h.PLUGINS), id(self.h.PLUGIN_TOOLS), id(self.h.PLUGIN_SKIPPED)))

    def test_skipped_cleared_between_scans(self):
        self.write("bad", "nope", raw=True)
        plugin_scan(self.h)
        self.assertIn("bad", self.h.PLUGIN_SKIPPED)
        shutil.rmtree(os.path.join(self.tmp, "bad"))
        plugin_scan(self.h)
        self.assertEqual(self.h.PLUGIN_SKIPPED, {})

    def test_bad_timeout_value_raises(self):
        self.write("a", _mf("a", [{"name": "t", "timeout_s": "abc"}]))
        with self.assertRaises(ValueError):
            plugin_scan(self.h)


class TestWrapper(unittest.TestCase):
    def setUp(self):
        import gama_harness
        self.gh = gama_harness

    def test_default_verbose_true_and_forwarding(self):
        mod = sys.modules[self.gh.__name__]
        with mock.patch.object(self.gh, "_plugin_scan_core", return_value={"ok": 1}) as m:
            self.assertEqual(self.gh._plugin_scan(), {"ok": 1})
            m.assert_called_with(mod, verbose=True)
            self.gh._plugin_scan(False)
            m.assert_called_with(mod, verbose=False)
            self.gh._plugin_scan(verbose=False)
            m.assert_called_with(mod, verbose=False)

    def test_wrapper_core_is_module_function(self):
        self.assertIs(self.gh._plugin_scan_core, plugin_scan)


if __name__ == "__main__":
    unittest.main()
