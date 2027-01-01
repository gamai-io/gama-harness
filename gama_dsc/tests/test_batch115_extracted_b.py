"""Batch 115 group B: wrapper forwarding (static AST) + package function behavior with fakes/temp dirs.

No network, DB, mail or destructive operations.
"""
import ast
import inspect
import json
import os
import re
import sys
import tempfile
import threading
import time
import types
import unittest
from importlib import import_module
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
HARNESS_TREE = ast.parse(HARNESS_SRC)

SPECS = [
    ("_read_tests_preflight", "gama_core.validation.read_tests_preflight"),
    ("_recall_question_v2", "gama_core.memory.recall_question_v2"),
    ("_repeat_lookup", "gama_core.runtime.repeat_lookup"),
    ("_repo_loop_need", "gama_core.validation.repo_loop_need"),
    ("_rewind_fs_paths", "gama_core.storage.rewind_fs_paths"),
    ("_run_agent_bounded", "gama_core.agent.run_agent_bounded"),
    ("_run_note", "gama_core.runtime.run_note"),
    ("_sc_p10_continue", "gama_core.sessions.sc_p10_continue"),
    ("_scope_repo_root", "gama_core.tools.scope_repo_root"),
    ("_sess_claim_new", "gama_core.sessions.sess_claim_new"),
    ("_stash_restore_all", "gama_core.tools.stash_restore_all"),
    ("_statusline_render", "gama_core.text.statusline_render"),
    ("_system_state_block", "gama_core.text.system_state_block"),
    ("_test_gate", "gama_core.validation.test_gate"),
    ("_undo_persist_add", "gama_core.storage.undo_persist_add"),
]

NODEF = inspect.Parameter.empty

EXPECTED_SIGS = {
    "_read_tests_preflight": [("harness", NODEF), ("name", NODEF), ("args", NODEF)],
    "_recall_question_v2": [("harness", NODEF), ("text", NODEF), ("sid", ""), ("facts", None)],
    "_repeat_lookup": [("harness", NODEF), ("text", NODEF), ("sid", NODEF), ("ttl", None), ("policy", None)],
    "_repo_loop_need": [("harness", NODEF), ("out", NODEF), ("text", NODEF)],
    "_rewind_fs_paths": [("harness", NODEF), ("sid", NODEF)],
    "_run_agent_bounded": [("harness", NODEF), ("text", NODEF), ("sid", NODEF), ("max_steps", NODEF),
                           ("model", NODEF), ("timeout", None)],
    "_run_note": [("harness", NODEF), ("out", NODEF), ("sid", ""), ("source", "chat")],
    "_sc_p10_continue": [("harness", NODEF), ("t", NODEF), ("raw", None)],
    "_scope_repo_root": [("harness", NODEF), ("sid", "")],
    "_sess_claim_new": [("harness", NODEF), ("sid", NODEF), ("token", NODEF)],
    "_stash_restore_all": [("harness", NODEF)],
    "_statusline_render": [("harness", NODEF), ("sid", NODEF), ("tokens", None), ("elapsed_s", None),
                           ("cost_usd", None)],
    "_system_state_block": [("harness", NODEF)],
    "_test_gate": [("harness", NODEF), ("text", NODEF), ("out", NODEF)],
    "_undo_persist_add": [("harness", NODEF), ("sid", NODEF), ("path", NODEF), ("before", NODEF),
                          ("after", None)],
}


def pkg_fn(modname, fname):
    return getattr(import_module(modname), fname)


def sig(fn):
    return [(p.name, p.default) for p in inspect.signature(fn).parameters.values()]


def H(**kw):
    return types.SimpleNamespace(**kw)


def harness_func(name):
    for node in HARNESS_TREE.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    return None


