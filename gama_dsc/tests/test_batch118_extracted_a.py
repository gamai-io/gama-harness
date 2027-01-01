"""Batch 118 (group A): wrappers in gama_harness.py + extracted gama_core package functions.

Only temp dirs / fakes are used: no network, DB, mail or destructive operations.
"""
import importlib
import inspect
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace as NS
from unittest import mock

# (wrapper name, package module, core alias in gama_harness)
SPECS = [
    ("_mm_apply_to_messages", "gama_core.llm.mm_apply_to_messages", "_mm_apply_to_messages_core"),
    ("_scope_write_check", "gama_core.security.scope_write_check", "_scope_write_check_core"),
    ("_metrics", "gama_core.runtime.metrics", "_metrics_core"),
    ("_hunk_approve", "gama_core.tools.hunk_approve", "_hunk_approve_core"),
    ("_bg_subs_notify", "gama_core.runtime.bg_subs_notify", "_bg_subs_notify_core"),
    ("_subagent_hist_add", "gama_core.sessions.subagent_hist_add", "_subagent_hist_add_core"),
    ("tool_policy", "gama_core.security.tool_policy", "tool_policy_core"),
    ("_ponuda_hist_load", "gama_core.business.ponuda_hist_load", "_ponuda_hist_load_core"),
    ("_gen_direct_blocked", "gama_core.security.gen_direct_blocked", "_gen_direct_blocked_core"),
    ("_fast_winop", "gama_core.fastpath.fast_winop", "_fast_winop_core"),
    ("tool_crew", "gama_core.agent.tool_crew", "tool_crew_core"),
    ("try_fast_explain_https", "gama_core.fastpath.try_fast_explain_https", "try_fast_explain_https_core"),
    ("_sess_export_md", "gama_core.sessions.sess_export_md", "_sess_export_md_core"),
    ("_repo_py", "gama_core.tools.repo_py", "_repo_py_core"),
    ("_quick_file_count", "gama_core.tools.quick_file_count", "_quick_file_count_core"),
]
EMPTY = inspect.Parameter.empty
_H = None


def harness_mod():
    global _H
    if _H is None:
        _H = importlib.import_module("gama_harness")
    return _H


def pkg_fn(modname, fname):
    return getattr(importlib.import_module(modname), fname)


def F(name):
    for n, m, _ in SPECS:
        if n == name:
            return pkg_fn(m, n)
    raise KeyError(name)


def _sig(fn):
    return [(p.name, p.default) for p in inspect.signature(fn).parameters.values()]


def _boom(*a, **k):
    raise RuntimeError("boom")


def _gated(hm, name):
    """True when the harness wrapper was replaced by the fastpath gate (returns None always)."""
    if not name.startswith("try_fast_") and name != "_fast_winop":
        return False
    f = getattr(hm, name)
    return getattr(f, "__name__", "") in ("<lambda>", "_pub_none")


