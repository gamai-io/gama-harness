"""Batch 115 (group A): wrappers in gama_harness.py + extracted gama_core package functions.

Only temp dirs / fakes are used: no network, DB, mail or destructive operations.
"""
import importlib
import inspect
import json
import os
import re
import tempfile
import threading
import time
import unittest
from collections import deque
from types import SimpleNamespace as NS
from unittest import mock

# (wrapper name, package module, core alias in gama_harness)
SPECS = [
    ("_export_to", "gama_core.integrations.export_to", "_export_to_core"),
    ("_fastpath_off", "gama_core.runtime.fastpath_off", "_fastpath_off_core"),
    ("_lsp_rename", "gama_core.tools.lsp_rename", "_lsp_rename_core"),
    ("_mcp_mgr", "gama_core.mcp.mcp_mgr", "_mcp_mgr_core"),
    ("_model_health_probe_one", "gama_core.llm.model_health_probe_one", "_model_health_probe_one_core"),
    ("_nt4_session_send", "gama_core.tools.nt4_session_send", "_nt4_session_send_core"),
    ("_nt5_mobile_cmd", "gama_core.tools.nt5_mobile_cmd", "_nt5_mobile_cmd_core"),
    ("_nt_worktree", "gama_core.tools.nt_worktree", "_nt_worktree_core"),
    ("_pending_add_cmd", "gama_core.sessions.pending_add_cmd", "_pending_add_cmd_core"),
    ("_perm_add", "gama_core.security.perm_add", "_perm_add_core"),
    ("_perm_remove", "gama_core.security.perm_remove", "_perm_remove_core"),
    ("_plan_guard_answer", "gama_core.agent.plan_guard_answer", "_plan_guard_answer_core"),
    ("_ponuda_customer_phrases", "gama_core.business.ponuda_customer_phrases", "_ponuda_customer_phrases_core"),
    ("_profile_filter_tools", "gama_core.agent.profile_filter_tools", "_profile_filter_tools_core"),
    ("_queue_set", "gama_core.storage.queue_set", "_queue_set_core"),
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


def _sig(fn):
    return [(p.name, p.default) for p in inspect.signature(fn).parameters.values()]


def H(**kw):
    return NS(**kw)


def _boom(*a, **k):
    raise RuntimeError("boom")


class TestWrapperImportAndSignature(unittest.TestCase):
    def test_core_alias_is_package_function(self):
        hm = harness_mod()
        for name, mod, alias in SPECS:
            with self.subTest(name=name):
                self.assertIs(getattr(hm, alias), pkg_fn(mod, name))

    def test_wrapper_signature_is_package_minus_harness(self):
        hm = harness_mod()
        for name, mod, _ in SPECS:
            with self.subTest(name=name):
                if name == "_plan_guard_answer" and getattr(hm, "_external_profile")():
                    continue  # PUBLIC_LLM_ONLY_V1 replaces this helper under external profile
                pk = _sig(pkg_fn(mod, name))
                self.assertEqual(pk[0][0], "harness")
                self.assertEqual(_sig(getattr(hm, name)), pk[1:])

    def test_known_defaults(self):
        self.assertEqual(_sig(pkg_fn("gama_core.tools.nt5_mobile_cmd", "_nt5_mobile_cmd")),
                         [("harness", EMPTY), ("node", EMPTY), ("cmd", EMPTY), ("timeout", 90)])
        self.assertEqual(_sig(pkg_fn("gama_core.security.perm_add", "_perm_add")),
                         [("harness", EMPTY), ("sid", EMPTY), ("pattern", EMPTY), ("scope", "session")])
        self.assertEqual(_sig(pkg_fn("gama_core.security.perm_remove", "_perm_remove")),
                         [("harness", EMPTY), ("sid", EMPTY), ("pattern", ""), ("scope", "all")])
        self.assertEqual(_sig(pkg_fn("gama_core.agent.profile_filter_tools", "_profile_filter_tools")),
                         [("harness", EMPTY), ("tools", EMPTY), ("text", None), ("profile", None)])
        self.assertEqual(_sig(pkg_fn("gama_core.runtime.fastpath_off", "_fastpath_off")),
                         [("harness", EMPTY)])
        self.assertEqual(_sig(pkg_fn("gama_core.mcp.mcp_mgr", "_mcp_mgr")), [("harness", EMPTY)])

    def test_wrappers_forward_harness_module_and_args(self):
        hm = harness_mod()
        calls = {
            "_export_to": ((("n", "/x"), {}), ("n", "/x"), {}),
            "_fastpath_off": (((), {}), (), {}),
            "_lsp_rename": ((({"a": 1},), {}), ({"a": 1},), {}),
            "_mcp_mgr": (((), {}), (), {}),
            "_model_health_probe_one": ((({"id": "m"},), {}), ({"id": "m"},), {}),
            "_nt4_session_send": ((({"sid": "s"},), {}), ({"sid": "s"},), {}),
            "_nt5_mobile_cmd": ((("tablet", "ls"), {"timeout": 5}), ("tablet", "ls"), {"timeout": 5}),
            "_nt_worktree": ((({"action": "list"},), {}), ({"action": "list"},), {}),
            "_pending_add_cmd": ((("rm x",), {}), ("rm x",), {}),
            "_perm_add": ((("s", "run:ls"), {"scope": "project"}), ("s", "run:ls"), {"scope": "project"}),
            "_perm_remove": ((("s",), {"pattern": "run:ls", "scope": "session"}),
                             ("s",), {"pattern": "run:ls", "scope": "session"}),
            "_plan_guard_answer": ((("napravi plan",), {}), ("napravi plan",), {}),
            "_ponuda_customer_phrases": ((("za ACME",), {}), ("za ACME",), {}),
            "_profile_filter_tools": ((([],), {"text": "t", "profile": "code"}), ([],),
                                      {"text": "t", "profile": "code"}),
            "_queue_set": ((("s", [1]), {}), ("s", [1]), {}),
        }
        for name, mod, alias in SPECS:
            with self.subTest(name=name):
                if name == "_plan_guard_answer" and getattr(hm, "_external_profile")():
                    continue  # replaced by _pub_none under external profile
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
        with mock.patch.object(hm, "_nt5_mobile_cmd_core", return_value=1) as m:
            hm._nt5_mobile_cmd("tablet", "ls")
        self.assertEqual(m.call_args[1], {"timeout": 90})
        with mock.patch.object(hm, "_perm_add_core", return_value=1) as m:
            hm._perm_add("s", "run:ls")
        self.assertEqual(m.call_args[1], {"scope": "session"})
        with mock.patch.object(hm, "_perm_remove_core", return_value=1) as m:
            hm._perm_remove("s")
        self.assertEqual(m.call_args[1], {"pattern": "", "scope": "all"})
        with mock.patch.object(hm, "_profile_filter_tools_core", return_value=1) as m:
            hm._profile_filter_tools([])
        self.assertEqual(m.call_args[1], {"text": None, "profile": None})

    def test_no_try_fast_wrappers_in_group_and_fastpath_forwarded(self):
        """Group A has no try_fast_* wrappers; _fastpath_off itself is forwarded unconditionally."""
        hm = harness_mod()
        self.assertFalse([n for n, _, _ in SPECS if n.startswith("_try_fast_")])
        with mock.patch.object(hm, "_fastpath_off_core", return_value=True) as m:
            self.assertTrue(hm._fastpath_off())
        m.assert_called_once_with(hm)


class TestFastpathOff(unittest.TestCase):
    def _h(self, **kw):
        base = dict(FASTPATH_OFF="FP", _TL_FAST=NS(), _agent_first=lambda: False,
                    _external_profile=lambda: False, _is_code_task=lambda t: False, _re=re, os=os)
        base.update(kw)
        return H(**base)

    def _run(self, h, env=None):
        fn = pkg_fn("gama_core.runtime.fastpath_off", "_fastpath_off")
        with mock.patch.dict(os.environ, env or {}, clear=False):
            return fn(h)

    def test_external_profile_true(self):
        self.assertIs(self._run(self._h(_external_profile=lambda: True)), True)

    def test_external_profile_exception_ignored(self):
        h = self._h(_external_profile=_boom, _TL_FAST=NS(off=False))
        self.assertIs(self._run(h), False)

    def test_tl_off_overrides(self):
        self.assertIs(self._run(self._h(_TL_FAST=NS(off=0))), False)
        self.assertIs(self._run(self._h(_TL_FAST=NS(off="x"))), True)

    def test_agent_first(self):
        h = self._h(_agent_first=lambda: True, _TL_FAST=NS(cur_text="hello"))
        self.assertIs(self._run(h), True)
        h = self._h(_agent_first=lambda: True, _TL_FAST=NS(cur_text="hc danas novo"))
        self.assertEqual(self._run(h), "FP")

    def test_code_task_true(self):
        h = self._h(_is_code_task=lambda t: True, _TL_FAST=NS(cur_text="2+2"))
        self.assertIs(self._run(h), True)

    def test_code_task_error_falls_through(self):
        h = self._h(_is_code_task=_boom, _TL_FAST=NS(cur_text="2+2"))
        self.assertEqual(self._run(h, {"GAMA_STRICT_ROUTER": "1"}), "FP")

    def test_strict_router(self):
        env = {"GAMA_STRICT_ROUTER": "1"}
        self.assertEqual(self._run(self._h(_TL_FAST=NS(cur_text="2 + 3 * 4")), env), "FP")
        self.assertEqual(self._run(self._h(_TL_FAST=NS(cur_text="koliko je 5+5")), env), "FP")
        self.assertEqual(self._run(self._h(_TL_FAST=NS(cur_text="danas")), env), "FP")
        self.assertIs(self._run(self._h(_TL_FAST=NS(cur_text="napisi mi pjesmu o moru")), env), True)
        self.assertIs(self._run(self._h(_TL_FAST=NS(cur_text="")), env), True)

    def test_strict_router_disabled(self):
        h = self._h(_TL_FAST=NS(cur_text="napisi mi pjesmu"))
        self.assertEqual(self._run(h, {"GAMA_STRICT_ROUTER": "0"}), "FP")

    def test_incomplete_harness_eager_attribute_error(self):
        fn = pkg_fn("gama_core.runtime.fastpath_off", "_fastpath_off")
        with self.assertRaises(AttributeError):
            fn(NS())
        h = self._h()
        del h._re
        with self.assertRaises(AttributeError):
            fn(h)


class TestPlanGuardAnswer(unittest.TestCase):
    def _h(self, wanted=True, n=None):
        return H(_PLAN_GENERIC_STEPS=[("G1", "d1"), ("G2", "d2")],
                 _PLAN_IMPORT_STEPS=[("I1", "d")], _PLAN_MIGRATION_STEPS=[("M1", "d")],
                 _PLAN_TRAVEL_STEPS=[("T1", "d")],
                 _folda=lambda s: s, _plan_guard_wanted=lambda t: wanted, _plan_n_wanted=lambda t: n)

    def fn(self, h, t):
        return pkg_fn("gama_core.agent.plan_guard_answer", "_plan_guard_answer")(h, t)

    def test_not_wanted_none(self):
        self.assertIsNone(self.fn(self._h(wanted=False), "x"))

    def test_generic_default_five(self):
        r = self.fn(self._h(), "napravi plan   za  nesto")
        self.assertTrue(r["ok"])
        self.assertEqual(r["steps"], 5)
        self.assertEqual(r["fastpath"], "plan_guard")
        self.assertIn("**Plan — napravi plan za nesto**", r["say"])
        self.assertIn("1. G1 — d1", r["say"])
        self.assertIn("5. Rollback i provjera", r["say"])
        self.assertEqual(r["trajectory"][0]["args"]["n"], 5)

    def test_categories(self):
        self.assertIn("1. M1", self.fn(self._h(n=2), "migracija monolit")["say"])
        self.assertIn("1. T1", self.fn(self._h(n=2), "plan za putovanje")["say"])
        self.assertIn("1. I1", self.fn(self._h(n=2), "uvoz robe iz appdb")["say"])

    def test_explicit_n_truncates_and_rollback_last(self):
        r = self.fn(self._h(n=1), "plan")
        self.assertEqual(r["steps"], 1)
        self.assertIn("1. Rollback i provjera", r["say"])

    def test_existing_rollback_kept(self):
        h = self._h(n=2)
        h._PLAN_GENERIC_STEPS = [("A", "d"), ("B", "napravi rollback")]
        r = self.fn(h, "plan")
        self.assertIn("2. B — napravi rollback", r["say"])
        self.assertNotIn("Rollback i provjera", r["say"])

    def test_goal_truncated(self):
        r = self.fn(self._h(), "x" * 500)
        self.assertEqual(r["trajectory"][0]["args"]["goal"], "x" * 300)

    def test_errors_return_none(self):
        h = self._h()
        h._folda = _boom
        self.assertIsNone(self.fn(h, "plan"))

    def test_missing_attr_eager(self):
        h = self._h()
        del h._PLAN_TRAVEL_STEPS
        with self.assertRaises(AttributeError):
            self.fn(h, "plan")


class TestPonudaCustomerPhrases(unittest.TestCase):
    def _h(self):
        return H(_PONUDA_BRAND_TOK=re.compile(r"^(graco|wagner)$", re.I),
                 _PONUDA_STOP={"ponuda", "za", "napravi"},
                 _folda=lambda s: s,
                 _ponuda_norm=lambda s: s.strip(),
                 _ponuda_strip_brands=lambda s: re.sub(r"\b(graco|wagner)\b", "", s, flags=re.I).strip(),
                 _re=re)

    def fn(self, raw, h=None):
        return pkg_fn("gama_core.business.ponuda_customer_phrases", "_ponuda_customer_phrases")(h or self._h(), raw)

    def test_kupac_segment(self):
        self.assertEqual(self.fn("ponuda kupac: ACME GmbH, 2x pumpa"), ["ACME GmbH"])

    def test_za_segment(self):
        self.assertEqual(self.fn("ponuda za ACME Graco 795 + 2x XHD"), ["ACME  795"])

    def test_short_no_digits(self):
        self.assertEqual(self.fn("Petar"), ["Petar"])

    def test_fallback_words_and_cap(self):
        r = self.fn("napravi ponuda alfa beta gama delta epsilon zeta eta theta 5")
        self.assertEqual(r, ["alfa", "beta", "gama", "delta", "epsilon", "zeta"])

    def test_empty_and_none(self):
        self.assertEqual(self.fn(""), [])
        self.assertEqual(self.fn(None), [])

    def test_dedup_case_insensitive(self):
        h = self._h()
        h._PONUDA_STOP = set()
        self.assertEqual(self.fn("Aaa aaa AAA 1", h), ["Aaa"])

    def test_missing_attr_eager(self):
        h = self._h()
        del h._ponuda_norm
        with self.assertRaises(AttributeError):
            self.fn("x", h)


class TestProfileFilterTools(unittest.TestCase):
    def _h(self, prof="code", machine=False, **kw):
        logs = []
        base = dict(_GENERAL_BLOCK_TOOLS={"sql"}, _profile=lambda: prof,
                    _profile_machine_requested=lambda t: machine,
                    _profile_norm=lambda p: (p or "").lower() or None,
                    _profile_tool_blocked=lambda n: n in ("hc", "fleet"),
                    _tool_canon=lambda n: n, log=lambda m, *a: logs.append(m))
        base.update(kw)
        h = H(**base)
        h.logs = logs
        return h

    @staticmethod
    def T(n):
        return {"function": {"name": n}}

    def fn(self, h, tools, **kw):
        return pkg_fn("gama_core.agent.profile_filter_tools", "_profile_filter_tools")(h, tools, **kw)

    def test_general_drops_business(self):
        h = self._h()
        r = self.fn(h, [self.T("sql"), self.T("run"), "junk"], profile="general")
        self.assertEqual(r, [self.T("run"), "junk"])
        self.assertTrue(any("general profil" in m for m in h.logs))

    def test_code_drops_machine(self):
        h = self._h()
        r = self.fn(h, [self.T("hc"), self.T("run"), self.T("fleet")])
        self.assertEqual(r, [self.T("run")])
        self.assertTrue(any("code profil" in m for m in h.logs))

    def test_code_machine_requested_unchanged(self):
        tools = [self.T("hc"), self.T("run")]
        r = self.fn(self._h(machine=True), tools, text="restart node")
        self.assertEqual(r, tools)
        self.assertIsNot(r, tools)

    def test_other_profile_unchanged_copy(self):
        tools = [self.T("hc")]
        r = self.fn(self._h(prof="business"), tools)
        self.assertEqual(r, tools)
        self.assertIsNot(r, tools)

    def test_none_tools(self):
        self.assertEqual(self.fn(self._h(prof="business"), None), [])
        self.assertEqual(self.fn(self._h(), None), [])

    def test_error_returns_copy(self):
        tools = [self.T("hc")]
        r = self.fn(self._h(_profile_norm=_boom), tools)
        self.assertEqual(r, tools)

    def test_missing_attr_eager(self):
        h = self._h()
        del h._tool_canon
        with self.assertRaises(AttributeError):
            self.fn(h, [])


class TestQueueSet(unittest.TestCase):
    def _h(self, store=None, save=True):
        store = {} if store is None else store
        saved = []

        def _save(d):
            saved.append(dict(d))
            return save
        return H(_QUEUE_LOCK=threading.Lock(), _queue_load_all=lambda: store,
                 _queue_save_all=_save, _secret_scrub=lambda s: s.replace("SECRET", "***"),
                 os=os, time=time), store, saved

    def fn(self, *a):
        return pkg_fn("gama_core.storage.queue_set", "_queue_set")(*a)

    def test_blank_sid_false(self):
        h, _, saved = self._h()
        self.assertFalse(self.fn(h, "  ", [{"text": "a"}]))
        self.assertFalse(self.fn(h, None, [{"text": "a"}]))
        self.assertEqual(saved, [])

    def test_set_and_scrub(self):
        h, store, _ = self._h()
        ok = self.fn(h, "s1", [{"id": "i" * 100, "text": "hi SECRET",
                                "files": [{"filename": "/a/b/c.png", "path": "/p", "is_image": 1,
                                           "mime": "image/png"}, "bad"]},
                               {"text": "  "}, "junk", {"text": "", "files": [{"filename": "f"}]}])
        self.assertTrue(ok)
        q = store["s1"]
        self.assertEqual(len(q), 2)
        self.assertEqual(q[0]["text"], "hi ***")
        self.assertEqual(len(q[0]["id"]), 64)
        self.assertEqual(q[0]["files"], [{"filename": "c.png", "path": "/p", "is_image": True,
                                          "is_audio": False, "mime": "image/png"}])
        self.assertIsInstance(q[0]["ts"], int)

    def test_limits(self):
        h, store, _ = self._h()
        items = [{"text": "t%d" % i, "files": [{"filename": "f%d" % j} for j in range(20)]} for i in range(80)]
        self.fn(h, "s", items)
        self.assertEqual(len(store["s"]), 50)
        self.assertEqual(len(store["s"][0]["files"]), 8)
        self.fn(h, "s", [{"text": "x" * 9000}])
        self.assertEqual(len(store["s"][0]["text"]), 8000)

    def test_empty_items_removes(self):
        h, store, _ = self._h({"s": [1], "o": [2]})
        self.assertTrue(self.fn(h, "s", []))
        self.assertNotIn("s", store)
        self.assertIn("o", store)

    def test_all_invalid_items_sets_empty_list(self):
        h, store, _ = self._h()
        self.fn(h, "s", ["junk", {"text": " "}])
        self.assertEqual(store["s"], [])

    def test_cap_2000_and_save_result(self):
        start = {"k%d" % i: [] for i in range(2000)}
        h, store, _ = self._h(start, save=False)
        self.assertFalse(self.fn(h, "new", [{"text": "a"}]))
        self.assertEqual(len(store), 2000)
        self.assertIn("new", store)
        self.assertNotIn("k0", store)

    def test_missing_attr_eager(self):
        h, _, _ = self._h()
        del h._secret_scrub
        with self.assertRaises(AttributeError):
            self.fn(h, "s", [])


class TestPermAddRemove(unittest.TestCase):
    def _h(self, **kw):
        state = {"data": {}, "writes": []}

        def rd():
            return state["data"]

        def wr(d):
            state["data"] = d
            state["writes"].append(1)
            return True, ""
        base = dict(_PERM_FILE="/tmp/x/perm.json", _PERM_LOCK=threading.RLock(), _PERM_SESS={},
                    _PERM_TOOL_FIELDS={"run", "shell", "fs_write"},
                    _fs_ok=lambda p, create=False: True,
                    _perm_dangerous=lambda t, g: g.startswith("rm -rf /"),
                    _perm_pattern_valid=lambda p: (":" in str(p), "format je tool:glob"),
                    _perm_project=lambda: "proj", _perm_read_fs=rd, _perm_write_fs=wr,
                    log=lambda *a, **k: None, os=os, time=time)
        base.update(kw)
        h = H(**base)
        h.state = state
        return h

    def add(self, *a, **k):
        return pkg_fn("gama_core.security.perm_add", "_perm_add")(*a, **k)

    def rem(self, *a, **k):
        return pkg_fn("gama_core.security.perm_remove", "_perm_remove")(*a, **k)

    def test_add_invalid_pattern(self):
        r = self.add(self._h(), "s", "nocolon")
        self.assertEqual(r, {"ok": False, "err": "format je tool:glob"})

    def test_add_unknown_tool(self):
        r = self.add(self._h(), "s", "zzz:ls")
        self.assertFalse(r["ok"])
        self.assertIn("unknown tool 'zzz'", r["err"])
        self.assertIn("fs_write, run, shell", r["err"])

    def test_add_dangerous_refused(self):
        h = self._h()
        r = self.add(h, "s", "shell:rm -rf /")
        self.assertFalse(r["ok"])
        self.assertIn("katastrofalan", r["err"])
        self.assertEqual(h._PERM_SESS, {})

    def test_add_dangerous_log_error_ignored(self):
        h = self._h(log=_boom)
        self.assertFalse(self.add(h, "s", "shell:rm -rf /")["ok"])

    def test_add_session_default_lowers_tool(self):
        h = self._h()
        r = self.add(h, "sid1", " RUN : ls * ")
        self.assertEqual(r, {"ok": True, "scope": "session", "pattern": "run:ls *", "sid": "sid1"})
        self.assertIn(("sid1", "run", "ls *"), h._PERM_SESS)

    def test_add_scope_garbage_is_session(self):
        r = self.add(self._h(), "s", "run:ls", "weird")
        self.assertEqual(r["scope"], "session")

    def test_add_project(self):
        h = self._h()
        self.add(h, "s", "run:ls")
        r = self.add(h, "s", "run:ls", scope="PROJECT")
        self.assertEqual(r, {"ok": True, "scope": "project", "pattern": "run:ls", "project": "proj"})
        self.assertEqual(h.state["data"]["projects"]["proj"]["patterns"], ["run:ls"])
        self.assertNotIn(("s", "run", "ls"), h._PERM_SESS)
        self.add(h, "s", "run:ls", "project")
        self.assertEqual(h.state["data"]["projects"]["proj"]["patterns"], ["run:ls"])

    def test_add_project_caps_200(self):
        h = self._h()
        h.state["data"] = {"projects": {"proj": {"patterns": ["run:p%d" % i for i in range(200)]}}}
        self.add(h, "s", "run:new", "project")
        lst = h.state["data"]["projects"]["proj"]["patterns"]
        self.assertEqual(len(lst), 200)
        self.assertEqual(lst[-1], "run:new")

    def test_add_project_fs_not_ok(self):
        h = self._h(_fs_ok=lambda p, create=False: False)
        r = self.add(h, "s", "run:ls", "project")
        self.assertFalse(r["ok"])
        self.assertIn("FS_ROOTS", r["err"])

    def test_add_project_write_fail(self):
        h = self._h(_perm_write_fs=lambda d: (False, "disk"))
        self.assertEqual(self.add(h, "s", "run:ls", "project"), {"ok": False, "err": "disk"})

    def test_add_missing_attr_eager(self):
        h = self._h()
        del h._perm_project
        with self.assertRaises(AttributeError):
            self.add(h, "s", "run:ls")

    def test_remove_bad_pattern(self):
        self.assertEqual(self.rem(self._h(), "s", "nocolon"), {"ok": False, "err": "format je tool:glob"})

    def test_remove_session(self):
        h = self._h()
        h._PERM_SESS.update({("s", "run", "ls"): 1, ("s", "run", "pwd"): 1, ("o", "run", "ls"): 1})
        r = self.rem(h, "s", "run:ls", "session")
        self.assertEqual(r["removed"], {"session": 1, "project": 0})
        self.assertEqual(set(h._PERM_SESS), {("s", "run", "pwd"), ("o", "run", "ls")})
        r = self.rem(h, "s", scope="session")
        self.assertEqual(r["removed"]["session"], 1)
        self.assertEqual(set(h._PERM_SESS), {("o", "run", "ls")})

    def test_remove_empty_sid_removes_all_sessions(self):
        h = self._h()
        h._PERM_SESS.update({("s", "run", "ls"): 1, ("o", "run", "ls"): 1})
        self.assertEqual(self.rem(h, "", scope="session")["removed"]["session"], 2)

    def test_remove_project_pattern_and_all(self):
        h = self._h()
        h.state["data"] = {"projects": {"proj": {"patterns": ["run:a", "run:b"], "ts": 1}}}
        r = self.rem(h, "s", "run:a", "project")
        self.assertEqual(r["removed"]["project"], 1)
        self.assertEqual(h.state["data"]["projects"]["proj"]["patterns"], ["run:b"])
        r = self.rem(h, "s", scope="project")
        self.assertEqual(r["removed"]["project"], 1)
        self.assertEqual(h.state["data"]["projects"]["proj"]["patterns"], [])

    def test_remove_nothing_no_write(self):
        h = self._h()
        r = self.rem(h, "s")
        self.assertEqual(r["removed"], {"session": 0, "project": 0})
        self.assertEqual(h.state["writes"], [])
        self.assertEqual((r["pattern"], r["scope"]), ("", "all"))

    def test_remove_write_fail(self):
        h = self._h(_perm_write_fs=lambda d: (False, "ro"))
        h.state["data"] = {"projects": {"proj": {"patterns": ["run:a"]}}}
        self.assertEqual(self.rem(h, "s", "run:a", "project"), {"ok": False, "err": "ro"})

    def test_remove_internal_error_caught(self):
        h = self._h(_perm_read_fs=_boom)
        r = self.rem(h, "s", scope="project")
        self.assertEqual(r, {"ok": False, "err": "boom"})

    def test_remove_missing_attr_eager(self):
        h = self._h()
        del h._perm_project
        with self.assertRaises(AttributeError):
            self.rem(h, "s")


class TestPendingAddCmd(unittest.TestCase):
    def _h(self, **kw):
        ev, push = [], []
        base = dict(_CUR_SID_V=NS(get=lambda: "sid1"), _PENDING_EDITS={}, _PENDING_LOCK=threading.Lock(),
                    _cmd_target=lambda c: "/tmp/t" if ">" in c else "",
                    _push_notify_async=lambda *a, **k: push.append((a, k)),
                    emit_event=ev.append, time=time)
        base.update(kw)
        h = H(**base)
        h.ev, h.push = ev, push
        return h

    def fn(self, h, c):
        return pkg_fn("gama_core.sessions.pending_add_cmd", "_pending_add_cmd")(h, c)

    def test_new_pending(self):
        h = self._h()
        r = self.fn(h, "echo a > /tmp/t")
        self.assertFalse(r["ok"])
        self.assertEqual(r["pending"], "command")
        self.assertTrue(r["id"].startswith("edc_"))
        self.assertIn("NOT executed", r["hint"])
        e = h._PENDING_EDITS[r["id"]]
        self.assertEqual((e["kind"], e["target"], e["sid"], e["label"]), ("cmd", "/tmp/t", "sid1", "shell"))
        self.assertEqual(h.ev[0]["type"], "edit_pending")
        self.assertEqual(h.ev[0]["path"], "shell: echo a > /tmp/t")
        self.assertEqual(h.push[0][1]["tag"], "appr-" + r["id"])
        self.assertEqual(h.push[0][1]["url"], "/ui?sid=sid1")

    def test_same_target_reused(self):
        h = self._h()
        a = self.fn(h, "echo a > /tmp/t")
        b = self.fn(h, "echo b > /tmp/t")
        self.assertEqual(a["id"], b["id"])
        self.assertEqual(len(h._PENDING_EDITS), 1)
        self.assertEqual(h._PENDING_EDITS[a["id"]]["cmd"], "echo b > /tmp/t")

    def test_same_cmd_reused_without_target(self):
        h = self._h()
        a = self.fn(h, "ls")
        b = self.fn(h, "ls")
        self.assertEqual(a["id"], b["id"])
        c = self.fn(h, "pwd")
        self.assertNotEqual(a["id"], c["id"])

    def test_other_sid_not_reused(self):
        h = self._h()
        a = self.fn(h, "ls")
        h._CUR_SID_V = NS(get=lambda: "sid2")
        b = self.fn(h, "ls")
        self.assertNotEqual(a["id"], b["id"])

    def test_none_cmd_and_path_truncated(self):
        h = self._h()
        r = self.fn(h, None)
        self.assertEqual(r["cmd"], "")
        r = self.fn(h, "x" * 300)
        self.assertEqual(len(h._PENDING_EDITS[r["id"]]["path"]), 120)

    def test_emit_and_push_errors_ignored(self):
        h = self._h(emit_event=_boom, _push_notify_async=_boom)
        self.assertEqual(self.fn(h, "ls")["pending"], "command")

    def test_internal_error_dict(self):
        r = self.fn(self._h(_cmd_target=_boom), "ls")
        self.assertEqual(r, {"ok": False, "err": "pending cmd: boom"})

    def test_missing_attr_eager(self):
        h = self._h()
        del h.emit_event
        with self.assertRaises(AttributeError):
            self.fn(h, "ls")


class TestNt4SessionSend(unittest.TestCase):
    def _h(self, tmp, **kw):
        cleared, store, persisted = [], {}, []
        dq = deque()

        def load(p, default):
            return store.get("inbox", default)

        def save(p, d, mode):
            store["inbox"] = d
            return True
        base = dict(_NT4_INBOX=os.path.join(tmp, "inbox.json"), _NT4_LCK={"inbox": threading.Lock()},
                    _clear_gw_cache=lambda: cleared.append(1), _nt4_json_load=load, _nt4_json_save=save,
                    _sess_deque=lambda sid: dq, _sess_persist=lambda: persisted.append(1),
                    _stop_file=lambda sid: os.path.join(tmp, "stop_%s" % sid), os=os, time=time)
        base.update(kw)
        h = H(**base)
        h.cleared, h.store, h.persisted, h.dq = cleared, store, persisted, dq
        return h

    def fn(self, h, a):
        return pkg_fn("gama_core.tools.nt4_session_send", "_nt4_session_send")(h, a)

    def test_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp)
            self.assertEqual(self.fn(h, {}), {"ok": False, "err": "text is required"})
            r = self.fn(h, {"text": "x", "mode": "zzz"})
            self.assertEqual(r["err"], "mode must be queue|append|interrupt")

    def test_queue(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp)
            r = self.fn(h, {"text": "a" * 25000})
            self.assertEqual(r, {"ok": True, "sid": "default", "mode": "queue", "queued": True, "count": 1})
            self.assertEqual(len(h.store["inbox"]["default"][0]["text"]), 20000)
            self.assertEqual(h.cleared, [1])

    def test_queue_caps_100_and_non_dict_inbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp)
            h.store["inbox"] = {"s": [{"text": str(i)} for i in range(100)]}
            r = self.fn(h, {"text": "new", "sid": "s"})
            self.assertEqual(r["count"], 100)
            self.assertEqual(h.store["inbox"]["s"][-1]["text"], "new")
            h.store["inbox"] = ["junk"]
            self.assertEqual(self.fn(h, {"text": "n", "sid": "z"})["count"], 1)

    def test_queue_save_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp, _nt4_json_save=lambda *a: False)
            r = self.fn(h, {"text": "x"})
            self.assertEqual(r, {"ok": False, "err": "cannot write _session_inbox.json"})

    def test_append(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp)
            r = self.fn(h, {"text": "hi", "mode": "APPEND", "sid": "  "})
            self.assertEqual(r, {"ok": True, "sid": "default", "mode": "append", "appended": True, "count": 1})
            self.assertEqual(list(h.dq), [{"role": "user", "content": "hi"}])
            self.assertEqual(h.persisted, [1])

    def test_interrupt_writes_stop_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp)
            r = self.fn(h, {"text": "stop", "mode": "interrupt", "sid": "s9"})
            self.assertTrue(r["interrupted"])
            self.assertEqual(r["stop_file"], "stop_s9")
            with open(os.path.join(tmp, "stop_s9")) as f:
                self.assertTrue(f.read().isdigit())

    def test_sid_truncated(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp)
            self.assertEqual(len(self.fn(h, {"text": "x", "sid": "q" * 200})["sid"]), 80)

    def test_interrupt_io_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp, _stop_file=lambda sid: os.path.join(tmp, "nodir", "f"))
            r = self.fn(h, {"text": "x", "mode": "interrupt"})
            self.assertFalse(r["ok"])
            self.assertTrue(r["err"].startswith("session_send: "))

    def test_missing_attr_eager(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp)
            del h._stop_file
            with self.assertRaises(AttributeError):
                self.fn(h, {"text": "x"})