class TestWrappers(unittest.TestCase):
    def test_import_line_present(self):
        for name, mod in SPECS:
            with self.subTest(name=name):
                pat = r"^from %s import %s as %s_core$" % (re.escape(mod), re.escape(name), re.escape(name))
                self.assertRegex(HARNESS_SRC, re.compile(pat, re.M))

    def test_wrapper_forwards_harness_module(self):
        for name, _mod in SPECS:
            with self.subTest(name=name):
                fn = harness_func(name)
                self.assertIsNotNone(fn, name)
                body = [n for n in fn.body
                        if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
                self.assertEqual(len(body), 1)
                self.assertIsInstance(body[0], ast.Return)
                call = body[0].value
                self.assertIsInstance(call, ast.Call)
                self.assertEqual(call.func.id, name + "_core")
                self.assertEqual(ast.unparse(call.args[0]), "sys.modules[__name__]")
                wrapper_params = [a.arg for a in fn.args.args]
                self.assertEqual(wrapper_params, [p[0] for p in EXPECTED_SIGS[name]][1:])

    def test_wrapper_defaults_preserved(self):
        for name, _mod in SPECS:
            with self.subTest(name=name):
                fn = harness_func(name)
                pkg_defaults = [p[1] for p in EXPECTED_SIGS[name][1:] if p[1] is not NODEF]
                wrapper_defaults = [ast.literal_eval(d) for d in fn.args.defaults]
                self.assertEqual(wrapper_defaults, pkg_defaults)

    def test_no_try_fast_wrappers_in_group(self):
        for name, _ in SPECS:
            self.assertFalse(name.startswith("_try_fast_"))

    def test_package_signatures(self):
        for name, mod in SPECS:
            with self.subTest(name=name):
                fn = pkg_fn(mod, name)
                self.assertEqual(sig(fn), EXPECTED_SIGS[name])
                self.assertEqual(fn.__module__, mod)


class TestBadHarnessEagerAttributeError(unittest.TestCase):
    def test_eager_attribute_error(self):
        calls = {
            "_read_tests_preflight": ("x", {}),
            "_recall_question_v2": ("t",),
            "_repeat_lookup": ("text long enough", "s"),
            "_repo_loop_need": ({}, "t"),
            "_rewind_fs_paths": ("s",),
            "_run_agent_bounded": ("t", "s", 1, "m"),
            "_run_note": ({},),
            "_sc_p10_continue": ("t",),
            "_scope_repo_root": ("s",),
            "_sess_claim_new": ("s", "tok"),
            "_stash_restore_all": (),
            "_statusline_render": ("s",),
            "_system_state_block": (),
            "_test_gate": ("t", {}),
            "_undo_persist_add": ("s", "p", "b"),
        }
        for name, mod in SPECS:
            with self.subTest(name=name):
                fn = pkg_fn(mod, name)
                with self.assertRaises(AttributeError):
                    fn(H(), *calls[name])


class TestReadTestsPreflight(unittest.TestCase):
    def mk(self, tests, read=None):
        read = set() if read is None else read
        cur = types.SimpleNamespace(get=lambda: "sid1")
        h = H(_CUR_SID_V=cur, _TL_FAST=types.SimpleNamespace(),
              _read_has=lambda s, t: (s, t) in read,
              _read_mark=lambda s, t: read.add((s, t)),
              _tests_for=lambda p: tests, os=os)
        return h, read

    def test_reads_tests_and_sets_contract(self):
        with tempfile.TemporaryDirectory() as d:
            t = os.path.join(d, "test_a.py")
            Path(t).write_text("assert 'unknown operation'", encoding="utf-8")
            h, read = self.mk([t])
            fn = pkg_fn("gama_core.validation.read_tests_preflight", "_read_tests_preflight")
            self.assertIsNone(fn(h, "fs_write", {"path": "a.py"}))
            self.assertIn("unknown operation", h._TL_FAST.pending_test_contract)
            self.assertIn(("sid1", t), read)

    def test_negatives(self):
        fn = pkg_fn("gama_core.validation.read_tests_preflight", "_read_tests_preflight")
        h, _ = self.mk(["/nonexistent/t.py"])
        self.assertIsNone(fn(h, "fs_read", {"path": "a.py"}))
        self.assertIsNone(fn(h, "fs_write", {"path": "a.txt"}))
        self.assertIsNone(fn(h, "fs_write", None))
        self.assertIsNone(fn(h, "fs_write", {"path": "a.py"}))
        self.assertFalse(hasattr(h._TL_FAST, "pending_test_contract"))
        with mock.patch.dict(os.environ, {"GAMA_REQUIRE_TEST_READ": "off"}):
            self.assertIsNone(fn(h, "fs_write", {"path": "a.py"}))

    def test_already_read_and_limit_two(self):
        fn = pkg_fn("gama_core.validation.read_tests_preflight", "_read_tests_preflight")
        with tempfile.TemporaryDirectory() as d:
            ts = []
            for i in range(4):
                p = os.path.join(d, "t%d.py" % i)
                Path(p).write_text("x%d" % i, encoding="utf-8")
                ts.append(p)
            h, _read = self.mk(ts, {("sid1", ts[0])})
            fn(h, "apply_patch", {"file": "m.go"})
            c = h._TL_FAST.pending_test_contract
            self.assertIn("t1.py", c)
            self.assertIn("t2.py", c)
            self.assertNotIn("t0.py", c)
            self.assertNotIn("t3.py", c)


class TestRecallQuestion(unittest.TestCase):
    def mk(self, facts=None, write=False):
        return H(_RECALL_FIELDS=("budzet",), _folda=lambda s: s, _is_memory_write_intent=lambda t: write,
                 _re=re, _recall_strip=lambda t: str(t).strip(), _sid_fact_get=lambda sid: facts)

    def test_behavior(self):
        fn = pkg_fn("gama_core.memory.recall_question_v2", "_recall_question_v2")
        h = self.mk(["f"])
        self.assertTrue(fn(h, "koji je budzet sada", "s"))
        self.assertTrue(fn(h, "sta si zapamtio", "s"))
        self.assertFalse(fn(h, "budzet", "s"))
        self.assertFalse(fn(h, "koliko dana do 5.3 budzet", "s"))
        self.assertFalse(fn(h, "koji fajl budzet", "s"))
        self.assertFalse(fn(h, "koji budzet " + "x" * 300, "s"))
        self.assertFalse(fn(h, "", "s"))
        self.assertFalse(fn(self.mk(["f"], write=True), "koji budzet", "s"))
        self.assertFalse(fn(self.mk(None), "koji budzet", "s"))
        self.assertTrue(fn(self.mk(None), "koji budzet", "s", facts=["a"]))
        self.assertFalse(fn(self.mk(None), "koji budzet", "s", facts=[]))

    def test_error_swallowed(self):
        fn = pkg_fn("gama_core.memory.recall_question_v2", "_recall_question_v2")
        h = self.mk(["f"])
        h._folda = lambda s: 1 / 0
        self.assertFalse(fn(h, "koji budzet", "s"))


class TestRepeatLookup(unittest.TestCase):
    def mk(self, mem=None, policy=("unrestricted",), fp="fp"):
        return H(_GATE_DESTR=re.compile(r"(?i)obrisi"), _GATE_SEND=re.compile(r"(?i)posalji"),
                 _REPEAT_MEM=mem if mem is not None else {}, _REPEAT_TTL=60,
                 _TOOLSPEC_TLS=types.SimpleNamespace(raw=None),
                 _repeat_key=lambda t, s: (t, s), _request_tools_policy=lambda raw: policy,
                 _workdir_fp=lambda t: fp, os=os, time=time)

    def test_behavior(self):
        fn = pkg_fn("gama_core.runtime.repeat_lookup", "_repeat_lookup")
        txt = "pokazi mi sve fajlove"
        now = time.time()
        mem = {(txt, "s"): (now, {"ok": True, "say": "hi"}, "fp", False, ("unrestricted",))}
        h = self.mk(mem)
        self.assertEqual(fn(h, txt, "s"), {"ok": True, "say": "hi"})
        self.assertIsNone(fn(h, "kratko", "s"))
        self.assertIsNone(fn(h, "obrisi sve fajlove sada", "s"))
        self.assertIsNone(fn(h, "posalji mail sada svima", "s"))
        self.assertIsNone(fn(h, txt, "other"))
        r = fn(h, txt, "s", policy=("x",))
        self.assertEqual(r["denied"], "repeat_policy")
        self.assertIsNone(fn(self.mk(mem, fp="other"), txt, "s"))
        mem2 = {(txt, "s"): (now - 1000, {"ok": True}, "fp", False, ("unrestricted",))}
        self.assertIsNone(fn(self.mk(mem2), txt, "s"))
        self.assertIsNotNone(fn(self.mk(mem2), txt, "s", ttl=5000))

    def test_mutating_cached_marker_and_short_ttl(self):
        fn = pkg_fn("gama_core.runtime.repeat_lookup", "_repeat_lookup")
        txt = "izvrsi nesto mutirajuce"
        now = time.time()
        mem = {(txt, "s"): (now - 2, {"ok": True, "say": "done"}, "fp", True, ("unrestricted",))}
        r = fn(self.mk(mem), txt, "s")
        self.assertTrue(r["cached"])
        self.assertIn("NIJE", r["say"])
        self.assertGreaterEqual(r["cached_age_s"], 2)
        self.assertEqual(mem[(txt, "s")][1], {"ok": True, "say": "done"})
        mem = {(txt, "s"): (now - 30, {"ok": True}, "fp", True, ("unrestricted",))}
        self.assertIsNone(fn(self.mk(mem), txt, "s"))


class TestRepoLoopNeed(unittest.TestCase):
    def mk(self, state=(-1, 0, ""), widx=0, repo="/r", code=True, tf=None):
        return H(_code_like=lambda t: code, _is_code_task=lambda t: code, _last_write_idx=lambda tr: widx,
                 _repo_changed_test_files=lambda r: tf or [], _repo_loop_repo_dir=lambda t, tr: repo,
                 _repo_loop_state=lambda tr: state, os=os, re=re)

    def test_behavior(self):
        fn = pkg_fn("gama_core.validation.repo_loop_need", "_repo_loop_need")
        out = {"trajectory": [1]}
        with mock.patch.dict(os.environ, {"GAMA_REPO_LOOP": "0"}):
            self.assertIsNone(fn(self.mk(), out, "t"))
        with mock.patch.dict(os.environ, {"GAMA_REPO_LOOP": "1"}):
            self.assertIsNone(fn(self.mk(), "notdict", "t"))
            self.assertIsNone(fn(self.mk(code=False), out, "t"))
            self.assertIsNone(fn(self.mk(widx=-1), out, "t"))
            r = fn(self.mk(tf=["a_test.py"]), out, "t")
            self.assertIn("a_test.py", r[1])
            self.assertIn("nisi pokrenuo", r[0])
            self.assertIn("pytest -q", fn(self.mk(), out, "t")[1])
            self.assertIsNone(fn(self.mk(repo=""), out, "t"))
            self.assertIn("PRIJE", fn(self.mk(state=(1, 0, "ok"), widx=3), out, "t")[0])
            r = fn(self.mk(state=(5, 1, "boom"), widx=3), out, "t")
            self.assertEqual(r[0], "testovi padaju")
            self.assertIn("boom", r[1])
            r = fn(self.mk(state=(5, 0, "2 failed"), widx=3), out, "t")
            self.assertEqual(r[0], "testovi padaju")
            self.assertIsNone(fn(self.mk(state=(5, 0, "5 passed"), widx=3), out, "t"))
            self.assertIsNone(fn(self.mk(state=(5, None, "5 passed"), widx=3), out, "t"))

    def test_exception_returns_none(self):
        fn = pkg_fn("gama_core.validation.repo_loop_need", "_repo_loop_need")
        h = self.mk()
        h._last_write_idx = lambda tr: 1 / 0
        with mock.patch.dict(os.environ, {"GAMA_REPO_LOOP": "1"}):
            self.assertIsNone(fn(h, {"trajectory": []}, "t"))


class TestRewindFsPaths(unittest.TestCase):
    def mk(self, idx, logs=None):
        return H(_ct_index_load=lambda: idx, _re=re,
                 log=lambda *a, **k: (logs.append(a) if logs is not None else None), os=os, time=time)

    def test_env_paths(self):
        fn = pkg_fn("gama_core.storage.rewind_fs_paths", "_rewind_fs_paths")
        with tempfile.TemporaryDirectory() as d:
            a = os.path.join(d, "a")
            Path(a).write_text("1")
            raw = "%s,%s\n%s, /nonexistent/zz" % (a, a, a)
            with mock.patch.dict(os.environ, {"GAMA_REWIND_FS_PATHS": raw}):
                self.assertEqual(fn(self.mk([]), "s"), [a])

    def test_index_sid_and_fallback(self):
        fn = pkg_fn("gama_core.storage.rewind_fs_paths", "_rewind_fs_paths")
        with tempfile.TemporaryDirectory() as d:
            a = os.path.join(d, "a")
            b = os.path.join(d, "b")
            Path(a).write_text("1")
            Path(b).write_text("1")
            idx = [{"sid": "s", "files": [{"path": a}, {"path": a}, {"path": "/no/such"}, "junk", {"path": 5}]},
                   {"sid": "o", "files": [{"path": b}]}]
            with mock.patch.dict(os.environ, {"GAMA_REWIND_FS_PATHS": ""}):
                self.assertEqual(fn(self.mk(idx), "s"), [a])
                self.assertEqual(fn(self.mk(idx), ""), [])
                logs = []
                idx2 = [{"sid": "", "ts": time.time(), "files": [{"path": b}]},
                        {"sid": "", "ts": time.time() - 1000, "files": [{"path": a}]}]
                self.assertEqual(fn(self.mk(idx2, logs), "new"), [b])
                self.assertTrue(logs)

    def test_error_returns_empty(self):
        fn = pkg_fn("gama_core.storage.rewind_fs_paths", "_rewind_fs_paths")
        h = self.mk([])
        h._ct_index_load = lambda: 1 / 0
        with mock.patch.dict(os.environ, {"GAMA_REWIND_FS_PATHS": ""}):
            self.assertEqual(fn(h, "s"), [])


class TestRunAgentBounded(unittest.TestCase):
    def mk(self, inner, guard=None, tl=None):
        ev = []
        h = H(_AGENT_SEM=threading.Semaphore(1), _SUBAGENT_SEM=threading.Semaphore(1),
              _final_evidence_guard=guard or (lambda o: o),
              _otel_begin=lambda n, a: (ev.append(("b", n, a)), ("cm", "sp"))[1],
              _otel_end=lambda *a: ev.append(("e",) + a),
              _run_agent_bounded_inner=inner,
              _turn_log_write=tl or (lambda *a, **k: None), os=os, time=time)
        h.ev = ev
        return h

    def test_success_and_release(self):
        fn = pkg_fn("gama_core.agent.run_agent_bounded", "_run_agent_bounded")
        h = self.mk(lambda t, s, m, mo, timeout=None: {"ok": True, "steps": 2, "engine": "e"})
        r = fn(h, "t", "sid", 3, "m", timeout=9)
        self.assertEqual(r["steps"], 2)
        self.assertEqual(h.ev[0][2]["timeout"], 9)
        self.assertTrue(h._AGENT_SEM.acquire(blocking=False))

    def test_guard_and_log_errors_swallowed(self):
        fn = pkg_fn("gama_core.agent.run_agent_bounded", "_run_agent_bounded")
        h = self.mk(lambda *a, **k: {"ok": True}, guard=lambda o: 1 / 0, tl=lambda *a, **k: 1 / 0)
        self.assertEqual(fn(h, "t", "s", 1, "m"), {"ok": True})

    def test_busy(self):
        fn = pkg_fn("gama_core.agent.run_agent_bounded", "_run_agent_bounded")
        h = self.mk(lambda *a, **k: {"ok": True})
        h._AGENT_SEM.acquire()
        with mock.patch.dict(os.environ, {"GAMA_AGENT_WAIT": "0.01"}):
            r = fn(h, "t", "s", 1, "m")
        self.assertTrue(r["busy"])
        self.assertFalse(r["ok"])
        self.assertEqual(r["retry_after"], 10)

    def test_subagent_uses_sub_sem_and_exception_releases(self):
        fn = pkg_fn("gama_core.agent.run_agent_bounded", "_run_agent_bounded")

        def boom(*a, **k):
            raise RuntimeError("x")
        h = self.mk(boom)
        with self.assertRaises(RuntimeError):
            fn(h, "t", "sub-1", 1, "m")
        self.assertEqual(h.ev[-1][3]["error"], "RuntimeError")
        self.assertTrue(h._SUBAGENT_SEM.acquire(blocking=False))
        self.assertTrue(h._AGENT_SEM.acquire(blocking=False))

    def test_bad_wait_env_raises(self):
        fn = pkg_fn("gama_core.agent.run_agent_bounded", "_run_agent_bounded")
        h = self.mk(lambda *a, **k: {})
        with mock.patch.dict(os.environ, {"GAMA_AGENT_WAIT": "abc"}):
            with self.assertRaises(ValueError):
                fn(h, "t", "s", 1, "m")


class TestRunNote(unittest.TestCase):
    def test_writes_and_rotates(self):
        fn = pkg_fn("gama_core.runtime.run_note", "_run_note")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "sub", "runs.jsonl")
            h = H(_RUNS_LOCK=threading.Lock(), _run_label=lambda o: "lbl", _runs_path=lambda: p,
                  json=json, os=os, time=time)
            rec = fn(h, {"ok": 1, "verified": 1, "engine": "E" * 40, "steps": "3"}, sid="s" * 60, source="x" * 20)
            self.assertEqual(rec["cause"], "lbl")
            self.assertTrue(rec["ok"] and rec["verified"])
            self.assertEqual(len(rec["engine"]), 24)
            self.assertEqual(len(rec["sid"]), 40)
            self.assertEqual(len(rec["src"]), 12)
            self.assertEqual(rec["steps"], 3)
            fn(h, None)
            lines = Path(p).read_text().splitlines()
            self.assertEqual(len(lines), 2)
            self.assertEqual(json.loads(lines[1])["steps"], 0)
            self.assertFalse(json.loads(lines[1])["ok"])
            with open(p, "a") as f:
                f.write("x" * 4_000_001)
            fn(h, {"ok": True})
            self.assertTrue(os.path.exists(p + ".1"))
            self.assertEqual(len(Path(p).read_text().splitlines()), 1)

    def test_fastpath_engine_fallback_and_errors(self):
        fn = pkg_fn("gama_core.runtime.run_note", "_run_note")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "r.jsonl")
            h = H(_RUNS_LOCK=threading.Lock(), _run_label=lambda o: "l", _runs_path=lambda: p,
                  json=json, os=os, time=time)
            self.assertEqual(fn(h, {"fastpath": "fp1"})["engine"], "fp1")
            h._run_label = lambda o: 1 / 0
            self.assertIsNone(fn(h, {}))
            h._run_label = lambda o: "l"
            h._runs_path = lambda: d
            self.assertIsNone(fn(h, {}))


