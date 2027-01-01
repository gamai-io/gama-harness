"""Batch 116 (group A): wrappers in gama_harness.py + extracted gama_core package functions.

Only temp dirs / fakes are used: no network, DB, mail or destructive operations.
"""
import contextvars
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
from collections import deque
from types import SimpleNamespace as NS
from unittest import mock

# (wrapper name, package module, core alias in gama_harness)
SPECS = [
    ("_repomap2", "gama_core.tools.repomap2", "_repomap2_core"),
    ("_run_sub", "gama_core.agent.run_sub", "_run_sub_core"),
    ("_sc_remember", "gama_core.sessions.sc_remember", "_sc_remember_core"),
    ("_sc_try_sql", "gama_core.sessions.sc_try_sql", "_sc_try_sql_core"),
    ("_select_tools_progressive", "gama_core.agent.select_tools_progressive", "_select_tools_progressive_core"),
    ("_sid_lock_watchdog_once", "gama_core.runtime.sid_lock_watchdog_once", "_sid_lock_watchdog_once_core"),
    ("_stream_event", "gama_core.runtime.stream_event", "_stream_event_core"),
    ("_supervisor_check", "gama_core.runtime.supervisor_check", "_supervisor_check_core"),
    ("_tel_log_chat", "gama_core.runtime.tel_log_chat", "_tel_log_chat_core"),
    ("_testgen_sandbox_run", "gama_core.security.testgen_sandbox_run", "_testgen_sandbox_run_core"),
    ("_tool_token_scope_ok", "gama_core.security.tool_token_scope_ok", "_tool_token_scope_ok_core"),
    ("_ui_status", "gama_core.runtime.ui_status", "_ui_status_core"),
    ("_ui_tabs_set", "gama_core.runtime.ui_tabs_set", "_ui_tabs_set_core"),
    ("_ui_tool_call", "gama_core.runtime.ui_tool_call", "_ui_tool_call_core"),
    ("_unknown_host_guard", "gama_core.text.unknown_host_guard", "_unknown_host_guard_core"),
]
# names replaced by _pub_none under the external profile (PUBLIC_LLM_ONLY_V1)
PROFILE_GATED = {"_unknown_host_guard"}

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


def _boom(*a, **k):
    raise RuntimeError("boom")


def F(name):
    for n, m, _ in SPECS:
        if n == name:
            return pkg_fn(m, n)
    raise KeyError(name)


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
                if name in PROFILE_GATED and hm._external_profile():
                    continue
                pk = _sig(pkg_fn(mod, name))
                self.assertEqual(pk[0][0], "harness")
                self.assertEqual(_sig(getattr(hm, name)), pk[1:])

    def test_known_defaults(self):
        self.assertEqual(_sig(F("_repomap2")), [("harness", EMPTY), ("path", None), ("query", ""),
                                                ("budget", 4000), ("timeout", 30.0)])
        self.assertEqual(_sig(F("_run_sub")), [("harness", EMPTY), ("s", EMPTY), ("timeout", 150),
                                               ("ctx", None), ("model", None)])
        self.assertEqual(_sig(F("_sc_remember")), [("harness", EMPTY), ("sid", EMPTY), ("pattern", EMPTY),
                                                   ("text", EMPTY), ("extra", None)])
        self.assertEqual(_sig(F("_sid_lock_watchdog_once")), [("harness", EMPTY), ("now", None)])
        self.assertEqual(_sig(F("_stream_event")), [("harness", EMPTY), ("d", EMPTY), ("sid", None)])
        self.assertEqual(_sig(F("_tel_log_chat")), [("harness", EMPTY), ("req_id", EMPTY), ("sid", EMPTY),
                                                    ("source", EMPTY), ("t0", EMPTY), ("out", None),
                                                    ("cached", False)])
        self.assertEqual(_sig(F("_tool_token_scope_ok")), [("harness", EMPTY), ("name", EMPTY), ("args", None),
                                                           ("token", None), ("sid", None)])
        self.assertEqual(_sig(F("_ui_status")), [("harness", EMPTY), ("text", EMPTY), ("step", 0),
                                                 ("max_steps", 0), ("sid", None), ("force", False)])
        self.assertEqual(_sig(F("_ui_tool_call")), [("harness", EMPTY), ("name", EMPTY), ("args", EMPTY),
                                                    ("sid", None)])

    def test_wrappers_forward_harness_module_and_args(self):
        hm = harness_mod()
        calls = {
            "_repomap2": ((("/p", "q"), {"budget": 9, "timeout": 2.0}), (),
                          {"path": "/p", "query": "q", "budget": 9, "timeout": 2.0}),
            "_run_sub": ((({"cmd": "x"},), {"timeout": 5, "ctx": {"a": 1}, "model": "m"}), ({"cmd": "x"},),
                         {"timeout": 5, "ctx": {"a": 1}, "model": "m"}),
            "_sc_remember": ((("s", "p", "t"), {"extra": {"a": 1}}), ("s", "p", "t"), {"extra": {"a": 1}}),
            "_sc_try_sql": ((("text",), {}), ("text",), {}),
            "_select_tools_progressive": ((("t", [1]), {}), ("t", [1]), {}),
            "_sid_lock_watchdog_once": (((), {"now": 5.0}), (), {"now": 5.0}),
            "_stream_event": ((({"a": 1},), {"sid": "s"}), ({"a": 1},), {"sid": "s"}),
            "_supervisor_check": ((("s", "t", {}, []), {}), ("s", "t", {}, []), {}),
            "_tel_log_chat": ((("r", "s", "src", 1.0), {"out": {}, "cached": True}), ("r", "s", "src", 1.0),
                              {"out": {}, "cached": True}),
            "_testgen_sandbox_run": ((("a", "b", 3), {}), ("a", "b", 3), {}),
            "_tool_token_scope_ok": ((("n",), {"args": {}, "token": "t", "sid": "s"}), ("n",),
                                     {"args": {}, "token": "t", "sid": "s"}),
            "_ui_status": ((("t",), {"step": 1, "max_steps": 2, "sid": "s", "force": True}), ("t",),
                           {"step": 1, "max_steps": 2, "sid": "s", "force": True}),
            "_ui_tabs_set": ((("tok", ["a"], "a"), {}), ("tok", ["a"], "a"), {}),
            "_ui_tool_call": ((("n", {}), {"sid": "s"}), ("n", {}), {"sid": "s"}),
            "_unknown_host_guard": ((("t",), {}), ("t",), {}),
        }
        for name, mod, alias in SPECS:
            with self.subTest(name=name):
                if name in PROFILE_GATED and hm._external_profile():
                    continue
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
        with mock.patch.object(hm, "_repomap2_core", return_value=1) as m:
            hm._repomap2()
        self.assertEqual(m.call_args[0][1:], ())
        self.assertEqual(m.call_args[1], {"path": None, "query": "", "budget": 4000, "timeout": 30.0})
        with mock.patch.object(hm, "_run_sub_core", return_value=1) as m:
            hm._run_sub({"cmd": "x"})
        self.assertEqual(m.call_args[1], {"timeout": 150, "ctx": None, "model": None})
        with mock.patch.object(hm, "_sc_remember_core", return_value=1) as m:
            hm._sc_remember("s", "p", "t")
        self.assertEqual(m.call_args[1], {"extra": None})
        with mock.patch.object(hm, "_stream_event_core", return_value=1) as m:
            hm._stream_event({})
        self.assertEqual(m.call_args[1], {"sid": None})
        with mock.patch.object(hm, "_tel_log_chat_core", return_value=1) as m:
            hm._tel_log_chat("r", "s", "src", 0.0)
        self.assertEqual(m.call_args[1], {"out": None, "cached": False})
        with mock.patch.object(hm, "_tool_token_scope_ok_core", return_value=1) as m:
            hm._tool_token_scope_ok("n")
        self.assertEqual(m.call_args[1], {"args": None, "token": None, "sid": None})
        with mock.patch.object(hm, "_ui_status_core", return_value=1) as m:
            hm._ui_status("t")
        self.assertEqual(m.call_args[1], {"step": 0, "max_steps": 0, "sid": None, "force": False})
        with mock.patch.object(hm, "_ui_tool_call_core", return_value=1) as m:
            hm._ui_tool_call("n", {})
        self.assertEqual(m.call_args[1], {"sid": None})
        with mock.patch.object(hm, "_sid_lock_watchdog_once_core", return_value=1) as m:
            hm._sid_lock_watchdog_once()
        self.assertEqual(m.call_args[1], {"now": None})

    def test_bad_harness_raises_attribute_error_eagerly(self):
        bad = NS()
        argsets = {
            "_repomap2": (), "_run_sub": ({"cmd": "x"},), "_sc_remember": ("s", "p", "t"),
            "_sc_try_sql": ("t",), "_select_tools_progressive": ("t", []),
            "_sid_lock_watchdog_once": (), "_stream_event": ({},), "_supervisor_check": ("s", "t", {}, []),
            "_tel_log_chat": ("r", "s", "src", 0.0), "_testgen_sandbox_run": ("a", "b", 1),
            "_tool_token_scope_ok": ("n",), "_ui_status": ("t",), "_ui_tabs_set": ("tok", [], ""),
            "_ui_tool_call": ("n", {}), "_unknown_host_guard": ("t",),
        }
        for name, a in argsets.items():
            with self.subTest(name=name):
                with self.assertRaises(AttributeError):
                    F(name)(bad, *a)