class TestWrapperImportAndSignature(unittest.TestCase):
    def test_core_alias_is_package_function(self):
        hm = harness_mod()
        for name, mod, alias in SPECS:
            with self.subTest(name=name):
                self.assertIs(getattr(hm, alias), pkg_fn(mod, name))

    def test_package_signature_first_param_harness(self):
        for name, mod, _ in SPECS:
            with self.subTest(name=name):
                self.assertEqual(_sig(pkg_fn(mod, name))[0], ("harness", EMPTY))

    def test_wrapper_signature_is_package_minus_harness(self):
        hm = harness_mod()
        for name, mod, _ in SPECS:
            with self.subTest(name=name):
                if _gated(hm, name):
                    self.skipTest("gated by fastpath gate")
                self.assertEqual(_sig(getattr(hm, name)), _sig(pkg_fn(mod, name))[1:])

    def test_known_defaults(self):
        self.assertEqual(_sig(F("_mm_apply_to_messages")),
                         [("harness", EMPTY), ("messages", EMPTY), ("model", None)])
        self.assertEqual(_sig(F("_scope_write_check")),
                         [("harness", EMPTY), ("name", EMPTY), ("args", EMPTY), ("sid", "")])
        self.assertEqual(_sig(F("_bg_subs_notify")),
                         [("harness", EMPTY), ("parent_sid", EMPTY), ("bg_id", EMPTY), ("r", EMPTY)])
        self.assertEqual(_sig(F("tool_policy")), [("harness", EMPTY), ("args", None)])
        self.assertEqual(_sig(F("_fast_winop")), [("harness", EMPTY), ("text", EMPTY), ("sid", None)])
        self.assertEqual(_sig(F("tool_crew")),
                         [("harness", EMPTY), ("goal", EMPTY), ("n", 4), ("timeout", 120)])
        self.assertEqual(_sig(F("_gen_direct_blocked")), [("harness", EMPTY), ("text", None)])
        self.assertEqual(_sig(F("_ponuda_hist_load")), [("harness", EMPTY)])
        for n in ("_metrics", "_hunk_approve", "_subagent_hist_add", "_sess_export_md", "_repo_py",
                  "_quick_file_count", "try_fast_explain_https"):
            self.assertEqual(len(_sig(F(n))), 2, n)

    def test_wrappers_forward_harness_module_and_args(self):
        hm = harness_mod()
        calls = {
            "_mm_apply_to_messages": ((([1],), {"model": "m"}), ([1],), {"model": "m"}),
            "_scope_write_check": ((("fs_write", {"p": 1}), {"sid": "s"}), ("fs_write", {"p": 1}), {"sid": "s"}),
            "_metrics": ((({"action": "x"},), {}), ({"action": "x"},), {}),
            "_hunk_approve": ((({"op": "preview"},), {}), ({"op": "preview"},), {}),
            "_bg_subs_notify": ((("p", "b", {"ok": 1}), {}), ("p", "b", {"ok": 1}), {}),
            "_subagent_hist_add": ((({"id": "a"},), {}), ({"id": "a"},), {}),
            "tool_policy": ((({"action": "list"},), {}), (), {"args": {"action": "list"}}),
            "_ponuda_hist_load": (((), {}), (), {}),
            "_gen_direct_blocked": ((("t",), {}), (), {"text": "t"}),
            "_fast_winop": ((("t",), {"sid": "s"}), ("t",), {"sid": "s"}),
            "tool_crew": ((("g",), {"n": 2, "timeout": 5}), ("g",), {"n": 2, "timeout": 5}),
            "try_fast_explain_https": ((("t",), {}), ("t",), {}),
            "_sess_export_md": ((("sid",), {}), ("sid",), {}),
            "_repo_py": ((("/r",), {}), ("/r",), {}),
            "_quick_file_count": ((("t",), {}), ("t",), {}),
        }
        for name, mod, alias in SPECS:
            with self.subTest(name=name):
                if _gated(hm, name):
                    self.skipTest("gated by fastpath gate")
                (a, kw), ea, ekw = calls[name]
                with mock.patch.object(hm, alias, return_value="SENTINEL") as m:
                    r = getattr(hm, name)(*a, **kw)
                self.assertEqual(r, "SENTINEL")
                args, kwargs = m.call_args
                self.assertIs(args[0], hm)
                self.assertEqual(tuple(args[1:]), ea)
                self.assertEqual(kwargs, ekw)

    def test_wrapper_defaults_preserved(self):
        hm = harness_mod()
        with mock.patch.object(hm, "_mm_apply_to_messages_core", return_value=1) as m:
            hm._mm_apply_to_messages([])
        self.assertEqual(m.call_args[1], {"model": None})
        with mock.patch.object(hm, "_scope_write_check_core", return_value=1) as m:
            hm._scope_write_check("n", {})
        self.assertEqual(m.call_args[1], {"sid": ""})
        with mock.patch.object(hm, "tool_policy_core", return_value=1) as m:
            hm.tool_policy()
        self.assertEqual(m.call_args[1], {"args": None})
        with mock.patch.object(hm, "_gen_direct_blocked_core", return_value=1) as m:
            hm._gen_direct_blocked()
        self.assertEqual(m.call_args[1], {"text": None})
        with mock.patch.object(hm, "tool_crew_core", return_value=1) as m:
            hm.tool_crew("g")
        self.assertEqual(m.call_args[1], {"n": 4, "timeout": 120})
        if not _gated(hm, "_fast_winop"):
            with mock.patch.object(hm, "_fast_winop_core", return_value=1) as m:
                hm._fast_winop("t")
            self.assertEqual(m.call_args[1], {"sid": None})


class TestMmApply(unittest.TestCase):
    def _h(self, items, **kw):
        logs = []
        d = dict(CONFIG={"model": "cfg"}, _mm_images_get=lambda: items,
                 _model_override_get=lambda: "", _req_model_get=lambda: "",
                 _shrink_b64=lambda x: x, log=lambda *a, **k: logs.append(a))
        d.update(kw)
        h = NS(**d)
        h.logs = logs
        return h

    def test_no_images(self):
        msgs = [{"role": "user", "content": "x"}]
        self.assertEqual(F("_mm_apply_to_messages")(self._h([]), msgs), (msgs, ""))

    def test_non_vision_fallback(self):
        mm = NS(model_supports_vision=lambda m: False, attach_to_messages=_boom)
        with mock.patch.dict(sys.modules, {"gama_multimodal": mm}):
            msgs = [{"role": "user", "content": "x"}]
            self.assertEqual(F("_mm_apply_to_messages")(self._h([1]), msgs, "m"), (msgs, "fallback"))

    def test_inline(self):
        seen = {}

        def att(messages, it, shrink_b64=None):
            seen["a"] = (messages, it)
            return ["OUT"], 2, 2048

        mm = NS(model_supports_vision=lambda m: seen.setdefault("m", m) or True, attach_to_messages=att)
        h = self._h(["img"], _req_model_get=lambda: "reqmodel")
        with mock.patch.dict(sys.modules, {"gama_multimodal": mm}):
            out = F("_mm_apply_to_messages")(h, ["msg"])
        self.assertEqual(out, (["OUT"], "inline"))
        self.assertEqual(seen["m"], "reqmodel")  # falls back to req model when no explicit/override
        self.assertTrue(h.logs)

    def test_explicit_model_wins_and_zero_attached(self):
        seen = {}
        mm = NS(model_supports_vision=lambda m: seen.setdefault("m", m) or True,
                attach_to_messages=lambda *a, **k: (["X"], 0, 0))
        h = self._h([1], _model_override_get=lambda: "ov")
        with mock.patch.dict(sys.modules, {"gama_multimodal": mm}):
            out = F("_mm_apply_to_messages")(h, ["m"], model="explicit")
        self.assertEqual(seen["m"], "explicit")
        self.assertEqual(out, (["m"], ""))

    def test_attach_error_logged(self):
        mm = NS(model_supports_vision=lambda m: True, attach_to_messages=_boom)
        h = self._h([1])
        with mock.patch.dict(sys.modules, {"gama_multimodal": mm}):
            self.assertEqual(F("_mm_apply_to_messages")(h, ["m"]), (["m"], ""))
        self.assertTrue(h.logs)

    def test_import_failure(self):
        with mock.patch.dict(sys.modules, {"gama_multimodal": None}):
            self.assertEqual(F("_mm_apply_to_messages")(self._h([1]), ["m"]), (["m"], ""))

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F("_mm_apply_to_messages")(NS(), [])


