"""Batch 113 group B: wrapper forwarding (static, via AST) + package function behavior with fakes/temp dirs."""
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

SPECS = {
    "_daily_spend": "gama_core.runtime.daily_spend",
    "_docs_gen": "gama_core.tools.docs_gen",
    "_dump_threads": "gama_core.runtime.dump_threads",
    "_evlog_append": "gama_core.storage.evlog_append",
    "_exit_plan": "gama_core.agent.exit_plan",
    "_false_success_guard": "gama_core.validation.false_success_guard",
    "_feedback_add": "gama_core.runtime.feedback_add",
    "_fleet_hc_inner": "gama_core.integrations.fleet_hc_inner",
    "_free_llm_post": "gama_core.llm.free_llm_post",
    "_fs_deny_name": "gama_core.security.fs_deny_name",
    "_git_default_repo": "gama_core.tools.git_default_repo",
    "_global_fact_add": "gama_core.memory.global_fact_add",
    "_hooks_admin": "gama_core.hooks.hooks_admin",
    "_intent_plan": "gama_core.agent.intent_plan",
    "_local_mem_grep": "gama_core.memory.local_mem_grep",
}


def fn(name):
    return getattr(import_module(SPECS[name]), name)


def H(**kw):
    return types.SimpleNamespace(**kw)


def top_def(name):
    for n in HARNESS_TREE.body:
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return n
    raise AssertionError("wrapper not found: " + name)


class TestWrappers(unittest.TestCase):
    def test_import_lines_present(self):
        for name, mod in SPECS.items():
            self.assertIn("from %s import %s as %s_core" % (mod, name, name), HARNESS_SRC, name)

    def test_wrapper_forwarding_and_defaults(self):
        for name in SPECS:
            src = ast.get_source_segment(HARNESS_SRC, top_def(name))
            calls = []
            ns = {"sys": types.SimpleNamespace(modules={"__main__": "HARNESS"}), "__name__": "__main__"}
            ns[name + "_core"] = lambda *a, _n=name, **k: calls.append((_n, a, k)) or "R"
            exec(compile(src, "<w>", "exec"), ns)
            w = ns[name]
            pparams = list(inspect.signature(fn(name)).parameters.values())[1:]
            wparams = list(inspect.signature(w).parameters.values())
            self.assertEqual([p.name for p in pparams], [p.name for p in wparams], name)
            self.assertEqual([p.default for p in pparams], [p.default for p in wparams], name)
            n_req = sum(1 for p in pparams if p.default is inspect.Parameter.empty)
            self.assertEqual(w(*range(n_req)), "R")
            _, a, k = calls[-1]
            self.assertEqual(a[0], "HARNESS", name)
            self.assertEqual(list(a[1:]), list(range(n_req)), name)
            for p in pparams[n_req:]:
                if p.name in k:
                    self.assertEqual(k[p.name], p.default, name)

    def test_wrapper_passes_overrides(self):
        cases = {
            "_daily_spend": ((), {"force": True}, ("HM",), {"force": True}),
            "_dump_threads": (("/x",), {}, ("HM",), {"path": "/x"}),
            "_fleet_hc_inner": (("n", "c"), {"timeout": 7}, ("HM", "n", "c"), {"timeout": 7}),
            "_hooks_admin": (("test",), {"name": "t", "extra": {"a": 1}}, ("HM",),
                             {"action": "test", "name": "t", "extra": {"a": 1}}),
            "_intent_plan": (("txt", "s"), {}, ("HM",), {"text": "txt", "sid": "s"}),
            "_local_mem_grep": (("q",), {"limit": 2, "budget_s": 1.5}, ("HM", "q"),
                                {"limit": 2, "budget_s": 1.5}),
            "_exit_plan": (({"plan": "p"},), {}, ("HM",), {"args": {"plan": "p"}}),
        }
        for name, (a, k, ea, ek) in cases.items():
            calls = []
            ns = {"sys": types.SimpleNamespace(modules={"__main__": "HM"}), "__name__": "__main__",
                  name + "_core": lambda *x, **y: calls.append((x, y)) or 1}
            exec(ast.get_source_segment(HARNESS_SRC, top_def(name)), ns)
            ns[name](*a, **k)
            self.assertEqual(calls[-1], (ea, ek), name)

    def test_no_try_fast_wrappers_in_group(self):
        self.assertFalse([n for n in SPECS if n.startswith("try_fast_")])

    def test_external_profile_gate_lives_at_call_site(self):
        src = HARNESS_SRC + "\n" + (ROOT / "gama_core" / "web" / "post_impl.py").read_text(encoding="utf-8")
        self.assertRegex(src, r"if \(not _external_profile\(\)\) and out is None and \(not _fastpath_explicit_off\(\)\)")