class TestRepomap2(unittest.TestCase):
    def _h(self, mod, run=None):
        logs = []
        sub = NS(run=run or (lambda *a, **k: NS(returncode=0, stdout="{}", stderr="")))
        h = NS(WORKDIR="/wd", _RM2_MOD=mod, json=json, log=lambda m, l="info": logs.append(m),
               os=os, subprocess=sub, sys=sys, time=time)
        h.logs = logs
        return h

    def test_missing_module_returns_none(self):
        self.assertIsNone(F("_repomap2")(self._h("/nonexistent/rm2.py")))

    def test_success_and_command(self):
        with tempfile.TemporaryDirectory() as td:
            mod = os.path.join(td, "rm2.py")
            open(mod, "w").close()
            seen = {}

            def run(cmd, **k):
                seen["cmd"] = cmd
                seen["k"] = k
                return NS(returncode=0, stderr="", stdout=json.dumps(
                    {"map": "M", "top_symbols": ["a"], "files_included": 2, "used_tokens_est": 7,
                     "ms": 5, "includes_gama_harness_py": 1}))
            r = F("_repomap2")(self._h(mod, run), path="/x", query="q", budget=0, timeout=3)
            self.assertTrue(r["ok"])
            self.assertEqual((r["map"], r["top"], r["files"], r["tokens"], r["ms"]), ("M", ["a"], 2, 7, 5))
            self.assertEqual(r["root"], "/x")
            self.assertEqual(r["budget"], 0)  # dict budget_tokens missing -> falls back to explicit budget=0
            self.assertTrue(r["has_harness"])
            self.assertEqual(r["engine"], "repomap2")
            self.assertIn("--json", seen["cmd"])
            self.assertEqual(seen["cmd"][seen["cmd"].index("--budget") + 1], "4000")
            self.assertEqual(seen["k"]["timeout"], 3.0)

    def test_negative_paths(self):
        with tempfile.TemporaryDirectory() as td:
            mod = os.path.join(td, "rm2.py")
            open(mod, "w").close()
            f = F("_repomap2")
            self.assertIsNone(f(self._h(mod, _boom)))
            self.assertIsNone(f(self._h(mod, lambda *a, **k: NS(returncode=2, stdout="", stderr="e"))))
            self.assertIsNone(f(self._h(mod, lambda *a, **k: NS(returncode=0, stdout="not json", stderr=""))))
            self.assertIsNone(f(self._h(mod, lambda *a, **k: NS(returncode=0, stdout="[]", stderr=""))))
            self.assertIsNone(f(self._h(mod, lambda *a, **k: NS(returncode=0, stdout='{"x":1}', stderr=""))))
            h = self._h(mod, lambda *a, **k: NS(returncode=0, stdout='{"map":""}', stderr=""))
            r = f(h)
            self.assertEqual((r["map"], r["root"], r["files"]), ("", "/wd", 0))