class TestScopeWriteCheck(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.td, True)
        self.own = os.path.join(self.td, "own.txt")
        self.other = os.path.join(self.td, "other.txt")
        open(self.other, "w").close()
        self.logs = []

    def _h(self, own=None, root="", tools=("fs_write",), paths=None):
        own = set(own if own is not None else {self.own})
        return NS(_SCOPE_WRITE_TOOLS=set(tools), _scope_repo_root=lambda sid: root,
                  _scope_target_paths=lambda a: list(paths if paths is not None else a.get("paths", [])),
                  _scope_task_files=lambda sid: own, log=lambda *a, **k: self.logs.append(a), os=os)

    def test_denied_existing_outside_scope(self):
        r = F("_scope_write_check")(self._h(), "fs_write", {"paths": [self.other]})
        self.assertEqual(r["denied"], "scope")
        self.assertFalse(r["ok"])
        self.assertIn(self.other, r["err"])
        self.assertTrue(self.logs)

    def test_allowed_cases(self):
        f = F("_scope_write_check")
        self.assertIsNone(f(self._h(), "fs_write", {"paths": [self.own]}))  # own file
        self.assertIsNone(f(self._h(), "fs_write", {"paths": [os.path.join(self.td, "new.txt")]}))  # nonexistent
        self.assertIsNone(f(self._h(), "fs_read", {"paths": [self.other]}))  # not write tool
        self.assertIsNone(f(self._h(own=set()), "fs_write", {"paths": [self.other]}))  # no task files

    def test_env_disable(self):
        for v in ("0", "false", "OFF", " no "):
            with mock.patch.dict(os.environ, {"GAMA_WRITE_SCOPE": v}):
                self.assertIsNone(F("_scope_write_check")(self._h(), "fs_write", {"paths": [self.other]}))

    def test_swe_root_allows(self):
        h = self._h(own=set(), root=self.td)
        self.assertIsNone(F("_scope_write_check")(h, "fs_write", {"paths": [self.other]}, sid="swe-1"))
        # outside root still denied
        with tempfile.TemporaryDirectory() as o:
            p = os.path.join(o, "x.txt")
            open(p, "w").close()
            r = F("_scope_write_check")(h, "fs_write", {"paths": [p]}, sid="swebench-2")
            self.assertEqual(r["denied"], "scope")

    def test_internal_error_returns_none(self):
        h = self._h()
        h._scope_task_files = _boom
        self.assertIsNone(F("_scope_write_check")(h, "fs_write", {"paths": [self.other]}))

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F("_scope_write_check")(NS(), "fs_write", {})


class TestMetrics(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.td, True)
        self.calls = []
        mt = NS(snapshot=lambda: {"c": 1}, dump=lambda p: (self.calls.append(("dump", p)), p)[1],
                reset=lambda: self.calls.append(("reset",)))
        p = mock.patch.dict(sys.modules, {"gama_metrics": mt})
        p.start()
        self.addCleanup(p.stop)
        self.h = NS(_data_root=lambda: self.td, os=os)

    def test_snapshot_default(self):
        self.assertEqual(F("_metrics")(self.h, None), {"ok": True, "metrics": {"c": 1}})
        self.assertEqual(F("_metrics")(self.h, {"action": "SNAPSHOT"})["ok"], True)

    def test_dump_default_and_relative(self):
        root = os.path.realpath(os.path.join(self.td, "out"))
        r = F("_metrics")(self.h, {"action": "dump"})
        self.assertEqual(r["path"], os.path.join(root, "metrics.json"))
        r = F("_metrics")(self.h, {"action": "dump", "path": "sub.json"})
        self.assertEqual(r["path"], os.path.join(root, "sub.json"))
        self.assertTrue(os.path.isdir(root))

    def test_dump_path_escape_rejected(self):
        for p in ("../evil.json", "/etc/evil.json"):
            r = F("_metrics")(self.h, {"action": "dump", "path": p})
            self.assertFalse(r["ok"])
            self.assertIn("METRICS_PATH_V1", r["err"])
        self.assertEqual(self.calls, [])

    def test_reset_requires_confirm(self):
        r = F("_metrics")(self.h, {"action": "reset"})
        self.assertFalse(r["ok"])
        self.assertIn("METRICS_RESET_V1", r["err"])
        self.assertEqual(self.calls, [])
        self.assertEqual(F("_metrics")(self.h, {"action": "reset", "confirm": True}), {"ok": True, "reset": True})
        self.assertEqual(self.calls, [("reset",)])

    def test_unknown_action(self):
        r = F("_metrics")(self.h, {"action": "zzz"})
        self.assertFalse(r["ok"])
        self.assertIn("unknown action: zzz", r["err"])

    def test_exception_wrapped(self):
        mt = NS(snapshot=_boom)
        with mock.patch.dict(sys.modules, {"gama_metrics": mt}):
            r = F("_metrics")(self.h, {})
        self.assertEqual(r, {"ok": False, "err": "metrics: boom"})

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F("_metrics")(NS(), {})