class FakeSock:
    def __init__(self, chunks, fail_send=False):
        self.chunks = list(chunks)
        self.sent = b""
        self.closed = False
        self.timeouts = []
        self.fail_send = fail_send

    def settimeout(self, t):
        self.timeouts.append(t)

    def sendall(self, b):
        if self.fail_send:
            raise OSError("pipe")
        self.sent += b

    def recv(self, n):
        return self.chunks.pop(0) if self.chunks else b""

    def close(self):
        self.closed = True


class TestNt5MobileCmd(unittest.TestCase):
    def _h(self, **kw):
        base = dict(CONFIG={"hc_tok": "cfgtok"}, _NT5_MOB_HOSTS={"tablet": "10.0.0.5"},
                    _NT5_MOB_PORTS={"tablet": 7101}, _canon_node_name=lambda n: str(n).lower(),
                    _node_ts_ip=lambda n: "", json=json, os=os, time=time)
        base.update(kw)
        return H(**base)

    def fn(self, *a, **k):
        return pkg_fn("gama_core.tools.nt5_mobile_cmd", "_nt5_mobile_cmd")(*a, **k)

    def test_unknown_node(self):
        r = self.fn(self._h(), "nosuch", "ls")
        self.assertEqual(r, {"ok": False, "err": "unknown node: nosuch"})

    def test_default_node_tablet(self):
        s = FakeSock([b'{"ok": true}\n'])
        with mock.patch("socket.create_connection", return_value=s) as cc:
            r = self.fn(self._h(), None, "ls")
        self.assertEqual(cc.call_args[0][0], ("10.0.0.5", 7101))
        self.assertEqual(r["node"], "tablet")
        self.assertTrue(r["ok"])
        self.assertIn("ms", r)
        self.assertTrue(s.closed)

    def test_payload_and_timeout_clamp(self):
        for given, exp in ((1, 10), (50, 50), (999, 120)):
            s = FakeSock([b'{"ok": true}\n'])
            with mock.patch("socket.create_connection", return_value=s):
                self.fn(self._h(), "tablet", "ls", timeout=given)
            self.assertEqual(s.timeouts, [exp])
        pl = json.loads(s.sent.decode().strip())
        self.assertEqual(pl["cmd"], "ls")

    def test_token_env_overrides_config(self):
        s = FakeSock([b'{"ok": true}\n'])
        with mock.patch("socket.create_connection", return_value=s), \
                mock.patch.dict(os.environ, {"GAMA_HC_TOKEN": "envtok"}):
            self.fn(self._h(), "tablet", "x")
        self.assertEqual(json.loads(s.sent)["tok"], "envtok")
        s = FakeSock([b'{"ok": true}\n'])
        env = {k: v for k, v in os.environ.items() if k != "GAMA_HC_TOKEN"}
        with mock.patch("socket.create_connection", return_value=s), mock.patch.dict(os.environ, env, clear=True):
            self.fn(self._h(), "tablet", "x")
        self.assertEqual(json.loads(s.sent)["tok"], "cfgtok")

    def test_ts_ip_preferred(self):
        s = FakeSock([b'{"ok": true}\n'])
        with mock.patch("socket.create_connection", return_value=s) as cc:
            self.fn(self._h(_node_ts_ip=lambda n: "100.1.1.1"), "tablet", "x")
        self.assertEqual(cc.call_args[0][0][0], "100.1.1.1")

    def test_default_port_7100(self):
        s = FakeSock([b'{"ok": true}\n'])
        h = self._h(_NT5_MOB_PORTS={})
        with mock.patch("socket.create_connection", return_value=s) as cc:
            self.fn(h, "tablet", "x")
        self.assertEqual(cc.call_args[0][0][1], 7100)

    def test_chunked_response(self):
        s = FakeSock([b'{"ok": tr', b'ue, "v": 1}\nrest'])
        with mock.patch("socket.create_connection", return_value=s):
            r = self.fn(self._h(), "tablet", "x")
        self.assertEqual(r["v"], 1)

    def test_connect_error(self):
        with mock.patch("socket.create_connection", side_effect=OSError("refused")):
            r = self.fn(self._h(), "tablet", "x")
        self.assertFalse(r["ok"])
        self.assertIn("veza 10.0.0.5:7101: refused", r["err"])
        self.assertEqual(r["node"], "tablet")

    def test_send_error_closes_socket(self):
        s = FakeSock([], fail_send=True)
        with mock.patch("socket.create_connection", return_value=s):
            r = self.fn(self._h(), "tablet", "x")
        self.assertFalse(r["ok"])
        self.assertTrue(s.closed)

    def test_invalid_responses(self):
        for chunk in (b"notjson\n", b"[1,2]\n", b""):
            s = FakeSock([chunk] if chunk else [])
            with mock.patch("socket.create_connection", return_value=s):
                r = self.fn(self._h(), "tablet", "x")
            self.assertEqual(r["err"], "invalid response tablet")
            self.assertIn("ms", r)

    def test_missing_attr_eager(self):
        h = self._h()
        del h._node_ts_ip
        with self.assertRaises(AttributeError):
            self.fn(h, "tablet", "x")