class TestScP10Continue(unittest.TestCase):
    def mk(self, last=None, cur="sid", replay=None, safe=("p1",)):
        pats = {"p1": lambda a, b: {"say": "res"}}
        return H(_CUR_SID_V=types.SimpleNamespace(get=lambda: cur),
                 _SC_LAST_SID={"sid": last} if last else {},
                 _SC_LOCK=threading.Lock(), _SC_P10_RE=re.compile(r"^(nastavi|continue.*)$"),
                 _SC_P10_SAFE=safe, _SC_REPLAY=replay if replay is not None else pats,
                 _cur_sid_now=lambda: "", _re=re, _sc_candidate=lambda *a: None, time=time)

    def test_behavior(self):
        fn = pkg_fn("gama_core.sessions.sc_p10_continue", "_sc_p10_continue")
        last = {"ts": time.time(), "pattern": "p1", "text": "orig"}
        r = fn(self.mk(last), "nastavi")
        self.assertEqual(r["resumed"], "p1")
        self.assertEqual(r["say"], "Nastavljam (p1): res")
        self.assertIsNone(fn(self.mk(last), "nesto drugo"))
        self.assertIsNone(fn(self.mk(last), "continue posalji"))
        self.assertIsNone(fn(self.mk(None), "nastavi"))
        self.assertIsNone(fn(self.mk(last, cur=""), "nastavi"))
        self.assertIsNone(fn(self.mk(dict(last, ts=time.time() - 2000)), "nastavi"))
        self.assertIsNone(fn(self.mk(last, safe=()), "nastavi"))
        self.assertIsNone(fn(self.mk(dict(last, text="")), "nastavi"))
        self.assertIsNone(fn(self.mk(last, replay={}), "nastavi"))
        self.assertIsNone(fn(self.mk(last, replay={"p1": lambda a, b: "notdict"}), "nastavi"))
        self.assertIsNone(fn(self.mk(last, replay={"p1": lambda a, b: 1 / 0}), "nastavi"))

    def test_candidate_recorded(self):
        fn = pkg_fn("gama_core.sessions.sc_p10_continue", "_sc_p10_continue")
        h = self.mk(None)
        seen = []
        h._sc_candidate = lambda *a: seen.append(a)
        self.assertIsNone(fn(h, "continue send it"))
        self.assertEqual(seen[0][0], "continue_retry")