class TestSignatures(unittest.TestCase):
    def test_defaults(self):
        def d(n):
            return {k: v.default for k, v in inspect.signature(fn(n)).parameters.items()}
        self.assertEqual(d("_daily_spend")["force"], False)
        self.assertIsNone(d("_dump_threads")["path"])
        self.assertEqual(d("_fleet_hc_inner")["timeout"], 120)
        self.assertEqual(d("_hooks_admin")["action"], "list")
        self.assertEqual(d("_hooks_admin")["name"], "")
        self.assertIsNone(d("_hooks_admin")["extra"])
        self.assertIsNone(d("_intent_plan")["text"])
        self.assertEqual(d("_local_mem_grep")["limit"], 5)
        self.assertIsNone(d("_local_mem_grep")["budget_s"])
        self.assertIsNone(d("_exit_plan")["args"])

    def test_bad_harness_eager_attribute_error(self):
        calls = {
            "_daily_spend": (), "_docs_gen": ({},), "_dump_threads": (), "_evlog_append": ("s", {}),
            "_exit_plan": (), "_false_success_guard": ("t", {}), "_feedback_add": ({},),
            "_fleet_hc_inner": ("n", "c"), "_free_llm_post": ("u", {}, {}, 1), "_fs_deny_name": ("x",),
            "_git_default_repo": (), "_global_fact_add": ("f",), "_hooks_admin": (),
            "_intent_plan": (), "_local_mem_grep": ("q",),
        }
        for name, a in calls.items():
            with self.assertRaises(AttributeError, msg=name):
                fn(name)(H(), *a)


class TestDailySpend(unittest.TestCase):
    def _h(self, root, cache):
        return H(_DAILY_CACHE=cache, _bench_sid_has=lambda s: s == "bench", _data_root=lambda: root,
                 json=json, os=os, time=time)

    def test_sum_and_filters(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "out"))
            now = time.time()
            rows = [{"ts": now, "add_usd": 1.5}, {"ts": now, "usd": 0.5}, {"ts": now, "cost": 1},
                    {"ts": now, "sid": "bench", "add_usd": 99}, {"ts": 1, "add_usd": 50}]
            with open(os.path.join(d, "out", "cost.jsonl"), "w") as f:
                f.write("\n".join(json.dumps(r) for r in rows) + "\nnot json\n")
            c = {"ts": 0, "usd": 0}
            h = self._h(d, c)
            fd = fn("_daily_spend")
            first = fd(h, force=True)
            self.assertAlmostEqual(first, 3.0)
            self.assertAlmostEqual(c["usd"], 3.0)
            os.remove(os.path.join(d, "out", "cost.jsonl"))
            self.assertAlmostEqual(fd(h), 3.0)  # cached within 30s
            self.assertEqual(fd(h, force=True), 0.0)

    def test_errors_return_zero(self):
        h = self._h("/nonexistent_zz", {"ts": 0, "usd": 0})
        self.assertEqual(fn("_daily_spend")(h, force=True), 0.0)

        def boom():
            raise RuntimeError("x")
        h._data_root = boom
        self.assertEqual(fn("_daily_spend")(h, force=True), 0.0)


class TestDocsGen(unittest.TestCase):
    def _h(self, d, reply, **kw):
        def ok(p, create=False):
            return p if p and os.path.abspath(p).startswith(d) else ""
        base = dict(_fs_deny_name=lambda p: False, _fs_ok=ok,
                    _nt_in_roots=lambda p: p if p and os.path.abspath(p).startswith(d) else "",
                    _re=re, llm_chat=lambda msgs, timeout=0: {"message": {"content": reply}}, os=os)
        base.update(kw)
        return H(**base)

    def test_success_strips_fence_and_exists_guard(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "mod.py")
            open(src, "w").write("def f(): pass\n")
            body = "# mod\n" + "x" * 60
            h = self._h(d, "```markdown\n%s\n```" % body)
            r = fn("_docs_gen")(h, {"path": src})
            self.assertTrue(r["ok"], r)
            out = os.path.join(d, "docs_mod.md")
            self.assertEqual(r["file"], out)
            self.assertEqual(open(out).read(), body + "\n")
            r2 = fn("_docs_gen")(h, {"path": src})
            self.assertFalse(r2["ok"])
            self.assertIn("overwrite", r2["err"])
            self.assertTrue(fn("_docs_gen")(h, {"path": src, "overwrite": True})["ok"])

    def test_negative(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "m.py")
            open(src, "w").write("x=1")
            f = fn("_docs_gen")
            self.assertFalse(f(self._h(d, "x" * 50), None)["ok"])
            self.assertFalse(f(self._h(d, "x" * 50), {"path": os.path.join(d, "no.py")})["ok"])
            self.assertFalse(f(self._h(d, "x" * 50, _fs_deny_name=lambda p: True), {"path": src})["ok"])
            r = f(self._h(d, "short"), {"path": src})
            self.assertFalse(r["ok"])
            self.assertIn("did not return", r["err"])
            r = f(self._h(d, "x" * 50), {"path": src, "out": src, "overwrite": True})
            self.assertEqual(r["err"], "out is not allowed")
            h = self._h(d, "x", llm_chat=mock.Mock(side_effect=RuntimeError("boom")))
            self.assertIn("docs_gen: boom", f(h, {"path": src})["err"])


class TestDumpThreads(unittest.TestCase):
    def _h(self, d):
        return H(_HANG_DUMP_DIR=d, _REQ_ACTIVE={"a": 1, "b": 2}, _REQ_LOCK=threading.Lock(),
                 os=os, sys=sys, threading=threading, time=time)

    def test_writes_dump(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "dump.txt")
            self.assertEqual(fn("_dump_threads")(self._h(d), p), p)
            txt = open(p).read()
            self.assertIn("GAMA HANG DUMP", txt)
            self.assertIn("active_requests=2", txt)
            self.assertIn("Thread MainThread", txt)
            self.assertEqual([f for f in os.listdir(d) if ".tmp" in f], [])

    def test_default_path_and_failure(self):
        with tempfile.TemporaryDirectory() as d:
            p = fn("_dump_threads")(self._h(d))
            self.assertTrue(os.path.basename(p).startswith("gama_hang_"))
            self.assertTrue(os.path.isfile(p))
        self.assertIsNone(fn("_dump_threads")(self._h("/nonexistent_zz/a"), None))

    def test_bad_lock_reports_minus_one(self):
        with tempfile.TemporaryDirectory() as d:
            h = self._h(d)
            h._REQ_LOCK = object()
            p = fn("_dump_threads")(h, os.path.join(d, "x.txt"))
            self.assertIn("active_requests=-1", open(p).read())