class TestHunkApprove(unittest.TestCase):
    def _gh(self, **kw):
        return mock.patch.dict(sys.modules, {"gama_hunks": NS(**kw)})

    def test_preview_ok_and_empty(self):
        with self._gh(preview=lambda p, s: {"ok": True, "hunks": [1]}):
            self.assertTrue(F("_hunk_approve")(NS(), {"op": "preview", "patch": "p"})["ok"])
        with self._gh(preview=lambda p, s: {"ok": True, "hunks": []}):
            r = F("_hunk_approve")(NS(), {"op": "PREVIEW"})
        self.assertFalse(r["ok"])
        self.assertEqual(r["err"], "no parsed hunks")

    def test_select_string_parsing(self):
        seen = {}
        with self._gh(preview=lambda p, s: seen.setdefault("s", s) and {"ok": True, "hunks": [1]}):
            F("_hunk_approve")(NS(), {"op": "preview", "select": "1, 3 x 5"})
        self.assertEqual(seen["s"], [1, 3, 5])

    def test_apply_defaults_and_args(self):
        seen = {}

        def apply(p, s, dry, bk):
            seen["a"] = (p, s, dry, bk)
            return {"ok": True, "applied": [1]}

        with self._gh(apply=apply):
            r = F("_hunk_approve")(NS(), {"patch": "PP", "select": [2], "dry_run": 1})
        self.assertTrue(r["ok"])
        self.assertEqual(seen["a"], ("PP", [2], True, True))

    def test_apply_nothing_applied(self):
        with self._gh(apply=lambda *a: {"ok": True, "applied": []}):
            r = F("_hunk_approve")(NS(), None)
        self.assertFalse(r["ok"])
        self.assertIn("primijenjenih", r["err"])

    def test_permission_error_and_generic(self):
        def perm(*a):
            raise PermissionError("nope")
        with self._gh(apply=perm):
            self.assertEqual(F("_hunk_approve")(NS(), {}), {"ok": False, "status": 403, "error": "nope"})
        with self._gh(apply=_boom):
            self.assertEqual(F("_hunk_approve")(NS(), {}), {"ok": False, "err": "hunk_approve: boom"})


class TestBgSubsNotify(unittest.TestCase):
    def _h(self, put=None, add=None):
        self.put, self.add = [], []
        return NS(_steer_put=put or (lambda s, m: self.put.append((s, m))),
                  _subagent_hist_add=add or (lambda r: self.add.append(r)),
                  time=NS(time=lambda: 123.0))

    def test_success(self):
        h = self._h()
        F("_bg_subs_notify")(h, " p1 ", "b1", {"ok": True, "say": "hello", "sub_sid": "ss", "steps": 3})
        self.assertEqual(self.put, [("p1", "[subagent_bg b1] done ok=true: hello")])
        rec = self.add[0]
        self.assertEqual((rec["sub_sid"], rec["parent_sid"], rec["ok"], rec["ts"], rec["bg_id"]),
                         ("ss", "p1", True, 123.0, "b1"))

    def test_failure_with_error(self):
        h = self._h()
        F("_bg_subs_notify")(h, "p", "b", {"ok": False, "err": "bad"})
        self.assertEqual(self.put[0][1], "[subagent_bg b] failed ok=false: bad")

    def test_status_and_no_detail_and_truncation(self):
        h = self._h()
        F("_bg_subs_notify")(h, "p", "b", {"ok": True, "status": "custom"})
        self.assertEqual(self.put[0][1], "[subagent_bg b] custom ok=true")
        h = self._h()
        F("_bg_subs_notify")(h, "p", "b", {"ok": True, "say": "x" * 5000})
        self.assertEqual(len(self.add[0]["say"]), 1200)

    def test_empty_parent_and_none_result(self):
        h = self._h()
        F("_bg_subs_notify")(h, "  ", "b", {"ok": True})
        F("_bg_subs_notify")(h, None, "b", {"ok": True})
        self.assertEqual((self.put, self.add), ([], []))
        h = self._h()
        F("_bg_subs_notify")(h, "p", None, None)
        self.assertEqual(self.put[0][1], "[subagent_bg ] failed ok=false")

    def test_errors_swallowed(self):
        h = self._h(put=_boom, add=_boom)
        self.assertIsNone(F("_bg_subs_notify")(h, "p", "b", {"ok": True}))
        h = self._h(put=_boom)
        F("_bg_subs_notify")(h, "p", "b", {"ok": True})
        self.assertEqual(len(self.add), 1)  # hist add still attempted after steer failure

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F("_bg_subs_notify")(NS(), "p", "b", {})