class TestScopeRepoRoot(unittest.TestCase):
    def mk(self, text="", repo="", cwd=""):
        def rft(t):
            if repo == "ERR":
                raise RuntimeError("x")
            return repo
        return H(_cwd_effective=lambda: cwd, _re=re, _repo_from_text=rft,
                 _scope_text_for=lambda s: text, os=os)

    def test_behavior(self):
        fn = pkg_fn("gama_core.tools.scope_repo_root", "_scope_repo_root")
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(fn(self.mk(repo=d), "s"), os.path.abspath(d))
            self.assertEqual(fn(self.mk(cwd=d), ""), os.path.abspath(d))
            self.assertEqual(fn(self.mk(repo="ERR", cwd=d), "s"), os.path.abspath(d))
            self.assertEqual(fn(self.mk(repo="/no/such/dir"), "s"), "")
            self.assertEqual(fn(self.mk(cwd=d), "swe-abc"), "")
            self.assertEqual(fn(self.mk(repo=d), "swe-abc"), os.path.abspath(d))
            self.assertEqual(fn(self.mk(cwd=d), "swebench-nonexistent__x-1"), "")
            h = self.mk(cwd=d)
            h._scope_text_for = lambda s: 1 / 0
            self.assertEqual(fn(h, "s"), "")