class TestEvlogAppend(unittest.TestCase):
    def _h(self, d):
        return H(_EV_LOG_DIR=d, _EV_LOG_LOCK=threading.Lock(), _EV_LOG_TYPES={"tool", "done"},
                 _evlog_path=lambda sid: os.path.join(d, sid + ".jsonl"),
                 _secret_scrub=lambda s: s.replace("SECRET", "***"),
                 _sid_ok=lambda s: bool(re.match(r"^[A-Za-z0-9_-]+$", s)),
                 _stream_strip=lambda x: dict(x), json=json, os=os, time=time)

    def test_append_scrub(self):
        with tempfile.TemporaryDirectory() as d:
            h = self._h(os.path.join(d, "ev"))
            fn("_evlog_append")(h, "s1", {"type": "tool", "sid": "other", "v": "SECRET"})
            fn("_evlog_append")(h, "s1", {"type": "done"})
            lines = open(os.path.join(d, "ev", "s1.jsonl")).read().splitlines()
            self.assertEqual(len(lines), 2)
            r = json.loads(lines[0])
            self.assertEqual((r["type"], r["sid"], r["v"]), ("tool", "s1", "***"))
            self.assertIsInstance(r["ts"], int)
            self.assertEqual(os.stat(os.path.join(d, "ev", "s1.jsonl")).st_mode & 0o777, 0o600)

    def test_ignored_inputs(self):
        with tempfile.TemporaryDirectory() as d:
            h = self._h(os.path.join(d, "ev"))
            f = fn("_evlog_append")
            f(h, "", {"type": "tool"})
            f(h, "bad/sid", {"type": "tool"})
            f(h, "s", "notdict")
            f(h, "s", {"type": "other"})
            self.assertFalse(os.path.exists(os.path.join(d, "ev")))

    def test_truncate_and_rotate(self):
        with tempfile.TemporaryDirectory() as d:
            h = self._h(d)
            fn("_evlog_append")(h, "s", {"type": "tool", "v": "a" * 20000})
            self.assertLessEqual(len(open(os.path.join(d, "s.jsonl")).read().strip()), 12000)
            fp = os.path.join(d, "r.jsonl")
            with open(fp, "w") as f:
                for i in range(3000):
                    f.write("x" * 800 + "\n")
            fn("_evlog_append")(h, "r", {"type": "tool"})
            self.assertEqual(len(open(fp).read().splitlines()), 1500)

    def test_exception_swallowed(self):
        h = self._h("/x")
        h._stream_strip = mock.Mock(side_effect=RuntimeError)
        self.assertIsNone(fn("_evlog_append")(h, "s", {"type": "tool"}))


class TestExitPlan(unittest.TestCase):
    def _h(self, d, rec=None, mk=None):
        made = []

        def make(sid, txt):
            made.append((sid, txt))
            return mk if mk is not None else {"ok": True, "plan_id": "p1", "path": os.path.join(d, "p1.md")}
        return H(_cur_sid_now=lambda: "cursid", _plan_current=lambda sid: rec, _plan_id_ok=lambda p: bool(p),
                 _plan_make=make, _re=re, os=os), made

    def test_create_and_write_section(self):
        with tempfile.TemporaryDirectory() as d:
            h, made = self._h(d)
            path = os.path.join(d, "p1.md")
            open(path, "w").write("# Plan\n")
            r = fn("_exit_plan")(h, {"plan": "do it"})
            self.assertEqual(made, [("cursid", "do it")])
            self.assertTrue(r["ok"] and r["needs_approval"] and r["approval_required"])
            self.assertEqual((r["plan_id"], r["plan_path"], r["mode"]), ("p1", path, "plan"))
            self.assertIn("/plan/p1/build", r["say"])
            self.assertIn("## Predlozeni plan (model)\n\ndo it", open(path).read())
            h2, made2 = self._h(d, rec={"plan_id": "p1", "path": path})
            fn("_exit_plan")(h2, {"text": "new"})
            self.assertEqual(made2, [])
            txt = open(path).read()
            self.assertIn("new", txt)
            self.assertNotIn("do it", txt)
            self.assertEqual(txt.count("## Predlozeni plan (model)"), 1)

    def test_default_text_and_failure(self):
        with tempfile.TemporaryDirectory() as d:
            h, made = self._h(d)
            fn("_exit_plan")(h)
            self.assertEqual(made[0][1], "Plan proposed by model")
            h, _ = self._h(d, mk={"ok": False, "err": "nope"})
            self.assertEqual(fn("_exit_plan")(h, "notdict"), {"ok": False, "err": "nope"})
            h, _ = self._h(d)
            h._plan_make = lambda s, t: None
            self.assertEqual(fn("_exit_plan")(h, {})["err"], "plan create failed")

    def test_sid_fallback_on_error(self):
        with tempfile.TemporaryDirectory() as d:
            h, made = self._h(d)
            h._cur_sid_now = mock.Mock(side_effect=RuntimeError)
            fn("_exit_plan")(h, {"sid": "given"})
            self.assertEqual(made[0][0], "given")