class TestSubagentHistAdd(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.td, True)
        self.file = os.path.join(self.td, "sub", "hist.json")
        self.store = {}
        self.h = NS(_SUBAGENT_HIST_FILE=self.file, _SUBAGENT_HIST_LOCK=threading.RLock(),
                    _subagent_hist_load=lambda: self.store, _threading=threading, json=json, os=os)

    def test_writes_record(self):
        F("_subagent_hist_add")(self.h, {"sub_sid": "a", "ts": 1})
        with open(self.file) as f:
            self.assertEqual(json.load(f), {"a": {"sub_sid": "a", "ts": 1}})
        self.assertEqual(oct(os.stat(self.file).st_mode & 0o777), oct(0o600))
        self.assertEqual(os.listdir(os.path.dirname(self.file)), ["hist.json"])

    def test_id_fallback_and_invalid(self):
        F("_subagent_hist_add")(self.h, {"id": "zz"})
        self.assertIn("zz", self.store)
        for bad in (None, "str", [], {}, {"sub_sid": ""}):
            self.store.clear()
            F("_subagent_hist_add")(self.h, bad)
            self.assertEqual(self.store, {})

    def test_prune_to_200(self):
        for i in range(200):
            self.store["k%d" % i] = {"ts": i + 10}
        F("_subagent_hist_add")(self.h, {"sub_sid": "new", "ts": 5})  # oldest ts -> pruned itself
        self.assertEqual(len(self.store), 200)
        self.assertNotIn("new", self.store)
        F("_subagent_hist_add")(self.h, {"sub_sid": "newer", "ts": 99999})
        self.assertNotIn("k0", self.store)
        self.assertIn("newer", self.store)

    def test_load_error_swallowed(self):
        self.h._subagent_hist_load = _boom
        self.assertIsNone(F("_subagent_hist_add")(self.h, {"id": "a"}))

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F("_subagent_hist_add")(NS(), {"id": "a"})


class TestToolPolicy(unittest.TestCase):
    def _h(self, err=None):
        self.loads = []
        return NS(POLICY_FILE="/p.json", _POLICY_ERR={"v": err}, _POLICY_MTIME={"v": 5},
                  _policy_load=lambda force=False: (self.loads.append(force), {"r": 1})[1],
                  _policy_action=lambda t, a: {"action": "allow", "tool": t, "args": a},
                  _tool_canon=lambda t: t.upper())

    def test_list_default_and_aliases(self):
        for a in (None, {}, "junk", {"action": "show"}, {"action": "GET"}):
            r = F("tool_policy")(self._h(), a)
            self.assertEqual((r["ok"], r["action"], r["mtime"], r["policy"]), (True, "list", 5, {"r": 1}))
            self.assertIsNone(r["err"])

    def test_reload(self):
        h = self._h()
        self.assertTrue(F("tool_policy")(h, {"action": "reload"})["ok"])
        self.assertEqual(self.loads, [True])
        r = F("tool_policy")(self._h(err="bad json"), {"action": "reload"})
        self.assertFalse(r["ok"])
        self.assertEqual(r["err"], "bad json")

    def test_check_variants(self):
        f = F("tool_policy")
        r = f(self._h(), {"action": "check", "tool": "run", "args": {"cmd": "ls"}})
        self.assertEqual((r["ok"], r["tool"], r["requested_tool"], r["args"]), (True, "RUN", "run", {"cmd": "ls"}))
        r = f(self._h(), {"action": "test", "cmd": "ls"})
        self.assertEqual((r["tool"], r["args"]), ("RUN", {"cmd": "ls"}))
        r = f(self._h(), {"action": "eval", "query": "select 1"})
        self.assertEqual((r["tool"], r["args"]), ("SQL", {"query": "select 1"}))
        r = f(self._h(), {"action": "check", "name": "x", "args": "notdict"})
        self.assertEqual(r["args"], {})

    def test_check_missing_tool_and_unknown(self):
        r = F("tool_policy")(self._h(), {"action": "check"})
        self.assertFalse(r["ok"])
        r = F("tool_policy")(self._h(), {"action": "Zap"})
        self.assertFalse(r["ok"])
        self.assertIn("unknown policy action 'zap'", r["err"])

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F("tool_policy")(NS())


class TestPonudaHistLoad(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.td, True)
        self.hist_file = os.path.join(self.td, "hist.json")
        self.hist = []
        self.loaded = [False]

    def _h(self):
        return NS(WORKDIR=self.td, _PONUDA_HIST=self.hist, _PONUDA_HIST_LOADED=self.loaded,
                  _PONUDA_HIST_LOCK=threading.Lock(), _ponuda_hist_file=lambda: self.hist_file,
                  _ponuda_hist_key=lambda r: (r["sid"], r.get("num")),
                  _ponuda_hist_slim=lambda sid, r: {"sid": sid, "num": r.get("num"), "items": r["items"]},
                  json=json, os=os)

    def test_loads_both_sources_dedups_and_filters(self):
        with open(self.hist_file, "w") as f:
            json.dump([{"sid": "s1", "num": "1", "items": [1]}, {"sid": "s1", "num": "1", "items": [1]},
                       {"sid": "s2", "num": "2", "items": []}, {"sid": "s3", "items": [1]}, "junk"], f)
        with open(os.path.join(self.td, "_ponuda_last.json"), "w") as f:
            json.dump({"a": {"sid": "s4", "pdf": "x.pdf", "items": [2]}, "b": 5}, f)
        F("_ponuda_hist_load")(self._h())
        self.assertEqual([(r["sid"]) for r in self.hist], ["s1", "s4"])
        self.assertTrue(self.loaded[0])

    def test_only_once(self):
        with open(self.hist_file, "w") as f:
            json.dump([{"sid": "s1", "num": "1", "items": [1]}], f)
        h = self._h()
        F("_ponuda_hist_load")(h)
        F("_ponuda_hist_load")(h)
        self.assertEqual(len(self.hist), 1)

    def test_missing_and_corrupt_files(self):
        with open(self.hist_file, "w") as f:
            f.write("{not json")
        F("_ponuda_hist_load")(self._h())
        self.assertEqual(self.hist, [])
        self.assertTrue(self.loaded[0])

    def test_caps_at_300(self):
        with open(self.hist_file, "w") as f:
            json.dump([{"sid": "s%d" % i, "num": str(i), "items": [1]} for i in range(350)], f)
        F("_ponuda_hist_load")(self._h())
        self.assertEqual(len(self.hist), 300)
        self.assertEqual(self.hist[-1]["sid"], "s349")

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F("_ponuda_hist_load")(NS())