class TestSessClaimNew(unittest.TestCase):
    def mk(self, iso=True, admin=False, eph=None, owner=None, sessions=None):
        claims = []
        h = H(SESSIONS=sessions if sessions is not None else {}, SESSIONS_LOCK=threading.Lock(),
              _eph_token=lambda t: eph, _sess_isolation_on=lambda: iso,
              _sess_owner_claim=lambda s, t: claims.append((s, t)), _sess_owner_ok=lambda s, t: owner,
              _token_admin_ok=lambda t: admin)
        h.claims = claims
        return h

    def test_behavior(self):
        fn = pkg_fn("gama_core.sessions.sess_claim_new", "_sess_claim_new")
        self.assertTrue(fn(self.mk(iso=False), "s", "t"))
        self.assertTrue(fn(self.mk(), "", "t"))
        self.assertTrue(fn(self.mk(admin=True), "s", "t"))
        self.assertTrue(fn(self.mk(eph={"sid": ""}), "s", "t"))
        self.assertTrue(fn(self.mk(eph={"sid": "s"}), "s", "t"))
        self.assertFalse(fn(self.mk(eph={"sid": "other"}), "s", "t"))
        self.assertTrue(fn(self.mk(owner=True), "s", "t"))
        self.assertFalse(fn(self.mk(owner=False), "s", "t"))
        h = self.mk(sessions={"s": [1]})
        self.assertFalse(fn(h, "s", "t"))
        self.assertEqual(h.claims, [])
        h = self.mk()
        self.assertTrue(fn(h, "s", "t"))
        self.assertEqual(h.claims, [("s", "t")])

    def test_error_denies(self):
        fn = pkg_fn("gama_core.sessions.sess_claim_new", "_sess_claim_new")
        h = self.mk()
        h._token_admin_ok = lambda t: 1 / 0
        self.assertFalse(fn(h, "s", "t"))