class TestFalseSuccessGuard(unittest.TestCase):
    def _h(self, coding=True, executed=False, logs=None):
        logs = logs if logs is not None else []
        return H(_coding_task_intent=lambda t: coding, _coding_tool_executed=lambda o: executed,
                 _re=re, log=logs.append, os=os)

    def test_flags_false_success(self):
        logs = []
        out = {"ok": True, "say": "Gotovo."}
        r = fn("_false_success_guard")(self._h(logs=logs), "popravi bug", out)
        self.assertIs(r, out)
        self.assertFalse(r["ok"])
        self.assertFalse(r["verified"])
        self.assertEqual(r["false_success_guard"], "FALSE_SUCCESS_GUARD_V1")
        self.assertEqual(r["verify"], {"verdict": "failed", "reason": "coding_without_execution"})
        self.assertEqual(len(logs), 1)

    def test_passthrough_cases(self):
        f = fn("_false_success_guard")
        for out in ({"ok": False}, {"ok": True, "fastpath": "sisters_parallel"},
                    {"ok": True, "delegated": True}, {"ok": True, "say": "see ```x```"},
                    {"ok": True, "say": "edited /tmp/a/b.py"}):
            o = dict(out)
            self.assertEqual(f(self._h(), "t", o), out)
        self.assertEqual(f(self._h(coding=False), "t", {"ok": True}), {"ok": True})
        self.assertEqual(f(self._h(executed=True), "t", {"ok": True}), {"ok": True})
        self.assertEqual(f(self._h(), "t", "str"), "str")
        self.assertIsNone(f(self._h(), "t", None))

    def test_existing_file_passes(self):
        with tempfile.NamedTemporaryFile() as tf:
            o = {"ok": True, "files": [tf.name]}
            self.assertTrue(fn("_false_success_guard")(self._h(), "t", o)["ok"])
            o = {"ok": True, "file": tf.name}
            self.assertTrue(fn("_false_success_guard")(self._h(), "t", o)["ok"])
        o = {"ok": True, "file": "/nonexistent_zz/q"}
        self.assertFalse(fn("_false_success_guard")(self._h(), "t", o)["ok"])

    def test_existing_verify_dict_kept(self):
        o = {"ok": True, "verify": {"x": 1}}
        r = fn("_false_success_guard")(self._h(), "t", o)
        self.assertEqual(r["verify"]["x"], 1)
        self.assertEqual(r["verify"]["verdict"], "failed")

    def test_intent_exception_returns_out(self):
        h = self._h()
        h._coding_task_intent = mock.Mock(side_effect=RuntimeError)
        o = {"ok": True}
        self.assertIs(fn("_false_success_guard")(h, "t", o), o)


class TestFeedbackAdd(unittest.TestCase):
    def _h(self, path, mx=5):
        return H(FEEDBACK_PATH=path, _FEEDBACK_KINDS=("code_accept", "code_reject", "edit"),
                 _FEEDBACK_LOCK=threading.Lock(), _FEEDBACK_MAX=mx, json=json, os=os, time=time)

    def test_add_and_trim(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "sub", "fb.jsonl")
            h = self._h(p, mx=3)
            f = fn("_feedback_add")
            for i in range(5):
                r = f(h, {"kind": "edit", "sid": "s%d" % i, "tool": "t", "path": "/a", "detail": 7})
                self.assertTrue(r["ok"])
            self.assertEqual(r["count"], 3)
            recs = [json.loads(ln) for ln in open(p)]
            self.assertEqual([x["sid"] for x in recs], ["s2", "s3", "s4"])
            self.assertEqual(recs[0]["path"], "/a")
            self.assertEqual(recs[0]["detail"], "7")

    def test_validation_and_truncation(self):
        with tempfile.TemporaryDirectory() as d:
            h = self._h(os.path.join(d, "fb.jsonl"))
            f = fn("_feedback_add")
            self.assertIn("kind must be", f(h, {"kind": "bad", "sid": "s"})["err"])
            self.assertEqual(f(h, {"kind": "edit"})["err"], "sid is required")
            self.assertFalse(f(h, None)["ok"])
            f(h, {"kind": "edit", "sid": "s" * 300, "tool": "t" * 300, "detail": "d" * 5000})
            rec = json.loads(open(h.FEEDBACK_PATH).read())
            self.assertEqual((len(rec["sid"]), len(rec["tool"]), len(rec["detail"])), (160, 120, 2000))
            self.assertNotIn("path", rec)

    def test_write_error(self):
        with tempfile.TemporaryDirectory() as d:
            blocker = os.path.join(d, "f")
            open(blocker, "w").write("x")
            h = self._h(os.path.join(blocker, "x", "fb.jsonl"))
            r = fn("_feedback_add")(h, {"kind": "edit", "sid": "s"})
            self.assertFalse(r["ok"])
            self.assertIn("feedback write", r["err"])


