"""Batch 114 (group A): wrappers in gama_harness.py + extracted gama_core package functions.

Only temp dirs / fakes are used: no network, DB, mail or destructive operations.
"""
import base64
import fnmatch
import importlib
import inspect
import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from collections import deque
from types import SimpleNamespace as NS
from unittest import mock

SPECS = [
    ("_bg_start", "gama_core.runtime.bg_start", "_bg_start_core"),
    ("_chat_shell_write_blocked", "gama_core.security.chat_shell_write_blocked", "_chat_shell_write_blocked_core"),
    ("_early_zapamti_capture", "gama_core.memory.early_zapamti_capture", "_early_zapamti_capture_core"),
    ("_effective_providers", "gama_core.llm.effective_providers", "_effective_providers_core"),
    ("_external_slash_dispatch", "gama_core.sessions.external_slash_dispatch", "_external_slash_dispatch_core"),
    ("_followup_inject", "gama_core.sessions.followup_inject", "_followup_inject_core"),
    ("_hist_on_stop", "gama_core.sessions.hist_on_stop", "_hist_on_stop_core"),
    ("_hist_user_begin", "gama_core.sessions.hist_user_begin", "_hist_user_begin_core"),
    ("_hybrid_fallback", "gama_core.llm.hybrid_fallback", "_hybrid_fallback_core"),
    ("_intent_allows", "gama_core.agent.intent_allows", "_intent_allows_core"),
    ("_intent_filter_tools", "gama_core.agent.intent_filter_tools", "_intent_filter_tools_core"),
    ("_local_shot_file", "gama_core.integrations.local_shot_file", "_local_shot_file_core"),
    ("_loop_guard_check", "gama_core.runtime.loop_guard_check", "_loop_guard_check_core"),
    ("_lsp_hover", "gama_core.tools.lsp_hover", "_lsp_hover_core"),
    ("_managed_action", "gama_core.security.managed_action", "_managed_action_core"),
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
                pk = _sig(pkg_fn(mod, name))
                self.assertEqual(pk[0][0], "harness")
                self.assertEqual(_sig(getattr(hm, name)), pk[1:])

    def test_known_defaults(self):
        self.assertEqual(_sig(pkg_fn("gama_core.runtime.bg_start", "_bg_start")),
                         [("harness", EMPTY), ("text", EMPTY), ("sid", EMPTY),
                          ("profile", ""), ("token", ""), ("model", None)])
        self.assertEqual(_sig(pkg_fn("gama_core.llm.hybrid_fallback", "_hybrid_fallback"))[3:],
                         [("why", ""), ("read_only", False), ("out", None)])
        self.assertEqual(_sig(pkg_fn("gama_core.agent.intent_allows", "_intent_allows"))[2:],
                         [("text", None), ("sid", None)])
        self.assertEqual(_sig(pkg_fn("gama_core.agent.intent_filter_tools", "_intent_filter_tools"))[2:],
                         [("sid", None)])
        self.assertEqual(_sig(pkg_fn("gama_core.integrations.local_shot_file", "_local_shot_file"))[1:],
                         [("w", 1280), ("h", 720)])
        self.assertEqual(_sig(pkg_fn("gama_core.sessions.hist_user_begin", "_hist_user_begin"))[3:],
                         [("attachments", None)])
        self.assertEqual(_sig(pkg_fn("gama_core.security.managed_action", "_managed_action"))[2:],
                         [("args", None)])

    def test_wrappers_forward_harness_module_and_args(self):
        hm = harness_mod()
        calls = {
            "_bg_start": ((("t", "s"), {"profile": "p", "token": "k", "model": "m"}),
                          ("t", "s"), {"profile": "p", "token": "k", "model": "m"}),
            "_chat_shell_write_blocked": ((("ls",), {}), ("ls",), {}),
            "_early_zapamti_capture": ((("t", "s"), {}), ("t", "s"), {}),
            "_effective_providers": ((([1],), {}), ([1],), {}),
            "_external_slash_dispatch": ((("s", "/x"), {}), ("s", "/x"), {}),
            "_followup_inject": ((("s", "t"), {}), ("s", "t"), {}),
            "_hist_on_stop": ((("s", "t", "say"), {}), ("s", "t", "say"), {}),
            "_hist_user_begin": ((("s", "u"), {"attachments": [1]}), ("s", "u"), {"attachments": [1]}),
            "_hybrid_fallback": ((("t", "s"), {"why": "w", "read_only": True, "out": {}}),
                                 ("t", "s"), {"why": "w", "read_only": True, "out": {}}),
            "_intent_allows": ((("g",), {"text": "x", "sid": "s"}), ("g",), {"text": "x", "sid": "s"}),
            "_intent_filter_tools": ((([],), {"sid": "s"}), ([],), {"sid": "s"}),
            "_local_shot_file": (((), {"w": 10, "h": 20}), (), {"w": 10, "h": 20}),
            "_loop_guard_check": ((("n", {}), {}), ("n", {}), {}),
            "_lsp_hover": ((({},), {}), ({},), {}),
            "_managed_action": ((("t",), {"args": {"a": 1}}), ("t",), {"args": {"a": 1}}),
        }
        for name, mod, alias in SPECS:
            with self.subTest(name=name):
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
        with mock.patch.object(hm, "_bg_start_core", return_value=1) as m:
            hm._bg_start("t", "s")
        self.assertEqual(m.call_args[1], {"profile": "", "token": "", "model": None})
        with mock.patch.object(hm, "_hybrid_fallback_core", return_value=1) as m:
            hm._hybrid_fallback("t", "s")
        self.assertEqual(m.call_args[1], {"why": "", "read_only": False, "out": None})
        with mock.patch.object(hm, "_local_shot_file_core", return_value=1) as m:
            hm._local_shot_file()
        self.assertEqual(m.call_args[1], {"w": 1280, "h": 720})
        with mock.patch.object(hm, "_managed_action_core", return_value=1) as m:
            hm._managed_action("t")
        self.assertEqual(m.call_args[1], {"args": None})


class TestEagerAttributeErrors(unittest.TestCase):
    """Attributes read outside try must raise AttributeError on an incomplete harness."""

    def test_empty_harness_raises(self):
        cases = [
            ("gama_core.runtime.bg_start", "_bg_start", ("t", "s")),
            ("gama_core.security.chat_shell_write_blocked", "_chat_shell_write_blocked", ("ls",)),
            ("gama_core.memory.early_zapamti_capture", "_early_zapamti_capture", ("t", "s")),
            ("gama_core.llm.effective_providers", "_effective_providers", ([],)),
            ("gama_core.sessions.external_slash_dispatch", "_external_slash_dispatch", ("s", "/x")),
            ("gama_core.sessions.followup_inject", "_followup_inject", ("s", "t")),
            ("gama_core.sessions.hist_on_stop", "_hist_on_stop", ("s", "t", "x")),
            ("gama_core.sessions.hist_user_begin", "_hist_user_begin", ("s", "u")),
            ("gama_core.llm.hybrid_fallback", "_hybrid_fallback", ("t", "s")),
            ("gama_core.agent.intent_allows", "_intent_allows", ("g",)),
            ("gama_core.agent.intent_filter_tools", "_intent_filter_tools", ([],)),
            ("gama_core.integrations.local_shot_file", "_local_shot_file", ()),
            ("gama_core.runtime.loop_guard_check", "_loop_guard_check", ("n", {})),
            ("gama_core.tools.lsp_hover", "_lsp_hover", ({},)),
            ("gama_core.security.managed_action", "_managed_action", ("t",)),
        ]
        for mod, name, a in cases:
            with self.subTest(name=name):
                with self.assertRaises(AttributeError):
                    pkg_fn(mod, name)(NS(), *a)


class TestBgStart(unittest.TestCase):
    def _h(self, run_agent, owner=False, jobs=None):
        prof = []
        done = threading.Event()
        events = []

        def emit(e):
            events.append(e)
            done.set()
        h = H(_BG_JOBS=jobs if jobs is not None else {}, _BG_LOCK=threading.RLock(),
              _CUR_TOKEN_V=NS(set=lambda v: None), _llm_ctx_set=lambda *a: None,
              _owner_token_ok=lambda t: owner, _push_notify_async=lambda *a, **k: None,
              _set_cur_sid=lambda s: None, _set_profile=prof.append, emit_event=emit,
              run_agent=run_agent, threading=threading, time=time)
        return h, done, events, prof

    def test_success(self):
        h, done, events, prof = self._h(lambda t, sid=None, model=None: {"ok": True, "say": "hi"})
        jid = pkg_fn("gama_core.runtime.bg_start", "_bg_start")(h, "t", "sid1", profile="p")
        self.assertEqual(len(jid), 12)
        self.assertTrue(done.wait(5))
        time.sleep(0.05)
        self.assertEqual(h._BG_JOBS[jid]["state"], "done")
        self.assertEqual(h._BG_JOBS[jid]["result"]["say"], "hi")
        self.assertEqual(events[0]["type"], "bg_done")
        self.assertTrue(events[0]["ok"])
        self.assertEqual(prof[0], "p")

    def test_owner_gets_full_profile(self):
        h, done, _, prof = self._h(lambda t, sid=None, model=None: {"ok": True}, owner=True)
        pkg_fn("gama_core.runtime.bg_start", "_bg_start")(h, "t", "s")
        self.assertTrue(done.wait(5))
        self.assertEqual(prof[-1], "full")

    def test_error_state(self):
        def boom(t, sid=None, model=None):
            raise RuntimeError("x" * 300)
        h, _, _, _ = self._h(boom)
        jid = pkg_fn("gama_core.runtime.bg_start", "_bg_start")(h, "t", "s")
        for _ in range(100):
            if h._BG_JOBS[jid]["state"] != "running":
                break
            time.sleep(0.02)
        self.assertEqual(h._BG_JOBS[jid]["state"], "error")
        self.assertEqual(len(h._BG_JOBS[jid]["err"]), 200)

    def test_prune_over_100(self):
        jobs = {"j%d" % i: {"state": "done", "ts": i} for i in range(101)}
        h, done, _, _ = self._h(lambda t, sid=None, model=None: {}, jobs=jobs)
        pkg_fn("gama_core.runtime.bg_start", "_bg_start")(h, "t", "s")
        self.assertLess(len(jobs), 101)
        self.assertNotIn("j0", jobs)
        done.wait(5)

    def test_none_sid(self):
        h, done, _, _ = self._h(lambda t, sid=None, model=None: {})
        jid = pkg_fn("gama_core.runtime.bg_start", "_bg_start")(h, "t", None)
        self.assertEqual(h._BG_JOBS[jid]["sid"], "")
        done.wait(5)


class TestChatShellWriteBlocked(unittest.TestCase):
    def _h(self, **o):
        d = dict(_CUR_SID_V=NS(get=lambda: "s1"), _EFFECTIVE_TEXT=[""], _cur_user=lambda: "",
                 _exec_plan_fresh=lambda: False, _intent_allows=lambda *a, **k: False,
                 _no_limit=lambda: False, _product_desktop=lambda: False, _re=re,
                 _shell_cmd_writes=lambda c: True, _superadmin=lambda s: False,
                 _unwrap_bwrap_cmd=lambda c: c, log=lambda *a, **k: None)
        d.update(o)
        return H(**d)

    @staticmethod
    def f(*a):
        return pkg_fn("gama_core.security.chat_shell_write_blocked", "_chat_shell_write_blocked")(*a)

    def test_blocked_readonly(self):
        r = self.f(self._h(_cur_user=lambda: "sta je ovo"), "echo a > f")
        self.assertTrue(r["blocked"])
        self.assertEqual(r["gated"], "chat_no_file")

    def test_desktop_and_superadmin_and_nolimit(self):
        self.assertFalse(self.f(self._h(_product_desktop=lambda: True), "echo a > f")["blocked"])
        self.assertFalse(self.f(self._h(_no_limit=lambda: True), "echo a > f")["blocked"])
        self.assertFalse(self.f(self._h(_superadmin=lambda s: True), "echo a > f")["blocked"])

    def test_non_writing_cmd(self):
        self.assertEqual(self.f(self._h(_shell_cmd_writes=lambda c: False), "ls"), {"blocked": False})

    def test_swe_sid(self):
        h = self._h(_CUR_SID_V=NS(get=lambda: "swe-1"))
        self.assertFalse(self.f(h, "echo a > f")["blocked"])

    def test_explicit_write_intent_allows(self):
        h = self._h(_cur_user=lambda: "napravi fajl a.txt")
        self.assertFalse(self.f(h, "echo a > f")["blocked"])

    def test_strong_no_overrides_allow(self):
        h = self._h(_cur_user=lambda: "napravi nesto ali do not write", _intent_allows=lambda *a, **k: True)
        self.assertTrue(self.f(h, "echo a > f")["blocked"])

    def test_exec_plan_fresh_unblocks(self):
        h = self._h(_cur_user=lambda: "x", _exec_plan_fresh=lambda: True)
        self.assertFalse(self.f(h, "echo a > f")["blocked"])

    def test_effective_text_used(self):
        h = self._h(_cur_user=lambda: "x", _EFFECTIVE_TEXT=["please create it"])
        self.assertFalse(self.f(h, "echo a > f")["blocked"])

    def test_intent_error_treated_allowed(self):
        h = self._h(_cur_user=lambda: "x", _intent_allows=_boom)
        self.assertFalse(self.f(h, "echo a > f")["blocked"])

    def test_exception_in_body_not_blocked(self):
        h = self._h(_product_desktop=_boom)
        self.assertEqual(self.f(h, "c"), {"blocked": False})


class TestEarlyZapamti(unittest.TestCase):
    def _h(self, **o):
        store = {"sid": [], "glob": []}
        d = dict(_CUR_TOKEN_V=NS(get=lambda: "tok"), _PUBMEM=None, _cwd_effective=lambda: "/tmp",
                 _external_profile=lambda: False,
                 _global_fact_add=lambda f: store["glob"].append(f),
                 _global_fact_get=lambda: store["glob"],
                 _is_owner_token=lambda t: False, _owner_active=lambda: False, _re=re,
                 _sid_fact_add=lambda s, f: store["sid"].append((s, f)),
                 _sid_fact_get=lambda s: [x[1] for x in store["sid"]], os=os)
        d.update(o)
        return H(**d), store

    @staticmethod
    def f(*a):
        return pkg_fn("gama_core.memory.early_zapamti_capture", "_early_zapamti_capture")(*a)

    def test_session_fact_and_clause_cut(self):
        h, st = self._h()
        self.f(h, "zapamti: moja adresa je Ulica 5, i onda mi reci koliko je 10% od 500", "s")
        self.assertEqual(st["sid"], [("s", "moja adresa je Ulica 5")])
        self.assertEqual(st["glob"], [])

    def test_owner_global(self):
        h, st = self._h(_owner_active=lambda: True)
        self.f(h, "zapamti boja je plava", "s")
        self.assertEqual(st["glob"], ["boja je plava"])

    def test_owner_session_only(self):
        h, st = self._h(_owner_active=lambda: True)
        self.f(h, "zapamti boja je plava u ovoj sesiji", "s")
        self.assertEqual(st["glob"], [])
        self.assertEqual(len(st["sid"]), 1)

    def test_no_match_no_sid_short(self):
        h, st = self._h()
        self.f(h, "hello", "s")
        self.f(h, "zapamti xy", "s")
        self.f(h, "zapamti abcdef", "")
        self.assertEqual(st["sid"], [])

    def test_dedup(self):
        h, st = self._h()
        self.f(h, "zapamti abcdef", "s")
        self.f(h, "zapamti abcdef", "s")
        self.assertEqual(len(st["sid"]), 1)

    def test_max_len_480(self):
        h, st = self._h()
        self.f(h, "zapamti " + "a" * 600, "s")
        self.assertEqual(len(st["sid"][0][1]), 480)

    def test_external_profile_uses_pubmem(self):
        calls = []
        pm = NS(process_user_text=lambda t, **k: calls.append((t, k)))
        h, st = self._h(_external_profile=lambda: True, _PUBMEM=pm)
        self.f(h, "zapamti abcdef", "s")
        self.assertEqual(calls, [("zapamti abcdef", {"sid": "s", "project": "/tmp"})])
        self.assertEqual(st["sid"], [])

    def test_external_profile_no_pubmem(self):
        h, st = self._h(_external_profile=lambda: True)
        self.assertIsNone(self.f(h, "zapamti abcdef", "s"))


class TestEffectiveProviders(unittest.TestCase):
    @staticmethod
    def f(*a):
        return pkg_fn("gama_core.llm.effective_providers", "_effective_providers")(*a)

    def _h(self, dead, plist):
        pn = {}
        return H(_PAY_NEED=pn, _prov_dead_remaining=lambda p, now=None: dead.get(p, 0),
                 _provider_list=lambda kind: plist, log=lambda *a, **k: None, os=os, time=time), pn

    def test_alive_returns_same(self):
        provs = ["a"]
        h, _ = self._h({}, [])
        self.assertIs(self.f(h, provs), provs)

    def test_all_dead_alt(self):
        provs = ["a", "b"]
        plist = [{"name": "deepseek"}, {"name": "deepseek-pro-x"}, {"name": "zzz"}]
        h, pn = self._h({"a": 5, "b": 5}, plist)
        with mock.patch.dict(os.environ, {"GAMA_PAYFALLBACK": "deepseek-pro,deepseek"}):
            r = self.f(h, provs)
        self.assertEqual([p["name"] for p in r], ["deepseek-pro-x", "deepseek"])
        self.assertIn("ts", pn)

    def test_all_dead_no_alt(self):
        provs = ["a"]
        h, pn = self._h({"a": 5}, [{"name": "zzz"}])
        self.assertIs(self.f(h, provs), provs)
        self.assertEqual(pn, {})

    def test_empty_and_none(self):
        h, _ = self._h({}, [{"name": "deepseek"}])
        self.assertEqual(self.f(h, [])[0]["name"], "deepseek")
        self.assertEqual(self.f(h, None)[0]["name"], "deepseek")

    def test_exception_returns_input(self):
        h, _ = self._h({}, [])
        h._prov_dead_remaining = _boom
        provs = ["a"]
        self.assertIs(self.f(h, provs), provs)


class TestExternalSlashDispatch(unittest.TestCase):
    @staticmethod
    def f(*a):
        return pkg_fn("gama_core.sessions.external_slash_dispatch", "_external_slash_dispatch")(*a)

    def _h(self):
        n = lambda *a, **k: None
        return H(MCP_TOOLS={}, SESSIONS={}, TOOLS={}, _AGENT_TYPES=[], _BOOT_TS=time.time(),
                 _SLASH_NAMES={"help"}, _ct_tool_changes=n, _hist_tokens=n, _nt_test_run=n,
                 _opencode_cli=n, _profile=lambda: "full", _rewind_apply=n, _sess_compact=n,
                 _sess_deque=lambda s: deque(), _session_cost_24h=lambda s: 0.0, _session_rename=n,
                 _slash_init_impl=n, _slash_mcp_names=n, _slash_memory_impl=n, _slash_model_get=n,
                 _slash_model_set=n, list_models=n, os=os, time=time)

    def test_non_slash(self):
        h = self._h()
        for t in ("hello", "", None, "/", "  x"):
            self.assertIsNone(self.f(h, "s", t))

    def test_path_like_and_builtin_skipped(self):
        h = self._h()
        self.assertIsNone(self.f(h, "s", "/tmp/a/b.csv"))
        self.assertIsNone(self.f(h, "s", "/help"))
        self.assertIsNone(self.f(h, "s", "/compact"))
        self.assertIsNone(self.f(h, "s", "/clear now"))
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(self.f(h, "s", d))

    def test_no_gama_slash_module(self):
        h = self._h()
        with mock.patch.dict(sys.modules, {"gama_slash": None}):
            self.assertIsNone(self.f(h, "s", "/foo"))

    def test_dispatch_with_fake_module(self):
        h = self._h()
        seen = {}

        def handle(s, ctx):
            seen["ctx"] = ctx
            return {"ok": True, "say": s}
        with mock.patch.dict(sys.modules, {"gama_slash": NS(handle=handle)}):
            r = self.f(h, "sid9", "/foo bar")
        self.assertEqual(r, {"ok": True, "say": "/foo bar"})
        ctx = seen["ctx"]
        self.assertEqual(ctx["sid"], "sid9")
        self.assertEqual(ctx["permissions"](), {"ok": True, "profile": "full"})
        self.assertEqual(ctx["sessions"](), {"ok": True, "count": 0})
        self.assertEqual(ctx["stop"]("x")["say"], "stop")
        self.assertEqual(ctx["stats"]()["sessions"], 0)

    def test_handler_exception_returns_none(self):
        h = self._h()
        with mock.patch.dict(sys.modules, {"gama_slash": NS(handle=_boom)}):
            self.assertIsNone(self.f(h, "s", "/foo"))


class TestFollowupInject(unittest.TestCase):
    @staticmethod
    def f(*a):
        return pkg_fn("gama_core.sessions.followup_inject", "_followup_inject")(*a)

    def _h(self, sd=None, sf=None):
        logs = []
        return H(_SESS_DIR=sd or {}, _SESS_FILES=sf or {}, _re=re, log=lambda *a, **k: logs.append(a), os=os), logs

    def test_long_text_unchanged(self):
        h, _ = self._h({"s": "/x"})
        t = "word " * 30
        self.assertEqual(self.f(h, "s", t), t)

    def test_absolute_path_unchanged(self):
        h, _ = self._h({"s": "/x"})
        self.assertEqual(self.f(h, "s", "edit /a/b.py"), "edit /a/b.py")

    def test_no_keyword_unchanged(self):
        h, _ = self._h({"s": "/x"})
        self.assertEqual(self.f(h, "s", "hvala"), "hvala")

    def test_no_dir_unchanged(self):
        h, _ = self._h()
        self.assertEqual(self.f(h, "s", "obrisi to"), "obrisi to")

    def test_injects_dir_and_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.py")
            open(p, "w").close()
            h, logs = self._h({"s": d}, {"s": [p]})
            r = self.f(h, "s", "obrisi to")
            self.assertIn("AKTIVNI DIR (iz prethodne poruke): %s" % d, r)
            self.assertIn("AKTIVNI FAJL (iz prethodne poruke): %s" % p, r)
            self.assertTrue(r.endswith("\nobrisi to"))
            self.assertTrue(logs)

    def test_relative_name_match(self):
        with tempfile.TemporaryDirectory() as d:
            p1, p2 = os.path.join(d, "a.py"), os.path.join(d, "b.py")
            for p in (p1, p2):
                open(p, "w").close()
            h, _ = self._h({}, {"default": [p1, p2]})
            r = self.f(h, None, "vidi a.py")
            self.assertIn("AKTIVNI FAJL (iz prethodne poruke): %s" % p1, r)
            self.assertIn("AKTIVNI DIR (iz prethodne poruke): %s" % d, r)

    def test_nonexistent_file_no_pick(self):
        h, _ = self._h({"s": "/nowhere"}, {"s": ["/nowhere/q.py"]})
        r = self.f(h, "s", "obrisi")
        self.assertNotIn("AKTIVNI FAJL", r)
        self.assertIn("AKTIVNI DIR", r)

    def test_error_returns_text(self):
        h, _ = self._h()
        h._SESS_DIR = None
        self.assertEqual(self.f(h, "s", "obrisi"), "obrisi")


class TestHistOnStop(unittest.TestCase):
    @staticmethod
    def f(*a):
        return pkg_fn("gama_core.sessions.hist_on_stop", "_hist_on_stop")(*a)

    def _h(self, d=None, live=None, notes="", reason=""):
        d = d if d is not None else deque()
        return H(HIST_MSG_MAX=100, HIST_REASON_MAX=10, _HIST_STOP_LOCK=threading.RLock(),
                 _live_get=lambda s: live, _sess_deque=lambda s: d,
                 _turn_reason_get=lambda s: reason, _work_notes_get=lambda s: notes), d

    def test_appends_user_and_assistant(self):
        h, d = self._h()
        self.f(h, "s", "hello", "partial answer")
        self.assertEqual(list(d)[0], {"role": "user", "content": "hello"})
        self.assertEqual(list(d)[1]["content"], "partial answer\n\n[ZAUSTAVLJENO od korisnika]")

    def test_default_say(self):
        h, d = self._h()
        self.f(h, "s", "hello", "")
        self.assertEqual(list(d)[-1]["content"], "[ZAUSTAVLJENO od korisnika] Zaustavljeno.")

    def test_live_partial_kept(self):
        h, d = self._h(live={"partial": "so far"})
        self.f(h, "s", "q", None)
        self.assertIn("so far", list(d)[-1]["content"])

    def test_idempotent(self):
        h, d = self._h()
        self.f(h, "s", "hello", "x")
        n = len(d)
        self.f(h, "s", "hello", "x")
        self.assertEqual(len(d), n)

    def test_no_duplicate_user(self):
        d = deque([{"role": "user", "content": "Hello"}])
        h, _ = self._h(d)
        self.f(h, "s", " hello ", "x")
        self.assertEqual(sum(1 for m in d if m["role"] == "user"), 1)

    def test_notes_reasoning_and_truncation(self):
        h, d = self._h(notes="N", reason="r" * 50)
        self.f(h, "s", "q", "y" * 500)
        m = list(d)[-1]
        self.assertEqual(m["notes"], "N")
        self.assertEqual(len(m["reasoning"]), 10)
        self.assertLessEqual(len(m["content"]), 100)

    def test_swallow_errors(self):
        h, _ = self._h()
        h._sess_deque = _boom
        self.assertIsNone(self.f(h, "s", "q", "x"))


class TestHistUserBegin(unittest.TestCase):
    @staticmethod
    def f(*a, **k):
        return pkg_fn("gama_core.sessions.hist_user_begin", "_hist_user_begin")(*a, **k)

    def _h(self, d=None):
        d = d if d is not None else deque()
        touched, persisted = [], []
        return H(HIST_MSG_MAX=20, SESSIONS_LOCK=threading.RLock(), _hist_sig=lambda c: str(c).strip().lower(),
                 _secret_scrub=lambda s: s.replace("SECRET", "***"), _sess_deque=lambda s: d,
                 _sess_meta_touch=lambda s, **k: touched.append((s, k)),
                 _sess_persist=lambda: persisted.append(1), time=time), d, touched, persisted

    def test_appends_and_persists(self):
        h, d, t, p = self._h()
        self.f(h, "s", " hi SECRET ")
        self.assertEqual(list(d), [{"role": "user", "content": "hi ***"}])
        self.assertEqual(t[0][1]["n"], 1)
        self.assertEqual(p, [1])

    def test_empty_sid_empty_text_clear(self):
        h, d, t, p = self._h()
        self.f(h, "", "hi")
        self.f(h, "s", "   ")
        self.f(h, "s", "/clear all")
        self.f(h, "s", None)
        self.assertEqual(len(d), 0)
        self.assertEqual(p, [])

    def test_truncate(self):
        h, d, _, _ = self._h()
        self.f(h, "s", "x" * 100)
        self.assertEqual(len(d[0]["content"]), 20)

    def test_attachments(self):
        h, d, _, _ = self._h()
        atts = [{"filename": "a.png", "path": "/p", "is_image": 1, "mime": "image/png"},
                {"nofilename": 1}, "junk"] + [{"filename": "f%d" % i} for i in range(10)]
        self.f(h, "s", "hi", attachments=atts)
        a = d[0]["attachments"]
        self.assertEqual(a[0], {"filename": "a.png", "path": "/p", "is_image": True, "is_audio": False,
                                "mime": "image/png"})
        self.assertEqual(len(a), 6)  # first 8 entries, minus the 2 invalid ones

    def test_duplicate_last_updates_attachments_only(self):
        d = deque([{"role": "user", "content": "hi"}])
        h, d, t, p = self._h(d)
        self.f(h, "s", "HI", attachments=[{"filename": "z"}])
        self.assertEqual(len(d), 1)
        self.assertEqual(d[0]["attachments"][0]["filename"], "z")
        self.assertEqual(p, [])

    def test_persist_error_swallowed(self):
        h, d, _, _ = self._h()
        h._sess_persist = _boom
        self.f(h, "s", "hi")
        self.assertEqual(len(d), 1)


class TestHybridFallback(unittest.TestCase):
    @staticmethod
    def f(*a, **k):
        return pkg_fn("gama_core.llm.hybrid_fallback", "_hybrid_fallback")(*a, **k)

    def _h(self, toolset=False, esc=(True, ""), oc=None):
        asked = []
        return H(_ESC_SPENT={}, _esc_begin=lambda out, t: esc, _esc_finish=lambda *a: None,
                 _esc_req_id=lambda: "r", _oc_ask=lambda *a, **k: asked.append(a) or oc,
                 _toolset_current=lambda: toolset, log=lambda *a, **k: None, os=os), asked

    def test_always_none_and_no_delegation(self):
        h, asked = self._h(oc={"say": "x"})
        self.assertIsNone(self.f(h, "t", "s", why="w", read_only=True))
        self.assertEqual(asked, [])

    def test_toolset_skip(self):
        h, _ = self._h(toolset=True)
        self.assertIsNone(self.f(h, "t", "s"))

    def test_cap_skip(self):
        h, _ = self._h(esc=(False, "cap"))
        self.assertIsNone(self.f(h, "t", "s"))

    def test_esc_begin_raises(self):
        h, _ = self._h()
        h._esc_begin = _boom
        self.assertIsNone(self.f(h, "t", "s"))


class TestIntentAllows(unittest.TestCase):
    @staticmethod
    def f(*a, **k):
        return pkg_fn("gama_core.agent.intent_allows", "_intent_allows")(*a, **k)

    def _h(self, plan=None, get=None, **o):
        d = dict(_code_like=lambda t: "def" in t, _cur_sid_any=lambda: "cs",
                 _intent_get=lambda sid: get, _intent_plan=lambda text=None, sid=None: plan,
                 _no_limit=lambda: False, _product_desktop=lambda: False, _superadmin=lambda s: False)
        d.update(o)
        return H(**d)

    def test_no_plan_allows(self):
        self.assertTrue(self.f(self._h(), "write_force"))

    def test_plan_gates(self):
        h = self._h(plan={"allowed_gates": ["a"]})
        self.assertTrue(self.f(h, "a"))
        self.assertFalse(self.f(h, "b"))

    def test_falls_back_to_intent_get(self):
        h = self._h(get={"allowed_gates": ["x"]})
        self.assertTrue(self.f(h, "x"))
        self.assertFalse(self.f(h, "y"))

    def test_superadmin(self):
        h = self._h(_superadmin=lambda s: True)
        self.assertTrue(self.f(h, "write_force"))
        h = self._h(_superadmin=lambda s: True, plan={"allowed_gates": [], "k": 1})
        self.assertFalse(self.f(h, "write_force"))

    def test_no_limit(self):
        h = self._h(_no_limit=lambda: True, plan={"allowed_gates": ["q"]})
        self.assertTrue(self.f(h, "q"))
        self.assertFalse(self.f(h, "z"))

    def test_desktop_write_force(self):
        h = self._h(_product_desktop=lambda: True)
        self.assertTrue(self.f(h, "write_force"))
        h = self._h(_product_desktop=lambda: True, plan={"allowed_gates": [], "k": 1})
        self.assertFalse(self.f(h, "write_force"))

    def test_desktop_code_work(self):
        h = self._h(_product_desktop=lambda: True, plan={"kind": "code_fix"})
        self.assertTrue(self.f(h, "code_work"))
        h = self._h(_product_desktop=lambda: True, plan={"kind": "chat"})
        self.assertFalse(self.f(h, "code_work", text="hello"))
        self.assertTrue(self.f(h, "code_work", text="def f"))
        h = self._h(_product_desktop=lambda: True, plan={"needs_repo": True})
        self.assertTrue(self.f(h, "code_work"))

    def test_cur_sid_any_fallback(self):
        seen = []
        h = self._h(_intent_get=lambda s: seen.append(s) or None)
        self.assertTrue(self.f(h, "g", sid="s1"))
        self.assertEqual(seen, ["s1", "cs"])

    def test_error_allows(self):
        h = self._h(_intent_plan=_boom)
        self.assertTrue(self.f(h, "g"))


class TestIntentFilterTools(unittest.TestCase):
    @staticmethod
    def f(*a, **k):
        return pkg_fn("gama_core.agent.intent_filter_tools", "_intent_filter_tools")(*a, **k)

    TOOLS = [{"function": {"name": "read"}}, {"function": {"name": "memory_write"}},
             {"function": {"name": "fs_write"}}, {"function": {"name": "run"}}]

    def _h(self, **o):
        d = dict(_cur_user=lambda: "", _external_profile=lambda: False, _harbor_bridge_active=lambda s: False,
                 _intent_allow_write=lambda sid=None: False, _intent_get=lambda sid: None,
                 _no_limit=lambda: False, _superadmin=lambda s: False)
        d.update(o)
        return H(**d)

    def test_external_profile_copy(self):
        t = self.TOOLS
        r = self.f(self._h(_external_profile=lambda: True), t)
        self.assertEqual(r, t)
        self.assertIsNot(r, t)
        self.assertEqual(self.f(self._h(_external_profile=lambda: True), None), [])

    def test_passthrough_cases(self):
        t = self.TOOLS
        for o in ({"_harbor_bridge_active": lambda s: True}, {"_no_limit": lambda: True},
                  {"_superadmin": lambda s: True}, {"_intent_allow_write": lambda sid=None: True}):
            self.assertIs(self.f(self._h(**o), t), t)

    def test_filters_write_tools(self):
        import gama_turnplan as TP
        r = self.f(self._h(), self.TOOLS)
        names = [x["function"]["name"] for x in r]
        for n in names:
            self.assertNotIn(n, TP.WRITE_TOOLS)
        self.assertIn("read", names)

    def test_no_write_brain_removes_memory_write(self):
        import gama_turnplan as TP
        txt = "bez pisanja"
        if not TP.forbids_writes(txt):
            self.skipTest("forbids_writes does not match sample text")
        r = self.f(self._h(_cur_user=lambda: txt), self.TOOLS)
        self.assertNotIn("memory_write", [x["function"]["name"] for x in r])

    def test_empty_tools(self):
        self.assertEqual(self.f(self._h(), None), [])

    def test_error_returns_tools(self):
        t = self.TOOLS
        self.assertIs(self.f(self._h(_harbor_bridge_active=_boom), t), t)


class TestLocalShotFile(unittest.TestCase):
    @staticmethod
    def f(*a, **k):
        return pkg_fn("gama_core.integrations.local_shot_file", "_local_shot_file")(*a, **k)

    def test_returns_string_no_raise(self):
        with tempfile.TemporaryDirectory() as d:
            png = base64.b64encode(b"\x89PNG-not-real").decode()
            calls = []
            def hc(cmd, timeout=0):
                calls.append((cmd, timeout))
                return {"out": png}
            h = H(DATA_DIR=d, _extract_b64=lambda r: png, hc=hc,
                  log=lambda *a, **k: None, os=os, time=time)
            out = self.f(h)
            self.assertIsInstance(out, str)
            self.assertEqual(calls[0], ("shot_region 0 0 1280 720", 15))  # height param must not be shadowed by harness
            self.assertTrue(out.startswith(os.path.join(d, "out", "shot_local_")))

    def test_no_b64_returns_empty(self):
        with tempfile.TemporaryDirectory() as d:
            h = H(DATA_DIR=d, _extract_b64=lambda r: "", hc=lambda *a, **k: {},
                  log=lambda *a, **k: None, os=os, time=time)
            self.assertEqual(self.f(h), "")

    def test_hc_error_returns_empty(self):
        with tempfile.TemporaryDirectory() as d:
            h = H(DATA_DIR=d, _extract_b64=lambda r: "x", hc=_boom, log=lambda *a, **k: None, os=os, time=time)
            self.assertEqual(self.f(h), "")


class TestLoopGuardCheck(unittest.TestCase):
    @staticmethod
    def f(*a):
        return pkg_fn("gama_core.runtime.loop_guard_check", "_loop_guard_check")(*a)

    def _h(self, sid="s"):
        return H(_CUR_SID_V=NS(get=lambda: sid), _LOOP_GUARD={}, json=json, log=lambda *a, **k: None, os=os)

    def test_block_at_10(self):
        h = self._h()
        rs = [self.f(h, "fs_edit", {"a": 1}) for _ in range(10)]
        self.assertTrue(all(r is None for r in rs[:9]))
        self.assertFalse(rs[9]["ok"])
        self.assertEqual(rs[9]["gate"], "loop_guard")
        self.assertEqual(rs[9]["tool"], "fs_edit")

    def test_args_order_canonical(self):
        h = self._h()
        r = None
        for i in range(10):
            r = self.f(h, "t", {"a": 1, "b": 2} if i % 2 else {"b": 2, "a": 1})
        self.assertIsNotNone(r)

    def test_different_args_dont_accumulate(self):
        h = self._h()
        for i in range(30):
            self.assertIsNone(self.f(h, "t", {"i": i}))

    def test_per_session(self):
        h = self._h("s1")
        for _ in range(9):
            self.f(h, "t", {})
        h._CUR_SID_V = NS(get=lambda: "s2")
        self.assertIsNone(self.f(h, "t", {}))

    def test_env_disabled(self):
        h = self._h()
        with mock.patch.dict(os.environ, {"GAMA_LOOP_GUARD": "off"}):
            for _ in range(15):
                self.assertIsNone(self.f(h, "t", {}))
        self.assertEqual(h._LOOP_GUARD, {})

    def test_default_sid_and_cap_200(self):
        h = self._h("")
        self.f(h, "t", {})
        self.assertIn("default", h._LOOP_GUARD)
        h2 = self._h("x")
        h2._LOOP_GUARD.update({"k%d" % i: {"canon": {}} for i in range(200)})
        self.f(h2, "t", {})
        self.assertEqual(len(h2._LOOP_GUARD), 200)

    def test_unserializable_args_ok(self):
        h = self._h()
        self.assertIsNone(self.f(h, "t", {"o": object()}))


class TestLspHover(unittest.TestCase):
    @staticmethod
    def f(*a):
        return pkg_fn("gama_core.tools.lsp_hover", "_lsp_hover")(*a)

    def _h(self, path, mgr=True, call=None, rn=None):
        M = NS(hover=object(), language_of=lambda p: "python") if mgr else None
        return H(_lsp_call=call or (lambda fn, t, *a: ({"ok": True, "text": "T"}, None)),
                 _lsp_mgr=lambda: M, _lsp_rn_root=rn or (lambda f: (path, None)), os=os, time=time)

    def test_missing_file_arg(self):
        h = self._h("/x")
        self.assertEqual(self.f(h, {}), {"ok": False, "err": "file je obavezan"})
        self.assertEqual(self.f(h, None)["err"], "file je obavezan")

    def test_bad_line_col(self):
        h = self._h("/x")
        for a in ({"file": "f", "line": "a", "col": 1}, {"file": "f", "line": 1},
                  {"file": "f", "col": None, "line": 1}):
            self.assertIn("brojevi", self.f(h, a)["err"])

    def test_root_error(self):
        h = self._h("/x", rn=lambda f: (None, "outside root"))
        self.assertEqual(self.f(h, {"file": "f", "line": 0, "col": 0}), {"ok": False, "err": "outside root"})

    def test_not_a_file(self):
        h = self._h("/nonexistent/zzz")
        self.assertIn("does not exist", self.f(h, {"file": "f", "line": 0, "col": 0})["err"])

    def test_no_manager(self):
        with tempfile.NamedTemporaryFile() as t:
            h = self._h(t.name, mgr=False)
            self.assertIn("not available", self.f(h, {"file": "f", "line": 0, "col": 0})["err"])

    def test_success(self):
        with tempfile.NamedTemporaryFile() as t:
            h = self._h(t.name)
            r = self.f(h, {"file": "f", "line": "3", "col": "4"})
            self.assertTrue(r["ok"])
            self.assertEqual(r["file"], t.name)
            self.assertEqual(r["lang"], "python")
            self.assertIn("ms", r)

    def test_call_error_and_bad_response(self):
        with tempfile.NamedTemporaryFile() as t:
            h = self._h(t.name, call=lambda *a: (None, "timeout"))
            self.assertEqual(self.f(h, {"file": "f", "line": 1, "col": 1})["err"], "lsp_hover: timeout")
            h = self._h(t.name, call=lambda *a: ("str", None))
            self.assertEqual(self.f(h, {"file": "f", "line": 1, "col": 1})["err"], "unexpected response")

    def test_error_key_renamed_and_ok_false(self):
        with tempfile.NamedTemporaryFile() as t:
            h = self._h(t.name, call=lambda *a: ({"error": "bad", "lang": "go"}, None))
            r = self.f(h, {"file": "f", "line": 1, "col": 1})
            self.assertEqual(r["err"], "bad")
            self.assertNotIn("error", r)
            self.assertFalse(r["ok"])
            self.assertEqual(r["lang"], "go")


class TestManagedAction(unittest.TestCase):
    @staticmethod
    def f(*a, **k):
        return pkg_fn("gama_core.security.managed_action", "_managed_action")(*a, **k)

    def _h(self, pol=None, err=None, full=False):
        return H(_managed_load=lambda: (pol or {}, err), _policy_text=lambda a: json.dumps(a or {}),
                 _profile_full=lambda: full, _re=re, _tool_canon=lambda t: t.lower().replace("-", "_"),
                 fnmatch=fnmatch)

    def test_full_profile_allows(self):
        r = self.f(self._h({"deny_tools": ["*"]}, full=True), "rm")
        self.assertEqual(r["action"], "allow")
        self.assertEqual(r["rule"], "managed:full-profile")

    def test_profile_error_falls_through(self):
        h = self._h({"deny_tools": ["x"]})
        h._profile_full = _boom
        self.assertEqual(self.f(h, "x")["action"], "deny")

    def test_invalid_policy_denies(self):
        r = self.f(self._h(err="bad json"), "t")
        self.assertEqual((r["action"], r["rule"], r["err"]), ("deny", "managed:invalid", "bad json"))

    def test_deny_tool_pattern_and_canon(self):
        h = self._h({"deny_tools": ["shell_*"]})
        self.assertEqual(self.f(h, "Shell-Run")["action"], "deny")
        self.assertEqual(self.f(h, "shell_x")["rule"], "managed:tool:shell_*")

    def test_deny_command_regex(self):
        h = self._h({"deny_commands": ["rm -rf", "re:sudo\\s"]})
        self.assertEqual(self.f(h, "run", {"cmd": "rm -rf /"})["action"], "deny")
        self.assertEqual(self.f(h, "run", {"cmd": "SUDO x"})["action"], "deny")
        self.assertEqual(self.f(h, "run", {"cmd": "ls"})["action"], "allow")

    def test_bad_regex_denies(self):
        r = self.f(self._h({"deny_commands": ["("]}), "run", {"c": 1})
        self.assertEqual(r["action"], "deny")
        self.assertTrue(r["rule"].startswith("managed:bad-regex"))
        r = self.f(self._h({"ask_commands": ["("]}), "run", {"c": 1})
        self.assertEqual(r["action"], "deny")

    def test_allow_beats_ask_tool(self):
        h = self._h({"allow_tools": ["read"], "ask_tools": ["read"]})
        self.assertEqual(self.f(h, "read")["action"], "allow")

    def test_deny_beats_allow(self):
        h = self._h({"allow_tools": ["*"], "deny_tools": ["x"]})
        self.assertEqual(self.f(h, "x")["action"], "deny")

    def test_ask_tool_and_command(self):
        h = self._h({"ask_tools": ["write"], "ask_commands": ["curl"]})
        r = self.f(h, "write")
        self.assertEqual(r["action"], "ask")
        self.assertTrue(r["needs_approval"])
        self.assertEqual(self.f(h, "run", {"c": "curl x"})["rule"], "managed:ask-cmd:curl")

    def test_default(self):
        self.assertEqual(self.f(self._h({}), "t")["action"], "allow")
        self.assertFalse(self.f(self._h({}), "t")["needs_approval"])
        r = self.f(self._h({"default": "ask"}), "t")
        self.assertEqual((r["action"], r["needs_approval"], r["rule"]), ("ask", True, "managed:default"))
        self.assertEqual(self.f(self._h({"default": "deny"}), None)["tool"], "")


if __name__ == "__main__":
    unittest.main()