class TestGenDirectBlocked(unittest.TestCase):
    def _h(self, off=False):
        return NS(_ABS_FILE_RE=re.compile(r"/\w+\.\w+"), _GEN_FILE_VERB_RE=re.compile(r"napi[sš]i fajl"),
                  _GEN_TOOL_TAG_RE=re.compile(r"<fs_write>"), _WIN_FILE_RE=re.compile(r"[A-Z]:\\\w+\.\w+"),
                  _fastpath_off=(lambda: off) if not callable(off) else off, _re=re)

    def test_cases(self):
        f = F("_gen_direct_blocked")
        self.assertTrue(f(self._h(off=True), "hello"))
        self.assertTrue(f(self._h(off=True), ""))
        self.assertFalse(f(self._h(), None))
        self.assertFalse(f(self._h(), ""))
        self.assertFalse(f(self._h(), "reci nesto o macki"))
        self.assertTrue(f(self._h(), "use <fs_write> now"))
        self.assertTrue(f(self._h(), "see /tmp/a.txt"))
        self.assertTrue(f(self._h(), r"see C:\dir.exe"))
        self.assertTrue(f(self._h(), "napiši fajl".replace("š", "s")))
        self.assertTrue(f(self._h(), "koliko VRAM ima"))
        self.assertTrue(f(self._h(), "run nvidia-smi"))
        self.assertFalse(f(self._h(), "gpuless"))

    def test_fastpath_off_error_ignored(self):
        self.assertFalse(F("_gen_direct_blocked")(self._h(off=_boom), "plain"))

    def test_regex_error_returns_false(self):
        h = self._h()
        h._GEN_TOOL_TAG_RE = NS(search=_boom)
        self.assertFalse(F("_gen_direct_blocked")(h, "nvidia"))

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F("_gen_direct_blocked")(NS(), "x")


class TestFastWinop(unittest.TestCase):
    def _h(self, ops, results=None):
        self.calls, self.hist, self.emits = [], [], []
        results = list(results or [])

        def hc(mac, cmd, timeout=0):
            self.calls.append((mac, cmd, timeout))
            return results.pop(0) if results else {"ok": True, "out": "fine"}

        return NS(_APP_ALIAS={"calc": "calculator"}, _parse_winops=lambda t: ops,
                  _sess_deque=lambda sid: self.hist, emit_gama=lambda m: self.emits.append(m), fleet_hc=hc)

    def test_none_cases(self):
        f = F("_fast_winop")
        self.assertIsNone(f(self._h([]), "t"))
        self.assertIsNone(f(self._h(None), "t"))
        self.assertIsNone(f(self._h([("open", "a", "m")] * 5), "t"))
        h = self._h([("open", "a", "m")])
        self.assertIsNone(f(h, "t"))
        self.assertEqual(self.calls, [])

    def test_multiple_ops(self):
        h = self._h([("close", "notepad", "m1"), ("open", "calc", "m2")],
                    results=[{"ok": True, "out": "closed"}, {"ok": False}, {"ok": True, "out": "ran"}])
        r = F("_fast_winop")(h, "txt", sid="s")
        self.assertTrue(r["ok"])
        self.assertEqual((r["steps"], r["fastpath"]), (2, "winop"))
        self.assertEqual(self.calls, [("m1", "close notepad", 90), ("m2", "open calc", 90),
                                      ("m2", "run calculator", 90)])
        self.assertIn("- close notepad na m1: OK", r["say"])
        self.assertEqual(r["trajectory"][1]["args"]["cmd"], "run calc")
        self.assertEqual(r["trajectory"][0]["args"]["cmd"], "close notepad")
        self.assertEqual([m["role"] for m in self.hist], ["user", "assistant"])
        self.assertEqual(len(self.emits), 1)

    def test_failed_op_marked(self):
        h = self._h([("close", "a", "m"), ("close", "b", "m")], results=[{"ok": False}, {"ok": True}])
        r = F("_fast_winop")(h, "t")
        self.assertIn("NIJE USPJELO", r["say"])
        self.assertFalse(r["trajectory"][0]["ok"])

    def test_history_error_swallowed(self):
        h = self._h([("close", "a", "m"), ("close", "b", "m")])
        h._sess_deque = _boom
        self.assertTrue(F("_fast_winop")(h, "t")["ok"])

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F("_fast_winop")(NS(), "t")