class TestFleetHcInner(unittest.TestCase):
    def _h(self, local=False, hc=None, direct=None, requests="unset", config=None):
        return H(CONFIG=config or {}, _direct_hc_node=lambda n, c, t: direct,
                 _is_local_target=lambda n: local, hc=hc or (lambda c, timeout=0: {"ok": True}),
                 os=os, requests=requests)

    def test_local(self):
        f = fn("_fleet_hc_inner")
        r = f(self._h(local=True, hc=lambda c, timeout=0: {"ok": True, "x": 1}), "n", "cmd")
        self.assertEqual((r["ok"], r["node"], r["err"]), (True, "n", ""))
        r = f(self._h(local=True, hc=lambda c, timeout=0: {"err": "bad"}), "n", "cmd")
        self.assertFalse(r["ok"])
        self.assertEqual(r["err"], "bad")
        seen = []
        f(self._h(local=True, hc=lambda c, timeout=0: seen.append(timeout) or {}), "n", "c", timeout=9)
        self.assertEqual(seen, [9])

    def test_direct(self):
        f = fn("_fleet_hc_inner")
        r = f(self._h(direct={"ok": True}), "n", "c")
        self.assertTrue(r["ok"])
        self.assertEqual(r["via"], "direct")
        self.assertFalse(f(self._h(direct={"denied": True}), "n", "c")["ok"])
        self.assertFalse(f(self._h(direct={"ok": False}), "n", "c")["ok"])
        self.assertFalse(f(self._h(direct={"err": "e"}), "n", "c")["ok"])

    def test_bridge(self):
        f = fn("_fleet_hc_inner")
        self.assertEqual(f(self._h(requests=None), "n", "c"),
                         {"ok": False, "err": "requests is not installed"})

        def mk(j):
            rq = mock.Mock()
            rq.post.return_value.json.return_value = j
            return rq
        rq = mk({"results": {"n": {"ok": True, "out": "O"}}})
        r = f(self._h(requests=rq, config={"fleet_most": "http://bridge"}), "n", "c", timeout=5)
        self.assertEqual((r["ok"], r["out"]), (True, "O"))
        args, kw = rq.post.call_args
        self.assertEqual(args[0], "http://bridge")
        self.assertEqual(kw["json"]["to"], "n")
        self.assertEqual(kw["timeout"], 5)
        self.assertEqual(f(self._h(requests=mk({"results": {"z": {}}})), "n", "c")["err"], "node_not_in_results")
        r = f(self._h(requests=mk({"ok": True, "out": None})), "n", "c")
        self.assertTrue(r["ok"])
        r = f(self._h(requests=mk({"results": {"n": {"ok": True, "err": "e"}}})), "n", "c")
        self.assertFalse(r["ok"])
        rq = mock.Mock()
        rq.post.side_effect = RuntimeError("down")
        r = f(self._h(requests=rq), "n", "c")
        self.assertFalse(r["ok"])
        self.assertIn("fleet(n): down", r["err"])
        rq = mk({})
        f(self._h(requests=rq), "n", "c")
        self.assertEqual(rq.post.call_args[0][0], "http://127.0.0.1:7200/fleet")


class TestFreeLlmPost(unittest.TestCase):
    def _h(self, responses, ra=None, sleeps=None, logs=None):
        it = iter(responses)
        sleeps = sleeps if sleeps is not None else []
        return H(_FREE_RATE_ERR="RATE", _FREE_RETRY_DELAYS=(0.8, 2.0),
                 _free_err_code=lambda j: j.get("error") if isinstance(j, dict) else None,
                 _llm_post=lambda *a: next(it), _retry_after_s=lambda r, d: ra(r) if ra else d,
                 log=(logs if logs is not None else []).append, os=os,
                 time=types.SimpleNamespace(sleep=sleeps.append))

    @staticmethod
    def R(code, j=None):
        r = mock.Mock(status_code=code)
        r.json.return_value = j if j is not None else {}
        return r

    def test_success_first(self):
        ok = self.R(200, {"a": 1})
        r = fn("_free_llm_post")(self._h([ok]), "u", {}, {}, 1)
        self.assertIs(r["resp"], ok)
        self.assertEqual(r["json"], {"a": 1})

    def test_retry_then_success(self):
        sl = []
        ok = self.R(200)
        r = fn("_free_llm_post")(self._h([self.R(429), self.R(503), ok], sleeps=sl), "u", {}, {}, 1)
        self.assertIs(r["resp"], ok)
        self.assertEqual(sl, [0.8, 2.0])

    def test_engine_error_in_body_retried(self):
        sl = []
        r = fn("_free_llm_post")(self._h([self.R(200, {"error": "engine"}), self.R(200, {})], sleeps=sl), "u", {}, {}, 1)
        self.assertIn("resp", r)
        self.assertEqual(sl, [0.8])

    def test_exhausted(self):
        sl = []
        r = fn("_free_llm_post")(self._h([self.R(500)] * 3, sleeps=sl), "u", {}, {}, 1)
        self.assertEqual(r, {"err": "RATE", "rate_limited": True, "free": True, "retry_after": 60, "code": 500})
        self.assertEqual(sl, [0.8, 2.0])

    def test_retry_after_cap(self):
        sl = []
        with mock.patch.dict(os.environ, {"GAMA_FREE_RETRY_MAX_SLEEP": "5"}):
            r = fn("_free_llm_post")(self._h([self.R(429)], ra=lambda r: 100, sleeps=sl), "u", {}, {}, 1)
        self.assertEqual(sl, [])
        self.assertEqual(r["retry_after"], 100)
        with mock.patch.dict(os.environ, {"GAMA_FREE_RETRY_MAX_SLEEP": "5"}):
            sl = []
            fn("_free_llm_post")(self._h([self.R(429), self.R(200)], ra=lambda r: 3, sleeps=sl), "u", {}, {}, 1)
        self.assertEqual(sl, [3.0])

    def test_bad_json_and_bad_env(self):
        r = self.R(200)
        r.json.side_effect = ValueError
        out = fn("_free_llm_post")(self._h([r]), "u", {}, {}, 1)
        self.assertEqual(out["json"], {})
        sl = []
        with mock.patch.dict(os.environ, {"GAMA_FREE_RETRY_MAX_SLEEP": "zz"}):
            fn("_free_llm_post")(self._h([self.R(503), self.R(200)], ra=lambda r: 4, sleeps=sl), "u", {}, {}, 1)
        self.assertEqual(sl, [4.0])