class TestStashRestoreAll(unittest.TestCase):
    def mk(self, dirs, run):
        logs = []
        h = H(_STASH_DIRS=dict(dirs), _STASH_LOCK=threading.Lock(), log=lambda *a: logs.append(a),
              os=os, subprocess=types.SimpleNamespace(run=run))
        h.logs = logs
        return h

    def test_pops_when_clean(self):
        fn = pkg_fn("gama_core.tools.stash_restore_all", "_stash_restore_all")
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, ".git"))
            cmds = []
            R = types.SimpleNamespace

            def run(cmd, **k):
                cmds.append(cmd[1:3])
                if cmd[1] == "stash" and cmd[2] == "list":
                    return R(returncode=0, stdout="stash@{0}", stderr="")
                if cmd[1] == "status":
                    n = sum(1 for c in cmds if c[0] == "status")
                    return R(returncode=0, stdout="" if n == 1 else " M a\n", stderr="")
                return R(returncode=0, stdout="", stderr="")
            h = self.mk({d: 1}, run)
            self.assertEqual(fn(h), [d])
            self.assertIn(["stash", "pop"], cmds)
            self.assertEqual(h._STASH_DIRS, {})

    def test_dirty_nogit_nostash_and_failure(self):
        fn = pkg_fn("gama_core.tools.stash_restore_all", "_stash_restore_all")
        with tempfile.TemporaryDirectory() as d:
            nogit = os.path.join(d, "n")
            os.mkdir(nogit)
            g1 = os.path.join(d, "g1")
            g2 = os.path.join(d, "g2")
            g3 = os.path.join(d, "g3")
            for g in (g1, g2, g3):
                os.makedirs(os.path.join(g, ".git"))
            cmds = []
            R = types.SimpleNamespace

            def run(cmd, cwd=None, **k):
                cmds.append((os.path.basename(cwd), cmd[1], cmd[2] if len(cmd) > 2 else ""))
                if cmd[1] == "status":
                    return R(returncode=0, stdout=" M x\n" if cwd == g1 else "", stderr="")
                if cmd[1] == "stash" and cmd[2] == "list":
                    return R(returncode=0, stdout="" if cwd == g2 else "stash@{0}", stderr="")
                return R(returncode=1, stdout="", stderr="conflict")
            h = self.mk({nogit: 1, g1: 1, g2: 1, g3: 1}, run)
            self.assertEqual(fn(h), [])
            self.assertFalse(any(c[0] == "n" for c in cmds))
            self.assertFalse(any(c[0] == "g1" and c[1] == "stash" for c in cmds))
            self.assertFalse(any(c[0] == "g2" and c[2] == "pop" for c in cmds))
            self.assertTrue(any(c[0] == "g3" and c[2] == "pop" for c in cmds))
            self.assertTrue(any("NIJE uspio" in a[0] for a in h.logs))

    def test_exception_in_run_logged_and_lock_failure(self):
        fn = pkg_fn("gama_core.tools.stash_restore_all", "_stash_restore_all")
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, ".git"))
            h = self.mk({d: 1}, lambda *a, **k: 1 / 0)
            self.assertEqual(fn(h), [])
            self.assertTrue(h.logs)
        h = self.mk({}, None)
        h._STASH_DIRS = None
        self.assertEqual(fn(h), [])