class TestRunSub(unittest.TestCase):
    def _h(self, **kw):
        d = dict(GUI_VERBS=("open",), _model_main=lambda: "mm", _node_titles=lambda n: ["t"],
                 _verify_branch=lambda n, c, r, p: {"verified": (n, c, p), "r": r},
                 claude_ask=lambda c, timeout=0: {"ok": True, "answer": "A:" + c, "t": timeout},
                 fleet_all=lambda c, timeout=0: {"ok": True, "results": {"a": {"ok": True}, "b": {"ok": False}}},
                 fleet_hc=lambda n, c, timeout=0: {"ok": True, "node": n, "cmd": c},
                 json=json, llm_chat=lambda msgs, model=None, timeout=0: {
                     "ok": True, "message": {"content": "ans " + str(model)}},
                 mcp_call=lambda t, a: {"ok": True, "result": [1]})
        d.update(kw)
        return NS(**d)

    def test_empty_command(self):
        self.assertEqual(F("_run_sub")(self._h(), {"node": "x"}), {"ok": False, "err": "empty command"})

    def test_fleet_all_partial(self):
        r = F("_run_sub")(self._h(), {"node": "all", "cmd": "ls"})
        self.assertTrue(r["ok"])
        self.assertTrue(r["partial"])
        self.assertEqual(r["fails"], ["b"])

    def test_fleet_all_all_failed(self):
        h = self._h(fleet_all=lambda c, timeout=0: {"ok": True, "results": {"a": {"ok": False}}})
        self.assertFalse(F("_run_sub")(h, {"node": "*", "cmd": "ls"})["ok"])

    def test_claude_ctx(self):
        r = F("_run_sub")(self._h(), {"node": "claude", "cmd": "do"}, timeout=10, ctx={"k": "v"})
        self.assertEqual(r["node"], "claude")
        self.assertIn('"k": "v"', r["out"])

    def test_llm_default_model_and_error(self):
        r = F("_run_sub")(self._h(), {"node": "llm", "cmd": "do"})
        self.assertEqual((r["ok"], r["node"], r["out"]), (True, "llm", "ans mm"))
        r = F("_run_sub")(self._h(), {"node": "gama", "cmd": "do"}, model="X")
        self.assertEqual(r["out"], "ans X")
        r = F("_run_sub")(self._h(llm_chat=_boom), {"node": "llm", "cmd": "do"})
        self.assertFalse(r["ok"])
        self.assertIn("boom", r["err"])
        h = self._h(llm_chat=lambda *a, **k: {"ok": False, "err": "bad"})
        self.assertFalse(F("_run_sub")(h, {"node": "llm", "cmd": "do"})["ok"])

    def test_sql(self):
        r = F("_run_sub")(self._h(), {"node": "sql", "cmd": "select 1"})
        self.assertEqual((r["ok"], r["node"], r["out"]), (True, "sql", [1]))
        r = F("_run_sub")(self._h(mcp_call=_boom), {"node": "db", "cmd": "select 1"})
        self.assertFalse(r["ok"])

    def test_auto_node_and_gui_verify(self):
        r = F("_run_sub")(self._h(), {"cmd": "ls"})
        self.assertEqual(r["node"], "kuca")
        r = F("_run_sub")(self._h(), {"node": "local", "cmd": "Open notepad"})
        self.assertIn("verified", r)
        self.assertEqual(r["verified"][0], "kuca")
        self.assertEqual(r["verified"][2], ["t"])


class TestScRemember(unittest.TestCase):
    def _h(self):
        calc = {}
        d = {}
        return NS(_CUR_SID_V=contextvars.ContextVar("sid", default=""), _SC_LAST_SID={}, _SC_LOCK=threading.Lock(),
                  _calc_ctx_set=lambda s, v: calc.__setitem__(s, v), _llm_ctx_get=lambda k: "",
                  _re=re, _sess_deque=lambda s: d.setdefault(s, deque()), log=lambda *a, **k: None,
                  time=time, calc=calc, dq=d)

    def test_no_sid_noop(self):
        h = self._h()
        F("_sc_remember")(h, "", "p", "t")
        self.assertEqual(h._SC_LAST_SID, {})

    def test_sid_from_contextvar(self):
        h = self._h()
        h._CUR_SID_V.set("cv")
        h._llm_ctx_get = lambda k: None
        F("_sc_remember")(h, None, "p", "t")
        self.assertIn("cv", h._SC_LAST_SID)

    def test_records_and_truncates_text(self):
        h = self._h()
        F("_sc_remember")(h, "s1", "pat", "x" * 900)
        e = h._SC_LAST_SID["s1"]
        self.assertEqual(e["pattern"], "pat")
        self.assertEqual(len(e["text"]), 500)

    def test_continue_retry_resumed(self):
        h = self._h()
        F("_sc_remember")(h, "s", "continue_retry", "t", {"resumed": "math"})
        self.assertEqual(h._SC_LAST_SID["s"]["pattern"], "math")

    def test_math_history_and_calc_ctx(self):
        h = self._h()
        F("_sc_remember")(h, "s", "math", "2+2", {"say": "Rezultat: **4,5**"})
        self.assertEqual(list(h.dq["s"]), [{"role": "user", "content": "2+2"},
                                            {"role": "assistant", "content": "Rezultat: **4,5**"}])
        self.assertEqual(h.calc["s"], 4.5)
        F("_sc_remember")(h, "s", "math", "2+2", {"say": "Rezultat: **4,5**"})
        self.assertEqual([m["role"] for m in h.dq["s"]], ["user", "assistant", "assistant"])

    def test_eviction_over_500(self):
        h = self._h()
        for i in range(500):
            h._SC_LAST_SID["k%d" % i] = {"ts": i}
        F("_sc_remember")(h, "new", "p", "t")
        self.assertEqual(len(h._SC_LAST_SID), 501 - 200)
        self.assertIn("new", h._SC_LAST_SID)
        self.assertNotIn("k0", h._SC_LAST_SID)

    def test_internal_errors_swallowed(self):
        h = self._h()
        h._sess_deque = _boom
        F("_sc_remember")(h, "s", "math", "t", {"say": "**1**"})
        self.assertIn("s", h._SC_LAST_SID)