class TestFsDenyName(unittest.TestCase):
    def _h(self, abs_=(), seg=("secrets_dir",), name=re.compile(
            r"(?i)^private_|(^|[._-])(token|secret|passwd|password|credentials?|apikey|api_key)s?([._-]|$)")):
        return H(_FS_DENY_ABS=abs_, _FS_DENY_NAME=name, _FS_DENY_SEG=seg, _re=re, os=os)

    def test_denied(self):
        f = fn("_fs_deny_name")
        h = self._h()
        for p in ("/a/.env", "/a/.env.prod", "/a/x.env", "/a/prod.env.local", "/a/id_rsa", "/a/id_rsa.pub",
                  "/a/id_ed25519", "/a/c.pem", "/a/k.key", "/a/v.kdbx", "/a/s.p12", "/a/.netrc",
                  "/a/credentials", "/a/.git-credentials", "/a/secrets.json", "/a/service-account-prod.json",
                  "/a/service_account-x.json", "/a/secret-1.json", "/a/secrets_dir/x.txt",
                  "/a/private_notes.txt", "/a/x.keystore"):
            self.assertTrue(f(h, p), p)

    def test_allowed(self):
        f = fn("_fs_deny_name")
        h = self._h()
        for p in ("/a/readme.md", "/a/environment.txt", "/a/keyboard.py", "/a/config.json", "", None, "/a/secretsfoo.json"):
            self.assertFalse(f(h, p), p)

    def test_abs_prefix_and_realpath(self):
        f = fn("_fs_deny_name")
        h = self._h(abs_=("/etc/shadowdir",))
        self.assertTrue(f(h, "/etc/shadowdir"))
        self.assertTrue(f(h, "/etc/shadowdir/x"))
        self.assertFalse(f(h, "/etc/shadowdirx"))
        with tempfile.TemporaryDirectory() as d:
            real = os.path.join(d, "real")
            os.mkdir(real)
            link = os.path.join(d, "link")
            os.symlink(real, link)
            self.assertTrue(f(self._h(abs_=(os.path.realpath(real),)), os.path.join(link, "f.txt")))

    def test_exception_returns_false(self):
        h = self._h()
        h._FS_DENY_NAME = object()
        self.assertFalse(fn("_fs_deny_name")(h, "/a/b.txt"))


class TestGitDefaultRepo(unittest.TestCase):
    def _h(self, d, wt=None, sidlast=None, sid="s"):
        return H(_GAMAOS_DIR=os.path.join(d, "gamaos"), _GAMA_REPOS_DIR=os.path.join(d, "repos"),
                 _SID_LAST_DIR=sidlast or {}, _WT_TLS=types.SimpleNamespace(**({"dir": wt} if wt else {})),
                 _cur_sid_now=lambda: sid, os=os)

    def test_worktree_wins(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "wt", ".git"))
            self.assertEqual(fn("_git_default_repo")(self._h(d, wt=os.path.join(d, "wt"))), os.path.join(d, "wt"))

    def test_sid_last_dir_and_workspace(self):
        with tempfile.TemporaryDirectory() as d:
            sd = os.path.join(d, "last")
            os.makedirs(os.path.join(sd, ".git"))
            self.assertEqual(fn("_git_default_repo")(self._h(d, sidlast={"s": sd})), sd)
            ws = os.path.join(d, "repos", "workspace")
            os.makedirs(os.path.join(ws, ".git"))
            self.assertEqual(fn("_git_default_repo")(self._h(d)), ws)

    def test_walk_and_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            h = self._h(d)
            self.assertEqual(fn("_git_default_repo")(h), h._GAMAOS_DIR)
            os.makedirs(os.path.join(d, "repos", "other", ".git"))
            self.assertEqual(fn("_git_default_repo")(h), os.path.join(d, "repos", "other"))

    def test_sid_dir_without_git_falls_through(self):
        with tempfile.TemporaryDirectory() as d:
            sd = os.path.join(d, "last")
            os.makedirs(sd)
            h = self._h(d, sidlast={"s": sd})
            self.assertEqual(fn("_git_default_repo")(h), h._GAMAOS_DIR)

    def test_wt_without_git_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "wt"))
            h = self._h(d, wt=os.path.join(d, "wt"))
            self.assertEqual(fn("_git_default_repo")(h), h._GAMAOS_DIR)