class TestStatuslineRender(unittest.TestCase):
    def mk(self, ext=False, toks=42, model="m1"):
        return H(CONFIG={"model": "cfg"}, _context_window=lambda m: 1000,
                 _external_profile=lambda: ext, _hist_tokens=lambda msgs: toks,
                 _sess_deque=lambda sid: [1, 2], _sess_model_get=lambda s: model,
                 _slash_model_get=lambda s: "")

    def run_with(self, render, h, *a, **k):
        fn = pkg_fn("gama_core.text.statusline_render", "_statusline_render")
        mod = types.SimpleNamespace(render=render)
        with mock.patch.dict(sys.modules, {"gama_statusline": mod}):
            return fn(h, *a, **k)

    def test_behavior(self):
        states = []

        def render(state, style):
            states.append((state, style))
            return "a | fleet x | b"
        self.assertEqual(self.run_with(render, self.mk(), "s"), "a | fleet x | b")
        st, style = states[0]
        self.assertEqual((st["model"], st["messages"], st["tokens"], st["context"], style),
                         ("m1", 2, 42, 1000, "concise"))
        self.assertEqual(self.run_with(render, self.mk(ext=True), "s"), "a | b")
        self.run_with(render, self.mk(), "s", tokens=7, elapsed_s=1.5, cost_usd=0.25)
        st = states[-1][0]
        self.assertEqual((st["tokens"], st["elapsed_s"], st["cost_usd"]), (7, 1.5, 0.25))
        self.run_with(render, self.mk(model=""), "s", tokens="bad")
        st = states[-1][0]
        self.assertEqual((st["model"], st["tokens"]), ("cfg", 42))

    def test_dict_result_and_errors(self):
        self.assertEqual(self.run_with(lambda s, y: {"text": "T"}, self.mk(), "s"), "T")
        self.assertEqual(self.run_with(lambda s, y: {"statusline": "S"}, self.mk(), "s"), "S")
        self.assertEqual(self.run_with(lambda s, y: 5, self.mk(), "s"), "")
        self.assertEqual(self.run_with(lambda s, y: 1 / 0, self.mk(), "s"), "")

    def test_missing_module_returns_empty(self):
        fn = pkg_fn("gama_core.text.statusline_render", "_statusline_render")
        with mock.patch.dict(sys.modules, {"gama_statusline": None}):
            self.assertEqual(fn(self.mk(), "s"), "")


class TestSystemStateBlock(unittest.TestCase):
    def mk(self, **kw):
        d = dict(TOOLS=[1, 2, 3], WORKDIR="/wd", _cwd_effective=lambda: "/cwd", _profile=lambda: "prof",
                 os=os, time=time)
        d.update(kw)
        return H(**d)

    def test_content(self):
        fn = pkg_fn("gama_core.text.system_state_block", "_system_state_block")
        s = fn(self.mk())
        self.assertIn("SYSTEM_STATE_V1", s)
        self.assertIn("TOOL_DISCIPLINE_V1", s)
        self.assertIn("cwd=/cwd", s)
        self.assertIn("profil=prof", s)
        self.assertIn("alata=3", s)
        self.assertTrue(s.startswith("\n\n"))
        self.assertRegex(s, r"datum=\d{4}-\d\d-\d\d")

    def test_fallbacks(self):
        fn = pkg_fn("gama_core.text.system_state_block", "_system_state_block")
        s = fn(self.mk(_cwd_effective=lambda: 1 / 0, TOOLS=None, _profile=lambda: 1 / 0))
        self.assertIn("cwd=/wd", s)
        self.assertIn("alata=0", s)
        self.assertIn("profil=?", s)
        s = fn(self.mk(_cwd_effective=lambda: ""))
        self.assertIn("cwd=%s" % os.getcwd()[:160], s)
        s = fn(self.mk(_profile=lambda: "p" * 40))
        self.assertIn("profil=" + "p" * 16 + ";", s)