class TestScTrySql(unittest.TestCase):
    def _h(self, rows, calls=None):
        def call(tool, args):
            if calls is not None:
                calls.append((tool, args))
            return {"rows": rows}
        return NS(_re=re, _sc_call=call, _sc_hit=lambda p, d: (p, d),
                  _sc_rows=lambda r: r["rows"], _sc_rows_say=lambda rows, label: "%s:%d" % (label, len(rows)))

    def test_no_match(self):
        self.assertIsNone(F("_sc_try_sql")(self._h([]), "zdravo"))
        self.assertIsNone(F("_sc_try_sql")(self._h([]), None))

    def test_sifra_without_keyword(self):
        calls = []
        self.assertIsNone(F("_sc_try_sql")(self._h([{"a": 1}], calls), "sifra 123"))
        self.assertEqual(calls, [])

    def test_sifra_price(self):
        calls = []
        p, d = F("_sc_try_sql")(self._h([{"a": 1}] * 7, calls), "koja je cijena za šifru 4567")
        self.assertEqual(p, "sql_artikal")
        self.assertEqual(len(d["rows"]), 5)
        self.assertIn("sifmat = 4567", d["query"])
        self.assertEqual(d["say"], "Šifra 4567:7")
        self.assertEqual(calls[0][1]["db"], "appdb")

    def test_sifra_rows_none(self):
        self.assertIsNone(F("_sc_try_sql")(self._h(None), "cijena sifra 5"))

    def test_count_customers_vs_items(self):
        p, d = F("_sc_try_sql")(self._h([{"n": 42}]), "koliko kupaca imamo")
        self.assertEqual(p, "sql_count")
        self.assertIn("FROM customers", d["query"])
        self.assertIn("42", d["say"])
        p, d = F("_sc_try_sql")(self._h([{"n": 3}]), "koliko artikala")
        self.assertIn("FROM mat", d["query"])

    def test_count_empty_or_bad_rows(self):
        self.assertIsNone(F("_sc_try_sql")(self._h([]), "koliko kupaca"))
        self.assertIsNone(F("_sc_try_sql")(self._h([[]]), "koliko kupaca"))


class TestSelectToolsProgressive(unittest.TestCase):
    def _h(self, enabled=True, lvl=0, sel=("a",)):
        logs = []
        return NS(_get_cur_decision=lambda: {"tier": "t", "confidence": 0.5},
                  _progressive_enabled=lambda: enabled, _progressive_level=lambda e: lvl,
                  _progressive_tools_for=lambda text, tools, l: list(sel),
                  log=lambda *a, **k: logs.append(a), os=os, logs=logs)

    def test_disabled(self):
        self.assertIsNone(F("_select_tools_progressive")(self._h(enabled=False), "t", [1]))

    def test_no_level(self):
        self.assertIsNone(F("_select_tools_progressive")(self._h(lvl=None), "t", [1]))

    def test_empty_selection(self):
        self.assertIsNone(F("_select_tools_progressive")(self._h(sel=[]), "t", [1]))

    def test_selection_tscg_off(self):
        h = self._h(lvl=1, sel=("x", "y"))
        with mock.patch.dict(os.environ, {"GAMA_TSCG_LITE": "0"}):
            r = F("_select_tools_progressive")(h, "t", [1, 2, 3])
        self.assertEqual(r, ["x", "y"])
        self.assertIn("PROGRESSIVE_TOOLS_V2", h.logs[0][0])

    def test_exception_returns_none(self):
        h = self._h()
        h._progressive_enabled = _boom
        self.assertIsNone(F("_select_tools_progressive")(h, "t", []))
        self.assertIn("skip", h.logs[0][0])


class TestSidLockWatchdog(unittest.TestCase):
    def _h(self, ts, running=(), locked=True):
        lk = threading.Lock()
        if locked:
            lk.acquire()
        return NS(_RUNNING_LOCK=threading.Lock(), _RUNNING_SIDS=set(running), _SID_LOCKS={"s1": lk},
                  _SID_LOCKS_LOCK=threading.Lock(), _SID_LOCK_TS=dict(ts),
                  _running_has=lambda s: s in running, os=os, time=time, lk=lk)

    def test_stale_released(self):
        h = self._h({"s1": 0})
        r = F("_sid_lock_watchdog_once")(h, now=10000)
        self.assertEqual(r, ["s1"])
        self.assertFalse(h.lk.locked())
        self.assertEqual(h._SID_LOCK_TS, {})

    def test_fresh_kept(self):
        h = self._h({"s1": 9500})
        self.assertEqual(F("_sid_lock_watchdog_once")(h, now=10000), [])
        self.assertTrue(h.lk.locked())
        self.assertIn("s1", h._SID_LOCK_TS)

    def test_boundary_equal_threshold_kept(self):
        h = self._h({"s1": 100})
        self.assertEqual(F("_sid_lock_watchdog_once")(h, now=1000), [])

    def test_env_threshold(self):
        h = self._h({"s1": 0})
        with mock.patch.dict(os.environ, {"GAMA_SID_LOCK_STALE_S": "5"}):
            self.assertEqual(F("_sid_lock_watchdog_once")(h, now=10), ["s1"])

    def test_bad_env_falls_back_to_900(self):
        h = self._h({"s1": 0})
        with mock.patch.dict(os.environ, {"GAMA_SID_LOCK_STALE_S": "abc"}):
            self.assertEqual(F("_sid_lock_watchdog_once")(h, now=500), [])

    def test_live_turn_guard(self):
        h = self._h({"s1": 0}, running=("s1",))
        self.assertEqual(F("_sid_lock_watchdog_once")(h, now=10000), [])
        self.assertTrue(h.lk.locked())
        h = self._h({"s1": 0}, running=())
        h._RUNNING_SIDS.add("s1-extra")  # prefix relation counts as alive
        self.assertEqual(F("_sid_lock_watchdog_once")(h, now=10000), [])

    def test_unlocked_lock_only_dropped(self):
        h = self._h({"s1": 0}, locked=False)
        self.assertEqual(F("_sid_lock_watchdog_once")(h, now=10000), [])
        self.assertEqual(h._SID_LOCK_TS, {})