class TestGlobalFactAdd(unittest.TestCase):
    def _h(self, path, facts=None):
        return H(_GLOBAL_FACTS=facts if facts is not None else [], _GLOBAL_FACTS_F=path,
                 _GLOBAL_FACTS_LOCK=threading.Lock(), _sid_fact_clean=lambda s: s, json=json, os=os)

    def _run(self, h, fact):
        fake_sess = types.SimpleNamespace(remember=lambda *a, **k: None)
        fake_mem = types.SimpleNamespace(write=lambda *a, **k: None, derive_key=lambda f: "k")
        with mock.patch.dict(sys.modules, {"gama_session": fake_sess, "gama_memory_service": fake_mem}):
            fn("_global_fact_add")(h, fact)

    def test_add_dedup_persist(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "g.json")
            h = self._h(p)
            self._run(h, "  fact one  ")
            self._run(h, "fact one")
            self._run(h, "fact two")
            self.assertEqual(h._GLOBAL_FACTS, ["fact one", "fact two"])
            self.assertEqual(json.load(open(p)), ["fact one", "fact two"])

    def test_merges_disk_and_caps(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "g.json")
            json.dump(["disk%d" % i for i in range(310)], open(p, "w"))
            h = self._h(p, ["mem"])
            self._run(h, "newfact")
            self.assertEqual(len(h._GLOBAL_FACTS), 300)
            self.assertEqual(h._GLOBAL_FACTS[-1], "newfact")

    def test_short_or_empty_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "g.json")
            h = self._h(p)
            for v in ("", "ab", None):
                self._run(h, v)
            self.assertEqual(h._GLOBAL_FACTS, [])
            self.assertFalse(os.path.exists(p))

    def test_truncates_and_corrupt_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "g.json")
            open(p, "w").write("{corrupt")
            h = self._h(p)
            self._run(h, "z" * 900)
            self.assertEqual(len(h._GLOBAL_FACTS[0]), 500)

    def test_write_error_swallowed(self):
        h = self._h("/nonexistent_zz/a/g.json")
        self._run(h, "some fact")
        self.assertEqual(h._GLOBAL_FACTS, ["some fact"])


class TestHooksAdmin(unittest.TestCase):
    def _h(self, **kw):
        cache = {"error": None, "paths": ["/p"]}
        base = dict(HOOKS_FILE="/hf", _HOOKS_CACHE=cache, _HOOKS_STATS={"n": 1}, _HOOK_EVENTS=("PreToolUse", "Stop"),
                    _hooks_load=lambda force=False: {"PreToolUse": [
                        {"matcher": "m", "argv": ["a"], "timeout_s": 3, "on_error": "allow"},
                        {"matcher": "h", "argv": [], "timeout_s": 1, "on_error": "block", "http": "u", "source": "user"}]},
                    _run_hooks=lambda ev, p, tool=None: {"blocked": True, "reason": "r", "ran": 2, "errors": []},
                    _tool_canon=lambda n: n.upper() if n else "")
        base.update(kw)
        return H(**base)

    def test_list(self):
        r = fn("_hooks_admin")(self._h())
        self.assertEqual(r["action"], "list")
        self.assertEqual(r["counts"], {"PreToolUse": 2, "Stop": 0})
        e = r["events"]["PreToolUse"]
        self.assertEqual((e[0]["transport"], e[0]["source"]), ("argv", "workspace"))
        self.assertEqual((e[1]["transport"], e[1]["source"]), ("http", "user"))
        self.assertEqual(r["paths"], ["/p"])
        self.assertEqual(r["stats"], {"n": 1})
        self.assertEqual(fn("_hooks_admin")(self._h(), None)["action"], "list")
        self.assertEqual(fn("_hooks_admin")(self._h(), "weird")["action"], "list")

    def test_reload(self):
        loaded = []
        h = self._h(_hooks_load=lambda force=False: loaded.append(force) or {"Stop": [1, 2]})
        r = fn("_hooks_admin")(h, " RELOAD ")
        self.assertEqual(loaded, [True])
        self.assertTrue(r["ok"])
        self.assertEqual(r["events"], {"Stop": 2})
        self.assertIsNone(r["error"])
        h._HOOKS_CACHE["error"] = "bad"
        r = fn("_hooks_admin")(h, "reload")
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"], "bad")

    def test_test_action(self):
        seen = []
        h = self._h(_run_hooks=lambda ev, p, tool=None: seen.append((ev, p, tool)) or {"blocked": 0, "ran": 1})
        r = fn("_hooks_admin")(h, "test", name="bash", extra={"args": {"k": 1}})
        self.assertTrue(r["ok"])
        self.assertEqual((r["tool"], r["would_block"], r["hooks_run"], r["context"]), ("BASH", False, 1, []))
        self.assertEqual(seen[0][1]["args"], {"k": 1})
        self.assertEqual(seen[0][1]["sid"], "hooks-test")
        fn("_hooks_admin")(h, "test", name="bash", extra={"args": "notdict"})
        self.assertEqual(seen[1][1]["args"], {})
        r = fn("_hooks_admin")(self._h(), "test", name="x")
        self.assertTrue(r["would_block"])
        self.assertEqual(r["reason"], "r")

    def test_test_requires_name(self):
        self.assertEqual(fn("_hooks_admin")(self._h(), "test"), {"ok": False, "err": "test: treba name"})