class TestTestGate(unittest.TestCase):
    def mk(self, mode="warn", evidence=False):
        logs = []
        h = H(_GATE_CODE_RE=re.compile(r"(?i)napravi|fix"), _GATE_EXT_RE=re.compile(r"\.py\b"),
              _gate_fail=lambda out, why: out.__setitem__("fail", why), _gate_mode=lambda k: mode,
              _gate_test_evidence=lambda out: evidence, _gate_traj_json=lambda out: str(out.get("trajectory")),
              log=lambda *a: logs.append(a))
        h.logs = logs
        return h

    def test_behavior(self):
        fn = pkg_fn("gama_core.validation.test_gate", "_test_gate")
        out = {"ok": True}
        self.assertIsNone(fn(self.mk("off"), "napravi a.py", out))
        self.assertEqual(out, {"ok": True})
        out = {"ok": False}
        fn(self.mk(), "napravi a.py", out)
        self.assertNotIn("test_gate", out)
        fn(self.mk(), "napravi a.py", "notdict")
        out = {"ok": True}
        fn(self.mk(), "hello", out)
        self.assertNotIn("test_gate", out)
        out = {"ok": True}
        fn(self.mk(), "napravi nesto", out)
        self.assertEqual((out["test_gate"], out["test_evidence"]), ("skipped", None))
        out = {"ok": True, "trajectory": ["a.py"]}
        fn(self.mk(evidence=True), "fix", out)
        self.assertEqual((out["test_gate"], out["test_evidence"]), ("pass", True))
        out = {"ok": True, "trajectory": ["a.py"], "say": "x"}
        h = self.mk("warn")
        fn(h, "fix", out)
        self.assertEqual((out["test_gate"], out["test_evidence"], out["ok"]), ("warn", False, True))
        self.assertTrue(h.logs)
        out = {"ok": True, "trajectory": ["a.py"], "say": "x"}
        fn(self.mk("enforce"), "fix", out)
        self.assertFalse(out["ok"])
        self.assertEqual(out["fail"], "test_failed")
        self.assertIn("Test gate", out["say"])

    def test_error_logged_not_raised(self):
        fn = pkg_fn("gama_core.validation.test_gate", "_test_gate")
        h = self.mk()
        h._gate_mode = lambda k: 1 / 0
        self.assertIsNone(fn(h, "t", {}))
        self.assertIn("skip", h.logs[0][0])


class TestUndoPersistAdd(unittest.TestCase):
    def test_behavior(self):
        fn = pkg_fn("gama_core.storage.undo_persist_add", "_undo_persist_add")
        with tempfile.TemporaryDirectory() as d:
            fp = os.path.join(d, "u.json")

            def ow(p, data):
                Path(p).write_text(data, encoding="utf-8")
            h = H(_UNDO_MAX_CHARS=10, _undo_file=lambda sid: fp, _undo_open_write=ow,
                  json=json, os=os, time=time)
            fn(h, "s", "/p", "abc")
            items = json.loads(Path(fp).read_text())
            self.assertEqual(items[0]["path"], "/p")
            self.assertEqual(items[0]["before"], "abc")
            self.assertNotIn("after", items[0])
            self.assertNotIn("truncated", items[0])
            fn(h, "s", "/p", None, after="xyz")
            items = json.loads(Path(fp).read_text())
            self.assertEqual(items[1]["before"], "")
            self.assertEqual(items[1]["after"], "xyz")
            fn(h, "s", "/p", "a" * 10)
            self.assertNotIn("truncated", json.loads(Path(fp).read_text())[-1])
            fn(h, "s", "/p", "a" * 11)
            rec = json.loads(Path(fp).read_text())[-1]
            self.assertTrue(rec["truncated"])
            self.assertEqual((rec["size"], len(rec["before"])), (11, 10))
            fn(h, "s", "/p", "b", after="z" * 25)
            rec = json.loads(Path(fp).read_text())[-1]
            self.assertEqual((rec["size"], len(rec["after"])), (25, 10))

    def test_cap_20_corrupt_and_errors(self):
        fn = pkg_fn("gama_core.storage.undo_persist_add", "_undo_persist_add")
        with tempfile.TemporaryDirectory() as d:
            fp = os.path.join(d, "u.json")
            Path(fp).write_text("{corrupt", encoding="utf-8")
            h = H(_UNDO_MAX_CHARS=100, _undo_file=lambda sid: fp,
                  _undo_open_write=lambda p, data: Path(p).write_text(data, encoding="utf-8"),
                  json=json, os=os, time=time)
            for i in range(25):
                fn(h, "s", "/p%d" % i, "b")
            items = json.loads(Path(fp).read_text())
            self.assertEqual(len(items), 20)
            self.assertEqual(items[-1]["path"], "/p24")
            self.assertEqual(items[0]["path"], "/p5")
            h._undo_open_write = lambda p, d_: 1 / 0
            self.assertIsNone(fn(h, "s", "/x", "b"))


if __name__ == "__main__":
    unittest.main()