class TestStreamEvent(unittest.TestCase):
    def _h(self):
        return NS(_OC_SESS={"s": "oc1"}, _STREAM_BAD_TYPES={"secret"}, _STREAM_OK_UNSCOPED={"status"},
                  _STREAM_UI_TYPES={"tool_call"}, _stream_oc_sid=lambda oc: oc.get("sid"),
                  _stream_strip=lambda d: {k: v for k, v in d.items() if k not in ("args", "cmd", "command")},
                  time=time)

    def test_non_dict(self):
        self.assertIsNone(F("_stream_event")(self._h(), "x"))
        self.assertIsNone(F("_stream_event")(self._h(), None, "s"))

    def test_bad_type(self):
        self.assertIsNone(F("_stream_event")(self._h(), {"type": "SECRET"}, "s"))

    def test_ui_event_scoped(self):
        d = {"type": "tool_call", "sid": "s", "args": {"a": 1}, "cmd": "ls"}
        r = F("_stream_event")(self._h(), d, "s")
        self.assertEqual((r["args"], r["cmd"]), ({"a": 1}, "ls"))
        self.assertIsNone(F("_stream_event")(self._h(), d, "other"))
        self.assertIsNone(F("_stream_event")(self._h(), d))

    def test_oc_events(self):
        h = self._h()
        f = F("_stream_event")
        self.assertEqual(f(h, {"oc": {"sid": "oc1", "x": 1}}, "s"), {"sid": "oc1", "x": 1})
        self.assertIsNone(f(h, {"oc": {"sid": "zzz"}}, "s"))
        self.assertIsNone(f(h, {"oc": {"sid": "oc1"}}))
        self.assertIsNone(f(h, {"oc": "str"}, "s"))
        self.assertIsNone(f(h, {"oc": {"type": "secret", "sid": "oc1"}}, "s"))
        self.assertEqual(f(h, {"oc": {"sid": "abc"}}, "oc:abc"), {"sid": "abc"})

    def test_unscoped(self):
        f = F("_stream_event")
        r = f(self._h(), {"type": "status", "text": "x" * 500, "ts": 5})
        self.assertEqual((len(r["text"]), r["ts"], r["type"]), (300, 5, "status"))
        self.assertIsNone(f(self._h(), {"type": "other"}))

    def test_scoped_plain(self):
        f = F("_stream_event")
        self.assertEqual(f(self._h(), {"type": "x", "sid": "s", "v": 1}, "s"), {"type": "x", "sid": "s", "v": 1})
        self.assertIsNone(f(self._h(), {"type": "x", "sid": "t"}, "s"))


class TestSupervisorCheck(unittest.TestCase):
    def _h(self, parsed=None, err="", call=None):
        logs = []
        return NS(_supervisor_call=call or (lambda p, timeout=0: "raw"),
                  _supervisor_parse=lambda raw: (parsed, err),
                  _supervisor_summary=lambda t, o: ("iss", "chg", "tst"),
                  log=lambda *a, **k: logs.append(a), os=os, logs=logs)

    def test_skip_cases(self):
        f = F("_supervisor_check")
        h = self._h({"verdict": "done"})
        self.assertIsNone(f(h, "s", "t", None, []))
        self.assertIsNone(f(h, "s", "t", {"stopped": True}, []))
        self.assertIsNone(f(h, "s", "t", {"delegated": 1}, []))

    def test_done(self):
        r = F("_supervisor_check")(self._h({"verdict": "DONE", "reason": "ok  fine"}), "s", "t", {}, [])
        self.assertEqual(r, {"_sup_verdict": "done", "_sup_reason": "ok fine"})

    def test_continue_default_next(self):
        r = F("_supervisor_check")(self._h({"verdict": "continue", "reason": "r"}), "s", "t", {}, [])
        self.assertEqual(r["_sup_verdict"], "continue")
        self.assertEqual(r["_sup_next"], "Nastavi i dovrsi zadatak.")
        r = F("_supervisor_check")(self._h({"verdict": "continue", "next": " go  on "}), "s", "t", {}, [])
        self.assertEqual(r["_sup_next"], "go on")

    def test_blocked(self):
        r = F("_supervisor_check")(self._h({"verdict": "blocked", "reason": "no env", "next": "ask"}),
                                   "s", "t", {"say": "orig"}, [])
        self.assertFalse(r["ok"])
        self.assertTrue(r["sup_blocked"])
        self.assertIn("no env", r["say"])
        self.assertIn("Sljedeće: ask", r["say"])
        self.assertTrue(r["say"].endswith("orig"))

    def test_unknown_verdict_is_blocked(self):
        r = F("_supervisor_check")(self._h({"verdict": "weird"}), "s", "t", {}, [])
        self.assertTrue(r["sup_blocked"])
        self.assertIn("blokirano", r["say"])

    def test_parse_failure_fail_open_error(self):
        r = F("_supervisor_check")(self._h(None, "parse err"), "s", "t", {}, [])
        self.assertEqual(r, {"_sup_verdict": "error", "_sup_err": "parse err"})

    def test_exception_returns_none(self):
        h = self._h({"verdict": "done"}, call=_boom)
        self.assertIsNone(F("_supervisor_check")(h, "s", "t", {}, []))
        self.assertIn("skip", h.logs[-1][0])

    def test_timeout_from_env(self):
        seen = {}
        h = self._h({"verdict": "done"}, call=lambda p, timeout=0: seen.update(t=timeout, p=p))
        with mock.patch.dict(os.environ, {"GAMA_SUPERVISOR_S": "7"}):
            F("_supervisor_check")(h, "s", "t", {}, [])
        self.assertEqual(seen["t"], 7.0)
        self.assertIn("ISSUE:\niss", seen["p"])