class TestIntentPlan(unittest.TestCase):
    def _mk(self, plan, **kw):
        def classify(text, sid=""):
            if plan is None:
                raise RuntimeError("x")
            return dict(plan) if isinstance(plan, dict) else plan
        h = H(_intent_get=lambda sid: ("INTENT", sid), _no_limit=lambda: kw.get("nolimit", False),
              _product_desktop=lambda: kw.get("desktop", False), _re=re,
              _superadmin=lambda sid: kw.get("admin", False))
        return h, types.SimpleNamespace(classify=classify)

    def _call(self, h, tp, *a, **k):
        with mock.patch.dict(sys.modules, {"gama_turnplan": tp}):
            return fn("_intent_plan")(h, *a, **k)

    def test_no_text_uses_intent_get(self):
        h, tp = self._mk({})
        self.assertEqual(self._call(h, tp, None, "sid"), ("INTENT", "sid"))
        self.assertEqual(self._call(h, tp), ("INTENT", None))

    def test_plain_classify(self):
        h, tp = self._mk({"kind": "chat"})
        self.assertEqual(self._call(h, tp, "hi", "s"), {"kind": "chat"})

    def test_classify_error_returns_none(self):
        h, tp = self._mk(None)
        self.assertIsNone(self._call(h, tp, "hi"))

    def test_desktop(self):
        h, tp = self._mk({"kind": "code_fix", "allowed_gates": ["x"]}, desktop=True)
        p = self._call(h, tp, "popravi", "s")
        self.assertTrue(p["allow_write"] and p["allow_shell"] and p["needs_repo"])
        self.assertEqual((p["max_llm_calls"], p["max_tool_calls"], p["budget_s"]), (200, 400, 7200))
        self.assertEqual(p["allowed_gates"], sorted({"x", "write_force", "code_work", "no_diff_hard",
                                                     "repro", "judge", "test_tampered"}))
        h, tp = self._mk({"kind": "chat"}, desktop=True)
        p = self._call(h, tp, "hello there", "s")
        self.assertNotIn("allowed_gates", p)
        self.assertNotIn("needs_repo", p)
        p = self._call(h, tp, "see main.py", "s")
        self.assertTrue(p["needs_repo"])

    def test_superadmin_and_nolimit(self):
        for kw in ({"admin": True}, {"nolimit": True}):
            h, tp = self._mk({"kind": "chat"}, **kw)
            p = self._call(h, tp, "hi", "s")
            self.assertTrue(p["allow_write"])
            self.assertNotIn("allowed_gates", p)
        h, tp = self._mk({"artifact": "app"}, admin=True)
        self.assertIn("judge", self._call(h, tp, "hi", "s")["allowed_gates"])

    def test_non_dict_plan_passthrough(self):
        h, tp = self._mk("weird")
        self.assertEqual(self._call(h, tp, "x"), "weird")


class TestLocalMemGrep(unittest.TestCase):
    def _h(self, files, logs=None, clock=None):
        return H(_mem_files=lambda root: files, _mem_root=lambda: "/r",
                 log=(logs if logs is not None else []).append, os=os,
                 time=clock or time)

    def test_hits_and_limit(self):
        with tempfile.TemporaryDirectory() as d:
            a = os.path.join(d, "a.md")
            open(a, "w").write("Hello World\nnothing\nhello again\n  HELLO third  \n")
            h = self._h([a])
            f = fn("_local_mem_grep")
            self.assertEqual(f(h, "hello").splitlines(),
                             ["a.md:1: Hello World", "a.md:3: hello again", "a.md:4: HELLO third"])
            self.assertEqual(f(h, "hello", limit=1), "a.md:1: Hello World")
            self.assertEqual(f(h, "zzz"), "")
            self.assertEqual(f(h, ""), "")
            self.assertEqual(f(h, None), "")

    def test_skips_large_and_missing(self):
        with tempfile.TemporaryDirectory() as d:
            big = os.path.join(d, "big.md")
            open(big, "w").write("needle\n")
            ok = os.path.join(d, "ok.md")
            open(ok, "w").write("needle here\n")
            real = os.path.getsize
            with mock.patch("os.path.getsize", side_effect=lambda p: 3_000_000 if p == big else real(p)):
                r = fn("_local_mem_grep")(self._h([big, os.path.join(d, "missing.md"), ok]), "needle")
            self.assertEqual(r, "ok.md:1: needle here")

    def test_budget_exhausted_logs(self):
        ticks = iter([0.0, 10.0, 10.0, 10.0])
        clock = types.SimpleNamespace(time=lambda: next(ticks))
        logs = []
        r = fn("_local_mem_grep")(self._h(["/nonexistent_a"], logs=logs, clock=clock), "q", budget_s=0.5)
        self.assertEqual(r, "")
        self.assertEqual(len(logs), 1)
        self.assertIn("MEM_SCAN_V2", logs[0])

    def test_bad_budget_env_and_errors(self):
        with tempfile.TemporaryDirectory() as d:
            a = os.path.join(d, "a.md")
            open(a, "w").write("x needle\n")
            with mock.patch.dict(os.environ, {"GAMA_MEM_GREP_BUDGET": "bad"}):
                self.assertEqual(fn("_local_mem_grep")(self._h([a]), "needle"), "a.md:1: x needle")
        h = self._h([])
        h._mem_root = mock.Mock(side_effect=RuntimeError)
        self.assertEqual(fn("_local_mem_grep")(h, "q"), "")

    def test_line_truncated(self):
        with tempfile.TemporaryDirectory() as d:
            a = os.path.join(d, "a.md")
            open(a, "w").write("needle" + "x" * 500 + "\n")
            r = fn("_local_mem_grep")(self._h([a]), "needle")
            self.assertEqual(len(r), len("a.md:1: ") + 220)


if __name__ == "__main__":
    unittest.main()