class TestNtWorktree(unittest.TestCase):
    def _h(self, repos, **kw):
        runs = []

        def run(cmd, cwd, t):
            runs.append((cmd, cwd, t))
            return {"ok": True, "out": ""}
        base = dict(_GAMA_REPOS_DIR=repos, _nt_in_roots=lambda p, create=False: p,
                    _nt_out_dir=lambda: None, _nt_run=run, _re=re, os=os)
        base.update(kw)
        h = H(**base)
        h.runs = runs
        return h

    def fn(self, h, a):
        return pkg_fn("gama_core.tools.nt_worktree", "_nt_worktree")(h, a)

    def _repo(self, tmp, git=True):
        p = os.path.join(tmp, "workspace")
        os.makedirs(p)
        if git:
            os.makedirs(os.path.join(p, ".git"))
        return p

    def test_bad_action(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = self.fn(self._h(tmp), {"action": "nuke"})
            self.assertEqual(r["err"], "action must be create|list|remove")

    def test_repo_not_allowed_or_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = self.fn(self._h(tmp), {})
            self.assertEqual(r["code"], 403)
            self._repo(tmp)
            h = self._h(tmp, _nt_in_roots=lambda p, create=False: None)
            self.assertEqual(self.fn(h, {})["code"], 403)

    def test_not_git_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._repo(tmp, git=False)
            r = self.fn(self._h(tmp), {})
            self.assertTrue(r["err"].startswith("not a git repo"))

    def test_list_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._repo(tmp)
            h = self._h(tmp)
            r = self.fn(h, {})
            self.assertTrue(r["ok"])
            self.assertEqual(h.runs[0], (["git", "-C", repo, "worktree", "list"], repo, 40))

    def test_absolute_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._repo(tmp)
            h = self._h("/nonexistent")
            self.fn(h, {"repo": repo, "action": "LIST"})
            self.assertEqual(h.runs[0][1], repo)

    def test_create(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._repo(tmp)
            wt = "/tmp/wt-batch115-nonexistent-xyz"
            h = self._h(tmp, _nt_in_roots=lambda p, create=False: (wt if create else p))
            r = self.fn(h, {"action": "create", "name": "x"})
            self.assertEqual(r["worktree"], wt)
            self.assertEqual(r["branch"], "wt-x")
            self.assertEqual(h.runs[0][0], ["git", "-C", repo, "worktree", "add", wt, "-b", "wt-x"])

    def test_create_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._repo(tmp)
            h = self._h(tmp, _nt_in_roots=lambda p, create=False: (tmp if create else p))
            r = self.fn(h, {"action": "create", "name": "x"})
            self.assertTrue(r["err"].startswith("worktree already exists"))
            self.assertEqual(h.runs, [])

    def test_bad_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._repo(tmp)
            for n in ("", "a/b", "a b", "x" * 61, "../x"):
                r = self.fn(self._h(tmp), {"action": "create", "name": n})
                self.assertEqual(r["err"], "name must be [A-Za-z0-9._-]{1,60}", n)

    def test_name_falls_back_to_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._repo(tmp)
            h = self._h(tmp)
            r = self.fn(h, {"action": "remove", "path": "foo"})
            self.assertEqual(r["worktree"], "/tmp/wt-foo")
            self.assertEqual(h.runs[0][0], ["git", "-C", repo, "worktree", "remove", "--force", "/tmp/wt-foo"])

    def test_remove_absolute(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._repo(tmp)
            h = self._h(tmp)
            r = self.fn(h, {"action": "remove", "name": "/tmp/wt-abs"})
            self.assertEqual(r["worktree"], "/tmp/wt-abs")
            self.assertEqual(h.runs[0][0][-2:], ["--force", "/tmp/wt-abs"])

    def test_remove_absolute_disallowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._repo(tmp)
            h = self._h(tmp, _nt_in_roots=lambda p, create=False: p if p == repo else None)
            r = self.fn(h, {"action": "remove", "name": "/etc"})
            self.assertEqual(r["code"], 403)
            self.assertEqual(h.runs, [])

    def test_missing_attr_eager(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp)
            del h._nt_run
            with self.assertRaises(AttributeError):
                self.fn(h, {})


class TestLspRename(unittest.TestCase):
    def _h(self, tmp, res=None, err=None, mgr=True, no_limit=False, root_err=None):
        calls = []
        M = NS(rename="RENAME", language_of=lambda p: "python")
        target = os.path.join(tmp, "a.py")

        def lsp_call(fn, to, *a):
            calls.append((fn, to, a))
            return res, err
        h = H(_lsp_call=lsp_call, _lsp_mgr=lambda: M if mgr else None,
              _lsp_rn_root=lambda f: (target, root_err), _no_limit=lambda: no_limit, os=os, time=time)
        h.calls = calls
        return h

    def fn(self, h, a):
        return pkg_fn("gama_core.tools.lsp_rename", "_lsp_rename")(h, a)

    def _mk(self, tmp):
        p = os.path.join(tmp, "a.py")
        with open(p, "w") as f:
            f.write("x=1\n")
        return p

    def test_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp)
            self.assertEqual(self.fn(h, None)["err"], "file je obavezan")
            self.assertEqual(self.fn(h, {"file": "a"})["err"], "new_name je obavezan")
            self.assertEqual(self.fn(h, {"file": "a", "new_name": "b"})["err"], "line/col moraju biti brojevi")
            self.assertEqual(self.fn(h, {"file": "a", "new_name": "b", "line": "x", "col": 1})["err"],
                             "line/col moraju biti brojevi")

    def test_apply_gated(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp)
            r = self.fn(h, {"file": "a", "new_name": "b", "line": 1, "col": 0, "apply": True})
            self.assertTrue(r["gated"])
            self.assertEqual(r["mode"], "apply")
            self.assertEqual(h.calls, [])

    def test_root_error_and_missing_file_and_no_mgr(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = {"file": "a", "new_name": "b", "line": 1, "col": 0}
            self.assertEqual(self.fn(self._h(tmp, root_err="outside"), a)["err"], "outside")
            self.assertTrue(self.fn(self._h(tmp), a)["err"].startswith("file does not exist"))
            self._mk(tmp)
            self.assertEqual(self.fn(self._h(tmp, mgr=False), a)["err"], "gama_lsp_manager is not available")

    def test_lsp_error_and_unexpected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._mk(tmp)
            a = {"file": "a", "new_name": "b", "line": 1, "col": 0}
            r = self.fn(self._h(tmp, err="timeout"), a)
            self.assertEqual((r["err"], r["mode"], r["file"]), ("lsp_rename: timeout", "dry-run", p))
            self.assertEqual(self.fn(self._h(tmp, res="nope"), a)["err"], "unexpected response")

    def test_dry_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._mk(tmp)
            res = {"changes": [{"file": p, "edits": [{"line": 1, "col": 0, "old": "x", "new": "y"}]}],
                   "error": "warn", "write": {"files": []}, "applied": True}
            h = self._h(tmp, res=res)
            r = self.fn(h, {"file": "a", "new_name": " b ", "line": "1", "col": "0"})
            self.assertEqual(r["mode"], "dry-run")
            self.assertIs(r["applied"], False)
            self.assertNotIn("write", r)
            self.assertEqual(r["err"], "warn")
            self.assertNotIn("error", r)
            self.assertEqual(r["edit_count"], 1)
            self.assertEqual(r["lang"], "python")
            self.assertEqual(r["diff"], ["%s:1:0  'x' -> 'y'" % p])
            self.assertEqual(h.calls[0], ("RENAME", 20, (p, 1, 0, "b", False, 18)))
            self.assertIsInstance(r["ms"], int)

    def test_apply_with_confirm_and_backups(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = self._mk(tmp)
            res = {"changes": [{"file": p, "edits": [{"line": 1, "col": 0, "old": "x", "new": "y"}]}, "junk"],
                   "applied": True,
                   "write": {"files": [{"file": p, "applied": True, "backup": p + ".bak"},
                                       {"file": "z", "applied": False, "backup": "q"}, "junk"]}}
            h = self._h(tmp, res=res)
            r = self.fn(h, {"file": "a", "new_name": "b", "line": 1, "col": 0, "apply": 1, "confirm": 1})
            self.assertIs(r["applied"], True)
            self.assertEqual(r["mode"], "apply")
            self.assertEqual(r["backups"], [{"file": p, "backup": p + ".bak"}])
            self.assertTrue(h.calls[0][2][4])

    def test_apply_no_limit_bypasses_confirm(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._mk(tmp)
            h = self._h(tmp, res={"changes": []}, no_limit=True)
            r = self.fn(h, {"file": "a", "new_name": "b", "line": 1, "col": 0, "apply": True})
            self.assertNotIn("gated", r)
            self.assertIs(r["applied"], False)  # no changes -> not applied

    def test_missing_attr_eager(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp)
            del h._no_limit
            with self.assertRaises(AttributeError):
                self.fn(h, {})


class TestModelHealthProbeOne(unittest.TestCase):
    def _h(self, prov=None, allowed=True, get=None):
        cache = []
        h = H(_model_health_cache_set=lambda *a: cache.append(a),
              _model_health_probe_allowed=lambda n, p: allowed,
              _model_health_provider=lambda n, m: prov,
              requests=NS(get=get or (lambda *a, **k: NS(status_code=200))), time=time)
        h.cache = cache
        return h

    def fn(self, h, i):
        return pkg_fn("gama_core.llm.model_health_probe_one", "_model_health_probe_one")(h, i)

    def test_missing_fields_none(self):
        h = self._h({"base": "http://x"})
        for it in (None, {}, {"id": "m"}, {"provider": "p"}):
            self.assertIsNone(self.fn(h, it))
        self.assertEqual(h.cache, [])

    def test_no_provider_or_base_or_not_allowed(self):
        it = {"id": "m", "provider": "p"}
        self.assertIsNone(self.fn(self._h(None), it))
        self.assertIsNone(self.fn(self._h({"key": "k"}), it))
        self.assertIsNone(self.fn(self._h({"base": "http://x"}, allowed=False), it))

    def test_ok_with_auth_header(self):
        seen = {}

        def get(url, headers=None, timeout=None):
            seen.update(url=url, headers=headers, timeout=timeout)
            return NS(status_code=204)
        h = self._h({"base": "http://x/v1", "key": "K"}, get=get)
        self.assertEqual(self.fn(h, {"id": "m", "provider": "p"}), "m")
        self.assertEqual(seen, {"url": "http://x/v1/models", "headers": {"Authorization": "Bearer K"}, "timeout": 5})
        self.assertEqual(h.cache[0][:2], ("m", "ok"))
        self.assertIsInstance(h.cache[0][2], int)

    def test_no_key_no_auth_header(self):
        seen = {}

        def get(url, headers=None, timeout=None):
            seen["h"] = headers
            return NS(status_code=200)
        h = self._h({"base": "b"}, get=get)
        self.fn(h, {"id": "m", "provider": "p"})
        self.assertEqual(seen["h"], {})

    def test_http_error(self):
        h = self._h({"base": "b"}, get=lambda *a, **k: NS(status_code=500))
        self.assertEqual(self.fn(h, {"id": "m", "provider": "p"}), "m")
        self.assertEqual(h.cache[0][:2], ("m", "error"))
        self.assertEqual(h.cache[0][3], "HTTP 500")

    def test_boundary_codes(self):
        for code, st in ((199, "error"), (200, "ok"), (299, "ok"), (300, "error"), (None, "error")):
            h = self._h({"base": "b"}, get=lambda *a, _c=code, **k: NS(status_code=_c))
            self.fn(h, {"id": "m", "provider": "p"})
            self.assertEqual(h.cache[0][1], st, code)

    def test_exception_recorded_truncated(self):
        def get(*a, **k):
            raise RuntimeError("e" * 300)
        h = self._h({"base": "b"}, get=get)
        self.assertEqual(self.fn(h, {"id": "m", "provider": "p"}), "m")
        self.assertEqual(h.cache[0][1], "error")
        self.assertEqual(len(h.cache[0][3]), 160)

    def test_missing_attr_eager(self):
        h = self._h()
        del h.requests
        with self.assertRaises(AttributeError):
            self.fn(h, {})


class TestMcpMgr(unittest.TestCase):
    MOD = (
        "class MCPManager:\n"
        "    def __init__(self):\n        self.started = False\n"
        "    def start(self, blocking=True):\n        self.started = blocking\n"
        "    def status(self):\n        return dict(ok=1)\n")

    def _h(self, tmp, **kw):
        logs = []
        base = dict(WORKDIR=tmp, _MCPM=[None], _MCPM_LOCK=threading.Lock(), _MCPM_SENTINEL=object(),
                    _MCP_FLEETS=[0], _external_profile=lambda: False,
                    _nt4_mcp_apply_disabled=lambda m: None, json=json,
                    log=lambda *a, **k: logs.append(a), os=os, threading=threading)
        base.update(kw)
        h = H(**base)
        h.logs = logs
        return h

    def fn(self, h):
        return pkg_fn("gama_core.mcp.mcp_mgr", "_mcp_mgr")(h)

    def _write_mod(self, tmp, body=None):
        with open(os.path.join(tmp, "gama_mcp_stdio.py"), "w") as f:
            f.write(body or self.MOD)

    def test_cached_manager_returned(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp)
            m = object()
            h._MCPM[0] = m
            self.assertIs(self.fn(h), m)

    def test_sentinel_returned_without_loading(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp)
            h._MCPM[0] = h._MCPM_SENTINEL
            self.assertIs(self.fn(h), h._MCPM_SENTINEL)
            self.assertEqual(h._MCP_FLEETS, [0])

    def test_load_failure_sets_false(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp)  # no module file
            self.assertIs(self.fn(h), False)
            self.assertIs(h._MCPM[0], False)
            self.assertTrue(any(a[1:] == ("error",) for a in h.logs))

    def test_load_blocking_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write_mod(tmp)
            applied = []
            h = self._h(tmp, _nt4_mcp_apply_disabled=applied.append)
            with mock.patch.dict(os.environ, {"GAMA_MCP_BLOCKING": "1"}):
                m = self.fn(h)
            self.assertTrue(m.started)
            self.assertIs(h._MCPM[0], m)
            self.assertEqual(h._MCP_FLEETS, [1])
            self.assertEqual(applied, [m])
            msgs = [a[0] for a in h.logs]
            self.assertTrue(any("MCP_FLEET_COUNTER_V1: fleet #1" in s for s in msgs))
            self.assertTrue(any("GAMACODE_ALL_MCP_V1" in s for s in msgs))
            self.assertIs(self.fn(h), m)
            self.assertEqual(h._MCP_FLEETS, [1])

    def test_external_profile_skips_fleet_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write_mod(tmp)
            h = self._h(tmp, _external_profile=lambda: True)
            with mock.patch.dict(os.environ, {"GAMA_MCP_BLOCKING": "1"}):
                self.fn(h)
            self.assertFalse(any("FLEET_COUNTER" in a[0] for a in h.logs))

    def test_background_thread_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write_mod(tmp)
            h = self._h(tmp)
            ran = []

            def Thread(target, daemon):
                return NS(start=lambda: (target(), ran.append(daemon)))
            h.threading = NS(Thread=Thread, Lock=threading.Lock)
            with mock.patch.dict(os.environ, {"GAMA_MCP_BLOCKING": "0"}):
                m = self.fn(h)
            self.assertEqual(ran, [True])
            self.assertTrue(m.started)

    def test_bg_start_error_logged(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._write_mod(tmp, "class MCPManager:\n    def start(self, blocking=True):\n        raise RuntimeError('x')\n")
            h = self._h(tmp)
            with mock.patch.dict(os.environ, {"GAMA_MCP_BLOCKING": "true"}):
                m = self.fn(h)
            self.assertIsNotNone(m)
            self.assertTrue(any("mcp bg start greska" in a[0] for a in h.logs))

    def test_missing_attr_eager(self):
        with tempfile.TemporaryDirectory() as tmp:
            h = self._h(tmp)
            del h._MCP_FLEETS
            with self.assertRaises(AttributeError):
                self.fn(h)


class TestExportTo(unittest.TestCase):
    def _h(self, **kw):
        cmds = []

        def hc(node, cmd, timeout=0):
            cmds.append((node, cmd, timeout))
            return {"ok": True, "out": "FILE_OK"}
        base = dict(CONFIG={"token": "tok"}, _re=re, _smb_put_desktop=lambda n, l, name: {"ok": False},
                    fleet_hc=hc, os=os)
        base.update(kw)
        h = H(**base)
        h.cmds = cmds
        return h

    def fn(self, h, n, l):
        return pkg_fn("gama_core.integrations.export_to", "_export_to")(h, n, l)

    def test_linux_success_sanitizes_name(self):
        h = self._h()
        r = self.fn(h, "localnode", "/tmp/my file (1).pdf")
        self.assertTrue(r["ok"])
        self.assertEqual(r["engine"], "export")
        self.assertIn("my_file__1_.pdf", r["say"])
        self.assertEqual(len(h.cmds), 2)
        self.assertIn("curl -s -H 'X-Token: tok'", h.cmds[0][1])
        self.assertIn("path=/tmp/my%20file%20%281%29.pdf", h.cmds[0][1])
        self.assertEqual(h.cmds[0][2], 60)
        self.assertEqual(h.cmds[1][2], 30)
        self.assertEqual(r["trajectory"][0]["tool"], "hc:localnode")

    def test_empty_name_fajl(self):
        r = self.fn(self._h(), "localnode", "/tmp/")
        self.assertIn("fajl", r["say"])

    def test_windows_smb_success(self):
        h = self._h(_smb_put_desktop=lambda n, l, name: {"ok": True, "size": 42})
        r = self.fn(h, "workstation", "/tmp/a.txt")
        self.assertTrue(r["ok"])
        self.assertIn("SMB", r["say"])
        self.assertIn("42 B", r["say"])
        self.assertEqual(r["files"], ["/tmp/a.txt"])
        self.assertEqual(r["trajectory"][0]["args"]["via"], "smb")
        self.assertEqual(h.cmds, [])

    def test_windows_smb_fail_falls_back_powershell(self):
        h = self._h()
        r = self.fn(h, "nodeb", "/tmp/a.txt")
        self.assertTrue(r["ok"])
        self.assertIn("Invoke-WebRequest", h.cmds[0][1])
        self.assertIn("X-Token'='tok'", h.cmds[0][1])
        self.assertIn("Test-Path", h.cmds[1][1])

    def test_nested_results_ok(self):
        def hc(node, cmd, timeout=0):
            return {"out": "FILE_OK"} if "test -f" in cmd else {"results": {node: {"ok": True}}}
        r = self.fn(self._h(fleet_hc=hc), "other", "/tmp/a")
        self.assertTrue(r["ok"])

    def test_verify_missing(self):
        calls = []

        def hc(node, cmd, timeout=0):
            calls.append(cmd)
            return {"ok": True} if len(calls) == 1 else {"out": "FILE_MISSING"}
        r = self.fn(self._h(fleet_hc=hc), "localnode", "/tmp/a")
        self.assertFalse(r["ok"])
        self.assertIn("file not confirmed at destination", r["say"])

    def test_verify_exception_keeps_ok(self):
        n = []

        def hc(node, cmd, timeout=0):
            n.append(1)
            if len(n) == 2:
                raise RuntimeError("x")
            return {"ok": True}
        self.assertTrue(self.fn(self._h(fleet_hc=hc), "localnode", "/tmp/a")["ok"])

    def test_transfer_fail_and_exception(self):
        r = self.fn(self._h(fleet_hc=lambda *a, **k: {"ok": False, "err": "nope"}), "localnode", "/tmp/a")
        self.assertFalse(r["ok"])
        self.assertEqual(r["say"], "Export nije uspio @localnode: nope")
        r = self.fn(self._h(fleet_hc=_boom), "localnode", "/tmp/a")
        self.assertFalse(r["ok"])
        self.assertIn("boom", r["say"])

    def test_missing_attr_eager(self):
        h = self._h()
        del h._smb_put_desktop
        with self.assertRaises(AttributeError):
            self.fn(h, "localnode", "/tmp/a")


if __name__ == "__main__":
    unittest.main()