class TestTelLogChat(unittest.TestCase):
    def _h(self, tele=True, ctx=None):
        recs, tele_recs = [], []
        T = NS(log_req=lambda d: tele_recs.append(d)) if tele else None
        return NS(_CHAT_HIST_CTX=NS(get=lambda: ctx), _TELE=T, _cur_user=lambda: "bob",
                  _hist_record=lambda *a, **k: recs.append((a, k)), time=time, recs=recs, tele=tele_recs)

    def test_records_history_and_telemetry(self):
        h = self._h()
        out = {"say": "hi", "trajectory": [{"ok": False}, {"ok": True}, "x"], "engine": "e", "ok": False,
               "escalated": True, "model": "m"}
        F("_tel_log_chat")(h, "r1", "s1", "web", time.time() - 1, out=out)
        a, k = h.recs[0]
        self.assertEqual(a, ("s1", "bob", "hi"))
        self.assertEqual(k["model"], "m")
        t = h.tele[0]
        self.assertEqual((t["tool_calls"], t["tool_errors"], t["engine"], t["ok"]), (3, 1, "e", False))
        self.assertTrue(t["escalated"] and t["fallback_used"])
        self.assertGreaterEqual(t["total_ms"], 900)

    def test_cached_skips_history(self):
        h = self._h()
        F("_tel_log_chat")(h, "r", "s", "src", time.time(), cached=True)
        self.assertEqual(h.recs, [])
        self.assertEqual(h.tele[0]["engine"], "cache")
        self.assertTrue(h.tele[0]["cached"])
        self.assertTrue(h.tele[0]["ok"])

    def test_hist_ctx_user_override(self):
        h = self._h(ctx=("s1", "alice"))
        F("_tel_log_chat")(h, "r", "s1", "src", time.time(), out={"say": "x"})
        self.assertEqual(h.recs[0][0][1], "alice")
        h = self._h(ctx=("other", "alice"))
        F("_tel_log_chat")(h, "r", "s1", "src", time.time(), out={"say": "x"})
        self.assertEqual(h.recs[0][0][1], "bob")

    def test_no_tele(self):
        h = self._h(tele=False)
        F("_tel_log_chat")(h, "r", "s", "src", time.time(), out=None)
        self.assertEqual(len(h.recs), 1)

    def test_errors_swallowed(self):
        h = self._h()
        h._hist_record = _boom
        h._TELE = NS(log_req=_boom)
        F("_tel_log_chat")(h, "r", "s", "src", time.time())


class TestTestgenSandboxRun(unittest.TestCase):
    def _h(self, avail=True, shell=None):
        return NS(_sandbox_shell=shell or (lambda a: {"ok": True, "rc": 0, "out": "passed", "engine": "bwrap",
                                                       "ms": 3}),
                  _testgen_sandbox_available=lambda: avail, os=os, shutil=shutil, sys=sys)

    def _files(self, td):
        rp = os.path.join(td, "mod.py")
        op = os.path.join(td, "test_mod.py")
        with open(rp, "w") as f:
            f.write("x=1\n")
        with open(op, "w") as f:
            f.write("def test_a(): pass\n")
        return rp, op

    def test_unavailable(self):
        r = F("_testgen_sandbox_run")(self._h(False), "a", "b", 5)
        self.assertEqual(r, {"run": None, "sandbox": False, "fallback_reason": "bwrap/srt nije instaliran"})

    def test_success_and_cleanup_and_clamps(self):
        with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as base:
            rp, op = self._files(td)
            seen = {}

            def shell(a):
                seen.update(a)
                seen["files"] = sorted(os.listdir(a["cwd"]))
                return {"ok": True, "rc": 0, "out": "passed", "engine": "bwrap", "ms": 3}
            with mock.patch.dict(os.environ, {"GAMA_TESTGEN_SANDBOX_DIR": base}):
                r = F("_testgen_sandbox_run")(self._h(shell=shell), rp, op, 1000)
            self.assertTrue(r["sandbox"])
            self.assertIsNone(r["fallback_reason"])
            self.assertEqual((r["run"]["ok"], r["run"]["rc"], r["run"]["engine"]), (True, 0, "bwrap"))
            self.assertEqual(seen["files"], ["mod.py", "test_mod.py"])
            self.assertEqual(seen["timeout"], 300)
            self.assertFalse(seen["net"])
            self.assertIn("ulimit -t 120", seen["cmd"])
            self.assertIn("test_mod.py", seen["cmd"])
            self.assertEqual(os.listdir(base), [])  # temp workdir removed

    def test_min_timeouts(self):
        with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as base:
            rp, op = self._files(td)
            seen = {}

            def shell(a):
                seen.update(a)
                return {"engine": "x"}
            with mock.patch.dict(os.environ, {"GAMA_TESTGEN_SANDBOX_DIR": base}):
                F("_testgen_sandbox_run")(self._h(shell=shell), rp, op, 1)
            self.assertEqual(seen["timeout"], 20)
            self.assertIn("ulimit -t 10", seen["cmd"])

    def test_no_engine_fallback(self):
        with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as base:
            rp, op = self._files(td)
            with mock.patch.dict(os.environ, {"GAMA_TESTGEN_SANDBOX_DIR": base}):
                r = F("_testgen_sandbox_run")(self._h(shell=lambda a: {"err": "nope"}), rp, op, 5)
            self.assertFalse(r["sandbox"])
            self.assertIn("nedostupan", r["fallback_reason"])
            self.assertEqual(os.listdir(base), [])

    def test_sandbox_err_fallback_and_blocked(self):
        with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as base:
            rp, op = self._files(td)
            with mock.patch.dict(os.environ, {"GAMA_TESTGEN_SANDBOX_DIR": base}):
                r = F("_testgen_sandbox_run")(
                    self._h(shell=lambda a: {"engine": "e", "err": "cwd is not allowed"}), rp, op, 5)
                self.assertFalse(r["sandbox"])
                r = F("_testgen_sandbox_run")(
                    self._h(shell=lambda a: {"blocked": True, "ok": False, "out": "o", "err": "denied"}),
                    rp, op, 5)
                self.assertTrue(r["sandbox"])
                self.assertTrue(r["run"]["blocked"])
                self.assertEqual(r["run"]["out"], "o\ndenied")

    def test_output_truncated_to_tail(self):
        with tempfile.TemporaryDirectory() as td, tempfile.TemporaryDirectory() as base:
            rp, op = self._files(td)
            with mock.patch.dict(os.environ, {"GAMA_TESTGEN_SANDBOX_DIR": base}):
                r = F("_testgen_sandbox_run")(
                    self._h(shell=lambda a: {"engine": "e", "out": "a" * 5000 + "END"}), rp, op, 5)
            self.assertEqual(len(r["run"]["out"]), 4000)
            self.assertTrue(r["run"]["out"].endswith("END"))

    def test_missing_source_files(self):
        with tempfile.TemporaryDirectory() as base:
            with mock.patch.dict(os.environ, {"GAMA_TESTGEN_SANDBOX_DIR": base}):
                r = F("_testgen_sandbox_run")(self._h(), "/nonexistent/a.py", "/nonexistent/b.py", 5)
            self.assertFalse(r["sandbox"])
            self.assertTrue(r["fallback_reason"].startswith("sandbox:"))
            self.assertEqual(os.listdir(base), [])

    def test_tempdir_failure(self):
        with tempfile.TemporaryDirectory() as td:
            blocker = os.path.join(td, "file")
            with open(blocker, "w") as f:
                f.write("x")
            with mock.patch.dict(os.environ, {"GAMA_TESTGEN_SANDBOX_DIR": os.path.join(blocker, "sub")}):
                r = F("_testgen_sandbox_run")(self._h(), "a", "b", 5)
        self.assertFalse(r["sandbox"])
        self.assertTrue(r["fallback_reason"].startswith("tempdir:"))