class TestToolCrew(unittest.TestCase):
    def _pa(self, ask=None):
        d = {"alpha": 1, "beta": 2, "gamma": 3}
        return NS(_load=lambda: d, _score=lambda g, k, v: v,
                  ask=ask or (lambda g, p: {"out": "view of %s" % p}))

    def test_no_goal(self):
        for g in (None, "", "   "):
            self.assertEqual(F("tool_crew")(NS(), g), {"ok": False, "err": "no goal"})

    def test_success_top_n(self):
        with mock.patch.dict(sys.modules, {"gama_persona_ondemand": self._pa()}):
            r = F("tool_crew")(NS(), "plan", n=2)
        self.assertTrue(r["ok"])
        self.assertEqual(r["engine"], "crew")
        self.assertEqual(r["experts"], ["gamma", "beta"])
        self.assertIn("### gamma\nview of gamma", r["out"])
        self.assertNotIn("alpha", r["out"])

    def test_n_boundary_min_one(self):
        with mock.patch.dict(sys.modules, {"gama_persona_ondemand": self._pa()}):
            r = F("tool_crew")(NS(), "plan", n=0)
        self.assertEqual(r["experts"], ["gamma"])

    def test_all_empty_results(self):
        pa = self._pa(ask=lambda g, p: {"out": ""})
        with mock.patch.dict(sys.modules, {"gama_persona_ondemand": pa}):
            self.assertEqual(F("tool_crew")(NS(), "g"), {"ok": False, "err": "crew: no results"})

    def test_ask_error_gives_empty(self):
        pa = self._pa(ask=_boom)
        with mock.patch.dict(sys.modules, {"gama_persona_ondemand": pa}):
            self.assertEqual(F("tool_crew")(NS(), "g")["err"], "crew: no results")

    def test_import_failure_wrapped(self):
        with mock.patch.dict(sys.modules, {"gama_persona_ondemand": None}):
            r = F("tool_crew")(NS(), "g")
        self.assertFalse(r["ok"])
        self.assertTrue(r["err"].startswith("crew: "))


def _words(n):
    return " ".join(["rijec"] * n)


class TestTryFastExplainHttps(unittest.TestCase):
    Q = "Objasni HTTPS i TLS u 180 do 260 rijeci"
    NEED = " tcp certifikat asimetricna simetricna forward secrecy "

    def _h(self, text="", ok=True, off=False, ms=7, llm=None):
        self.prompts = []

        def l(p, max_tokens=0, timeout=0):
            self.prompts.append((p, max_tokens, timeout))
            return {"ok": ok, "text": text, "ms": ms}

        return NS(_fastpath_explicit_off=lambda: off, _nt4_llm=llm or l, _re=re)

    def test_success(self):
        txt = self.NEED + _words(200)
        r = F("try_fast_explain_https")(self._h(txt), self.Q)
        self.assertTrue(r["ok"])
        self.assertEqual((r["engine"], r["fastpath"], r["steps"], r["ms"]), ("fast", "explain", 1, 7))
        self.assertEqual(r["say"], txt.strip())
        self.assertEqual(self.prompts[0][1:], (900, 35.0))
        self.assertIn(self.Q, self.prompts[0][0])

    def test_gates(self):
        f = F("try_fast_explain_https")
        self.assertIsNone(f(self._h(off=True), self.Q))
        for q in ("", None, "https tls 180", "tls 180 260", "https 180 260", "https tls 260"):
            self.assertIsNone(f(self._h(self.NEED + _words(200)), q), q)
        self.assertEqual(self.prompts, [])

    def test_word_boundaries(self):
        f = F("try_fast_explain_https")
        base = len(re.findall(r"[0-9A-Za-zÀ-ž_'’-]+", self.NEED))
        self.assertIsNone(f(self._h(self.NEED + _words(179 - base)), self.Q))
        self.assertIsNotNone(f(self._h(self.NEED + _words(180 - base)), self.Q))
        self.assertIsNotNone(f(self._h(self.NEED + _words(260 - base)), self.Q))
        self.assertIsNone(f(self._h(self.NEED + _words(261 - base)), self.Q))

    def test_missing_concept_and_llm_failure(self):
        f = F("try_fast_explain_https")
        self.assertIsNone(f(self._h("tcp certifikat asimetricna simetricna " + _words(200)), self.Q))
        self.assertIsNone(f(self._h(self.NEED + _words(200), ok=False), self.Q))
        self.assertIsNone(f(self._h(llm=_boom), self.Q))

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F("try_fast_explain_https")(NS(), self.Q)


class TestSessExportMd(unittest.TestCase):
    def _h(self, ex):
        return NS(_export_scrub_deep=lambda s: s.replace("SECRET", "***"), _sess_export=lambda sid: ex,
                  json=json, time=time)

    def test_not_ok_passthrough(self):
        ex = {"ok": False, "err": "nope"}
        self.assertIs(F("_sess_export_md")(self._h(ex), "s"), ex)

    def test_markdown_render(self):
        ex = {"ok": True, "sid": "s1", "meta": {"title": "My\nTitle", "n": 3},
              "session": [{"role": "user", "content": "hi SECRET"}, {"role": "assistant", "content": "yo"},
                          {"role": "tool", "content": {"a": "č"}}, {"role": "weird", "content": None},
                          {"content": "norole"}]}
        r = F("_sess_export_md")(self._h(ex), "s1")
        md = r["markdown"]
        self.assertTrue(r["ok"] and r["format"] == "markdown" and r["sid"] == "s1")
        self.assertTrue(md.startswith("# My Title\n"))
        self.assertIn("- **sid:** `s1`", md)
        self.assertIn("- **messages:** 3", md)
        self.assertIn("## User\n\nhi ***\n", md)
        self.assertIn("## Assistant\n\nyo\n", md)
        self.assertIn('## Tool\n\n{"a": "č"}', md)
        self.assertIn("## Weird", md)
        self.assertIn("## Message", md)
        self.assertTrue(md.endswith("\n") and not md.endswith("\n\n"))
        self.assertRegex(md, r"exported_at:\*\* \d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")

    def test_defaults_and_messages_key(self):
        ex = {"ok": True, "sid": "s", "messages": [{"role": "system", "content": "sys"}]}
        r = F("_sess_export_md")(self._h(ex), "s")
        self.assertTrue(r["markdown"].startswith("# Session\n"))
        self.assertIn("- **messages:** 0", r["markdown"])
        self.assertIn("## System\n\nsys", r["markdown"])
        self.assertEqual(r["meta"], {})

    def test_blank_title(self):
        ex = {"ok": True, "sid": "s", "meta": {"title": "   "}}
        self.assertTrue(F("_sess_export_md")(self._h(ex), "s")["markdown"].startswith("# Session\n"))

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F("_sess_export_md")(NS(), "s")