class TestToolTokenScopeOk(unittest.TestCase):
    def _h(self, token="", sid="", scope=(), admin=False, owner=False, superadmin=False, cur_sid=""):
        return NS(_CUR_SID_V=contextvars.ContextVar("s", default=sid),
                  _CUR_TOKEN_V=contextvars.ContextVar("t", default=token),
                  _DANGER_TOOL_NAMES={"shell", "rm"}, _SCOPE_BY_SID={k: 1 for k in scope},
                  _cur_sid_now=lambda: cur_sid, _is_owner_token=lambda t: owner, _superadmin=lambda s: superadmin,
                  _token_admin_ok=lambda t: admin, _tool_canon=lambda n: {"sh": "shell"}.get(n, n))

    def test_safe_tool(self):
        self.assertTrue(F("_tool_token_scope_ok")(self._h(), "read_file"))

    def test_danger_with_token(self):
        f = F("_tool_token_scope_ok")
        self.assertFalse(f(self._h(), "shell", token="tok"))
        self.assertTrue(f(self._h(admin=True), "shell", token="tok"))
        self.assertTrue(f(self._h(owner=True), " SHELL ", token="tok"))
        self.assertFalse(f(self._h(token="ctx"), "shell"))

    def test_canon_and_prefix_danger(self):
        f = F("_tool_token_scope_ok")
        self.assertFalse(f(self._h(), "sh", token="x"))
        self.assertFalse(f(self._h(), "subagent_spawn", token="x"))
        self.assertFalse(f(self._h(), "sister_call", token="x"))

    def test_sid_scoped(self):
        f = F("_tool_token_scope_ok")
        self.assertFalse(f(self._h(scope=("s1",)), "shell", sid="s1"))
        self.assertTrue(f(self._h(scope=("s1",), superadmin=True), "shell", sid="s1"))
        self.assertTrue(f(self._h(scope=("s1",)), "shell", sid="other"))
        self.assertFalse(f(self._h(scope=("cv",), sid="cv"), "shell"))
        self.assertFalse(f(self._h(scope=("now",), cur_sid="now"), "shell"))
        self.assertTrue(f(self._h(), "shell"))

    def test_error_fails_open(self):
        h = self._h()
        h._tool_canon = _boom
        self.assertTrue(F("_tool_token_scope_ok")(h, "read"))
        h._DANGER_TOOL_NAMES = None
        self.assertTrue(F("_tool_token_scope_ok")(h, "shell", token="x"))


def make_ui_harness(**kw):
    state = {}
    events, tracked, sub = [], [], []
    d = dict(_UI_EVT_LOCK=threading.Lock(), _UI_EVT_META={"meta"},
             _live_track_status=lambda *a: tracked.append(("status",) + a),
             _live_track_tool_call=lambda *a: tracked.append(("tool",) + a),
             _subagent_active_update=lambda sid, **k: sub.append((sid, k)),
             _ui_state=lambda sid: (sid, state.setdefault(sid, {})),
             emit_event=lambda e: events.append(e), time=time, _re=re,
             _brain_beat=lambda *a: None, _ui_brief_args=lambda a: a if isinstance(a, dict) else {"_": str(a)},
             _ui_phase=lambda *a, **k: events.append({"phase": a}),
             _ui_status=lambda *a, **k: events.append({"st": a, "k": k}),
             state=state, events=events, tracked=tracked, sub=sub)
    d.update(kw)
    return NS(**d)


class TestUiStatus(unittest.TestCase):
    def test_emit(self):
        h = make_ui_harness()
        F("_ui_status")(h, "x" * 300, step=2, max_steps=5, sid="s")
        e = h.events[0]
        self.assertEqual((e["type"], len(e["text"]), e["step"], e["max_steps"], e["sid"]), ("status", 200, 2, 5, "s"))
        self.assertEqual(h.tracked[0][0], "status")

    def test_throttle_still_updates_step(self):
        h = make_ui_harness()
        F("_ui_status")(h, "a", step=1, sid="s")
        F("_ui_status")(h, "b", step=3, max_steps=9, sid="s")
        self.assertEqual(len(h.events), 1)
        self.assertEqual((h.state["s"]["step"], h.state["s"]["max_steps"]), (3, 9))
        F("_ui_status")(h, "c", sid="s", force=True)
        self.assertEqual(len(h.events), 2)
        self.assertEqual(h.events[1]["step"], 3)

    def test_no_sid_and_sub_sid(self):
        h = make_ui_harness()
        F("_ui_status")(h, "t", sid=None)
        self.assertNotIn("sid", h.events[0])
        h = make_ui_harness()
        F("_ui_status")(h, "t", step=1, sid="sub-1")
        self.assertEqual(h.sub[0][0], "sub-1")
        self.assertEqual(h.sub[0][1]["status"], "running")

    def test_error_swallowed(self):
        F("_ui_status")(make_ui_harness(emit_event=_boom), "t", sid="s")
        F("_ui_status")(make_ui_harness(_ui_state=_boom), "t")


class TestUiToolCall(unittest.TestCase):
    def test_emit_with_preview_and_ids(self):
        h = make_ui_harness()
        F("_ui_tool_call")(h, "shell", {"cmd": "ls   -la\n/tmp", "x": 1}, sid="s")
        ev = [e for e in h.events if e.get("type") == "tool_call"][0]
        self.assertEqual((ev["name"], ev["preview"], ev["id"], ev["sid"]), ("shell", "ls -la /tmp", "u0", "s"))
        self.assertTrue(any("phase" in e for e in h.events))
        F("_ui_tool_call")(h, "shell", {"cmd": "x"}, sid="s")
        self.assertEqual(h.state["s"]["tool_ids"]["shell"], ["u0", "u1"])
        self.assertEqual(sum(1 for e in h.events if "phase" in e), 1)  # only first call sets phase
        self.assertTrue(any("st" in e for e in h.events))

    def test_fallback_preview_from_items(self):
        h = make_ui_harness()
        F("_ui_tool_call")(h, "t", {"a": 1, "b": 2}, sid="s")
        ev = [e for e in h.events if e.get("type") == "tool_call"][0]
        self.assertEqual(ev["preview"], "a=1 b=2")

    def test_empty_and_meta_names_ignored(self):
        h = make_ui_harness()
        F("_ui_tool_call")(h, "", {}, sid="s")
        F("_ui_tool_call")(h, None, {}, sid="s")
        F("_ui_tool_call")(h, "meta", {}, sid="s")
        self.assertEqual(h.events, [])

    def test_subagent_update(self):
        h = make_ui_harness()
        F("_ui_tool_call")(h, "read", {"path": "/a"}, sid="sub-9")
        self.assertEqual(h.sub[0][1]["tool"], "read")

    def test_error_swallowed(self):
        F("_ui_tool_call")(make_ui_harness(emit_event=_boom), "read", {}, sid="s")


class TestUiTabsSet(unittest.TestCase):
    def _h(self, path):
        return NS(_UI_TABS_FILE=path, _UI_TABS_LOCK=threading.Lock(), _ui_key=lambda t: "k:" + str(t),
                  json=json, os=os, time=time)

    def test_write_and_read(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "tabs.json")
            h = self._h(p)
            self.assertTrue(F("_ui_tabs_set")(h, "tok", ["a", " ", "b" * 300], "x" * 300))
            with open(p) as f:
                d = json.load(f)
            e = d["k:tok"]
            self.assertEqual(e["tabs"][0], "a")
            self.assertEqual(len(e["tabs"]), 2)
            self.assertEqual(len(e["tabs"][1]), 160)
            self.assertEqual(len(e["active"]), 160)
            self.assertEqual(oct(os.stat(p).st_mode & 0o777), "0o600")
            self.assertFalse(os.path.exists(p + ".tmp"))

    def test_limits_and_empty(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "tabs.json")
            h = self._h(p)
            F("_ui_tabs_set")(h, "t", [str(i) for i in range(50)], None)
            with open(p) as f:
                e = json.load(f)["k:t"]
            self.assertEqual(len(e["tabs"]), 20)
            self.assertEqual(e["active"], "")
            F("_ui_tabs_set")(h, "t2", None, "a")
            with open(p) as f:
                self.assertEqual(json.load(f)["k:t2"]["tabs"], [])

    def test_lru_cap_1000(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "tabs.json")
            with open(p, "w") as f:
                json.dump({"k%d" % i: {"tabs": []} for i in range(1000)}, f)
            F("_ui_tabs_set")(self._h(p), "new", ["a"], "a")
            with open(p) as f:
                d = json.load(f)
            self.assertEqual(len(d), 1000)
            self.assertIn("k:new", d)
            self.assertNotIn("k0", d)

    def test_corrupt_file_backed_up(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "tabs.json")
            with open(p, "w") as f:
                f.write("{bad")
            self.assertTrue(F("_ui_tabs_set")(self._h(p), "t", ["a"], "a"))
            with open(p) as f:
                self.assertEqual(list(json.load(f)), ["k:t"])
            self.assertTrue(any(n.startswith("tabs.json.bak.") for n in os.listdir(td)))

    def test_refresh_recency_and_failure(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "tabs.json")
            h = self._h(p)
            F("_ui_tabs_set")(h, "a", [], "")
            F("_ui_tabs_set")(h, "b", [], "")
            F("_ui_tabs_set")(h, "a", [], "")
            with open(p) as f:
                self.assertEqual(list(json.load(f)), ["k:b", "k:a"])
            bad = self._h(os.path.join(td, "nodir", "t.json"))
            self.assertFalse(F("_ui_tabs_set")(bad, "a", [], ""))


class TestUnknownHostGuard(unittest.TestCase):
    def _h(self):
        return NS(NODE_ALIASES={"workstation": ["ws", "Radna Stanica"]},
                  _HOST_ACT_RE=re.compile(r"(?i)\b(pokreni|restartuj)\b"),
                  _HOST_PREP_RE=re.compile(r"(?i)\bna\s+([^\s]+)"),
                  _HOST_NONHOST={"lokalno"}, _HOST_STOPWORDS={"sve"},
                  _folda=lambda s: s, _re=re)

    def test_unknown_host_asks(self):
        r = F("_unknown_host_guard")(self._h(), "pokreni notepad na foobar")
        self.assertEqual((r["fastpath"], r["steps"], r["trajectory"], r["ok"]), ("ask_host", 0, [], True))
        self.assertIn("**foobar**", r["say"])

    def test_known_aliases_and_nonhost(self):
        f = F("_unknown_host_guard")
        for t in ("pokreni x na workstation", "pokreni x na ws", "pokreni x na lokalno", "pokreni x na sve"):
            self.assertIsNone(f(self._h(), t), t)

    def test_no_action_or_long_or_analysis(self):
        f = F("_unknown_host_guard")
        self.assertIsNone(f(self._h(), "zdravo na foobar"))
        self.assertIsNone(f(self._h(), "pokreni na foobar " + "x" * 200))
        self.assertIsNone(f(self._h(), "pregledaj i pokreni na foobar"))
        self.assertIsNone(f(self._h(), None))
        self.assertIsNone(f(self._h(), ""))

    def test_path_like_and_file_tokens_skipped(self):
        f = F("_unknown_host_guard")
        self.assertIsNone(f(self._h(), "pokreni na /tmp/x"))
        self.assertIsNone(f(self._h(), "pokreni na a.b"))
        self.assertIsNone(f(self._h(), "pokreni na x"))  # too short for host pattern
        self.assertIsNone(f(self._h(), "pokreni na 123abc"))

    def test_error_returns_none(self):
        h = self._h()
        h.NODE_ALIASES = None
        self.assertIsNone(F("_unknown_host_guard")(h, "pokreni na foobar"))


if __name__ == "__main__":
    unittest.main()