class TestRepoPy(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.td, True)
        self.work = os.path.join(self.td, "work")
        os.makedirs(self.work)
        self.repo = os.path.join(self.td, "repo")
        os.makedirs(self.repo)
        self.h = NS(WORKDIR=self.work, os=os, sys=NS(executable="/usr/bin/fakepy"))

    def _touch(self, p, content=""):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(content)
        return p

    def test_marker_file(self):
        py = self._touch(os.path.join(self.td, "mypy"))
        self._touch(os.path.join(self.repo, ".gama_py"), py + "\n")
        self.assertEqual(F("_repo_py")(self.h, self.repo), py)

    def test_marker_pointing_to_missing_falls_through(self):
        self._touch(os.path.join(self.repo, ".gama_py"), "/nonexistent/py")
        self.assertEqual(F("_repo_py")(self.h, self.repo), "/usr/bin/fakepy")

    def test_venv_order(self):
        a = self._touch(os.path.join(self.repo, "venv", "bin", "python"))
        b = self._touch(os.path.join(self.repo, ".venv", "bin", "python"))
        self.assertEqual(F("_repo_py")(self.h, self.repo), b)
        os.remove(b)
        self.assertEqual(F("_repo_py")(self.h, self.repo), a)

    def test_ftv_venv_and_fallbacks(self):
        ftv = self._touch(os.path.join(self.work, ".venv_ftv", "bin", "python"))
        self.assertEqual(F("_repo_py")(self.h, self.repo), ftv)
        os.remove(ftv)
        self.assertEqual(F("_repo_py")(self.h, self.repo), "/usr/bin/fakepy")
        self.h.sys = NS(executable="")
        self.assertEqual(F("_repo_py")(self.h, self.repo), "python3")

    def test_none_root(self):
        self.h.sys = NS(executable="")
        cwd = os.getcwd()
        try:
            os.chdir(self.td)
            self.assertEqual(F("_repo_py")(self.h, None), "python3")
        finally:
            os.chdir(cwd)

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F("_repo_py")(NS(), ".")


class TestQuickFileCount(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.td, True)
        for n in ("a", "b", "c"):
            open(os.path.join(self.td, n), "w").close()
        os.makedirs(os.path.join(self.td, "subdir"))

    def _h(self, lang="bs", allow=True):
        return NS(_lang_of_text=lambda t: lang, _re=re, _turn_allows=lambda k, t: allow, os=os)

    def test_bs_and_en(self):
        f = F("_quick_file_count")
        r = f(self._h("bs"), "Koliko fajlova ima u %s?" % self.td)
        self.assertEqual((r["ok"], r["count"], r["fastpath"], r["engine"]), (True, 3, "quick_file_count", "file_io"))
        self.assertEqual(r["say"], "**3** fajlova u `%s`." % self.td)
        self.assertEqual(r["trajectory"][0]["args"]["path"], self.td)
        r = f(self._h("en"), "How many files in %s." % self.td)
        self.assertEqual(r["say"], "**3** files in `%s`." % self.td)

    def test_none_cases(self):
        f = F("_quick_file_count")
        q = "Koliko fajlova ima u %s" % self.td
        self.assertIsNone(f(self._h(allow=False), q))
        self.assertIsNone(f(self._h(), ""))
        self.assertIsNone(f(self._h(), None))
        self.assertIsNone(f(self._h(), "koliko"))  # too short
        self.assertIsNone(f(self._h(), "x" * 201))
        self.assertIsNone(f(self._h(), "koliko fajlova ima ovdje"))  # no path
        self.assertIsNone(f(self._h(), "koliko fajlova ima u /nonexistent_zz_dir"))
        self.assertIsNone(f(self._h(), "koliko fajlova ima u %s i /tmp" % self.td))  # two paths
        self.assertIsNone(f(self._h(), q + " uporedi"))
        self.assertIsNone(f(self._h(), "reci nesto o %s ok" % self.td))  # no count phrase

    def test_length_boundary(self):
        f = F("_quick_file_count")
        q = "broj fajlova %s" % self.td
        pad = " " * 0
        self.assertIsNotNone(f(self._h(), q + pad))
        self.assertIsNone(f(self._h(), "x" * 7))

    def test_errors_return_none(self):
        h = self._h()
        h._turn_allows = _boom
        self.assertIsNone(F("_quick_file_count")(h, "koliko fajlova u %s" % self.td))

    def test_incomplete_harness(self):
        with self.assertRaises(AttributeError):
            F("_quick_file_count")(NS(), "x")


if __name__ == "__main__":
    unittest.main()
