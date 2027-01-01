"""Batch 114 group B: wrapper forwarding (static, via AST) + package function behavior with fakes/temp dirs."""
import ast
import contextlib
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
    "_manifest_write": "gama_core.runtime.manifest_write",
    "_missing_claim_paths": "gama_core.validation.missing_claim_paths",
    "_models_health": "gama_core.llm.models_health",
    "_no_progress_update": "gama_core.validation.no_progress_update",
    "_nt4_structured_output": "gama_core.tools.nt4_structured_output",
    "_nt7_dev_run": "gama_core.tools.nt7_dev_run",
    "_owner_active": "gama_core.security.owner_active",
    "_perm_check": "gama_core.security.perm_check",
    "_plugin_maybe_reload": "gama_core.plugins.plugin_maybe_reload",
    "_repo_files_list": "gama_core.tools.repo_files_list",
    "_repo_files_search": "gama_core.tools.repo_files_search",
    "_review_gate": "gama_core.validation.review_gate",
    "_sandbox_level_gate": "gama_core.security.sandbox_level_gate",
    "_shell_policy": "gama_core.security.shell_policy",
    "_todo_write": "gama_core.sessions.todo_write",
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
            ns = {"sys": types.SimpleNamespace(modules={"__main__": "HARNESS"}), "__name__": "__main__",
                  "_REPO_FILES_CAP": 50}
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
            "_models_health": ((5,), {"probe": True}, ("HM",), {"limit": 5, "probe": True}),
            "_no_progress_update": ((1, 2, "n", {}, "r"), {"mutated": True}, ("HM", 1, 2, "n", {}, "r"),
                                    {"mutated": True}),
            "_repo_files_search": (("/r", "q"), {"limit": 7}, ("HM", "/r"), {"q": "q", "limit": 7}),
            "_todo_write": (("s", [1]), {}, ("HM", "s", [1]), {}),
            "_manifest_write": (("s", "t", {}), {}, ("HM", "s", "t", {}), {}),
        }
        for name, (args, kwargs, exp_a, exp_k) in cases.items():
            src = ast.get_source_segment(HARNESS_SRC, top_def(name))
            calls = []
            ns = {"sys": types.SimpleNamespace(modules={"__main__": "HM"}), "__name__": "__main__",
                  "_REPO_FILES_CAP": 50}
            ns[name + "_core"] = lambda *a, **k: calls.append((a, k)) or "R"
            exec(compile(src, "<w>", "exec"), ns)
            ns[name](*args, **kwargs)
            a, k = calls[-1]
            self.assertEqual(a, exp_a, name)
            for kk, vv in exp_k.items():
                self.assertEqual(k.get(kk), vv, name)

    def test_repo_files_search_default_limit_is_50(self):
        p = inspect.signature(fn("_repo_files_search")).parameters["limit"]
        self.assertEqual(p.default, 50)
        self.assertEqual(inspect.signature(fn("_repo_files_search")).parameters["q"].default, "")

    def test_package_signatures(self):
        sig = lambda n: list(inspect.signature(fn(n)).parameters)
        self.assertEqual(sig("_manifest_write"), ["harness", "sid", "text", "out"])
        self.assertEqual(sig("_missing_claim_paths"), ["harness", "user_text", "answer"])
        self.assertEqual(sig("_models_health"), ["harness", "limit", "probe"])
        self.assertEqual(inspect.signature(fn("_models_health")).parameters["limit"].default, 30)
        self.assertIs(inspect.signature(fn("_models_health")).parameters["probe"].default, False)
        self.assertEqual(sig("_no_progress_update"),
                         ["harness", "prev_hash", "streak", "name", "args", "result", "mutated"])
        self.assertIs(inspect.signature(fn("_no_progress_update")).parameters["mutated"].default, False)
        self.assertIsNone(inspect.signature(fn("_owner_active")).parameters["sid"].default)
        self.assertEqual(sig("_plugin_maybe_reload"), ["harness"])
        self.assertEqual(sig("_sandbox_level_gate"), ["harness", "name", "args"])
        self.assertEqual(sig("_shell_policy"), ["harness", "cmd"])
        self.assertEqual(sig("_todo_write"), ["harness", "sid", "items"])
        self.assertEqual(sig("_review_gate"), ["harness", "text", "out"])

    def test_bad_harness_eager_attribute_error(self):
        calls = {
            "_manifest_write": ("s", "t", {}),
            "_missing_claim_paths": ("u", "a"),
            "_models_health": (),
            "_no_progress_update": (None, 0, "n", {}, {}),
            "_nt4_structured_output": ({"prompt": "p"},),
            "_nt7_dev_run": ({},),
            "_owner_active": (),
            "_perm_check": ("s", "t", {}),
            "_plugin_maybe_reload": (),
            "_repo_files_list": ("/x",),
            "_repo_files_search": ("/x",),
            "_review_gate": ("t", {}),
            "_sandbox_level_gate": ("n", {}),
            "_shell_policy": ("ls",),
            "_todo_write": ("s", []),
        }
        for name, a in calls.items():
            with self.assertRaises(AttributeError, msg=name):
                fn(name)(H(), *a)


class TestManifestWrite(unittest.TestCase):
    def _h(self, d, items=None, journal_broken=False):
        class J:
            lock = threading.Lock()
            pass
        j = J()
        j.items = items
        if journal_broken:
            j.lock = None
        return H(DATA_DIR=d, _EDIT_JOURNAL=j, _LAST_MODEL_TL=H(name="tl-model"),
                 _model_canonical=lambda: "canon", json=json, os=os, time=time)

    def test_success(self):
        with tempfile.TemporaryDirectory() as d:
            h = self._h(d, items=[{"path": "a.py"}, {"path": "b.py"}])
            out = {"ok": True, "engine": "e", "steps": 3, "say": "hello",
                   "trajectory": [{"tool": "read"}, {"name": "write"}, "junk"],
                   "usage": {"cost_usd": "0.5"}, "wall_ms": 12}
            name = fn("_manifest_write")(h, "sid1", "x" * 400, out)
            self.assertTrue(name.startswith("man_") and name.endswith(".json"))
            rec = json.loads(Path(d, "out", "manifests", name).read_text(encoding="utf-8"))
            self.assertEqual(len(rec["text"]), 300)
            self.assertTrue(rec["ok"])
            self.assertEqual(rec["tools"], ["read", "write"])
            self.assertEqual(rec["tool_count"], 2)
            self.assertEqual(rec["files"], ["a.py", "b.py"])
            self.assertEqual(rec["cost_usd"], 0.5)
            self.assertEqual(rec["say_len"], 5)
            self.assertEqual(rec["model"], "tl-model")
            self.assertEqual(rec["ms"], 12)
            self.assertEqual(rec["sid"], "sid1")

    def test_model_prefers_out_and_canon_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            h = self._h(d)
            n = fn("_manifest_write")(h, "s", "t", {"model_served": "srv"})
            self.assertEqual(json.loads(Path(d, "out", "manifests", n).read_text())["model"], "srv")
            h._LAST_MODEL_TL = H()
            n = fn("_manifest_write")(h, "s2", "t", None)
            rec = json.loads(Path(d, "out", "manifests", n).read_text())
            self.assertEqual(rec["model"], "canon")
            self.assertFalse(rec["ok"])

    def test_journal_failure_gives_empty_files(self):
        with tempfile.TemporaryDirectory() as d:
            h = self._h(d, items=[{"path": "a"}], journal_broken=True)
            n = fn("_manifest_write")(h, "s", "t", {})
            self.assertEqual(json.loads(Path(d, "out", "manifests", n).read_text())["files"], [])

    def test_caps_tools_and_files(self):
        with tempfile.TemporaryDirectory() as d:
            h = self._h(d, items=[{"path": str(i)} for i in range(50)])
            out = {"trajectory": [{"tool": "t%d" % i} for i in range(60)]}
            n = fn("_manifest_write")(h, "s", "t", out)
            rec = json.loads(Path(d, "out", "manifests", n).read_text())
            self.assertEqual(len(rec["tools"]), 40)
            self.assertEqual(rec["tool_count"], 60)
            self.assertEqual(len(rec["files"]), 30)

    def test_error_returns_empty(self):
        with tempfile.TemporaryDirectory() as d:
            blocker = os.path.join(d, "f")
            Path(blocker).write_text("x")
            h = self._h(blocker)
            self.assertEqual(fn("_manifest_write")(h, "s", "t", {}), "")


class TestMissingClaimPaths(unittest.TestCase):
    def _h(self, hits=None):
        verb = re.compile(r"(?i)\b(created|saved|kreirao)\b")
        pth = re.compile(r"/[\w./-]+\.\w+")
        return H(_CLAIM_PATH_RE=pth, _CLAIM_VERB_RE=verb,
                 _iter_local_claim_paths=lambda t, rx: rx.findall(t),
                 _re=re, node_hits=hits or (lambda ln: []), os=os)

    def test_claimed_missing_path(self):
        p = fn("_missing_claim_paths")
        self.assertEqual(p(self._h(), "make file", "I created /nonexistent_zz/out.txt."), ["/nonexistent_zz/out.txt"])

    def test_existing_path_not_reported(self):
        with tempfile.NamedTemporaryFile(suffix=".txt") as f:
            self.assertEqual(fn("_missing_claim_paths")(self._h(), "", "I created %s" % f.name), [])

    def test_no_claim_verb(self):
        self.assertEqual(fn("_missing_claim_paths")(self._h(), "", "see /nonexistent_zz/out.txt"), [])

    def test_bullet_list_without_claim_is_ignored(self):
        ans = "I created things:\n- /nonexistent_zz/a.txt\n"
        self.assertEqual(fn("_missing_claim_paths")(self._h(), "", ans), [])

    def test_backtick_claim_on_same_line_not_ignored(self):
        ans = "I created `/nonexistent_zz/a.txt`"
        self.assertEqual(fn("_missing_claim_paths")(self._h(), "", ans), ["/nonexistent_zz/a.txt"])

    def test_backtick_bullet_without_claim_on_line_ignored(self):
        ans = "I created report:\n- `/nonexistent_zz/a.txt`\n"
        self.assertEqual(fn("_missing_claim_paths")(self._h(), "", ans), [])

    def test_fallback_to_user_text(self):
        r = fn("_missing_claim_paths")(self._h(), "write /nonexistent_zz/u.txt", "I created it")
        self.assertEqual(r, ["/nonexistent_zz/u.txt"])

    def test_remote_node_excludes(self):
        h = self._h(hits=lambda ln: ["othernode"])
        self.assertEqual(fn("_missing_claim_paths")(h, "", "I created /nonexistent_zz/a.txt"), [])

    def test_dedup_and_none(self):
        r = fn("_missing_claim_paths")(self._h(), None, "created /nonexistent_zz/a.txt and /nonexistent_zz/a.txt")
        self.assertEqual(r, ["/nonexistent_zz/a.txt"])
        self.assertEqual(fn("_missing_claim_paths")(self._h(), None, None), [])

    def test_internal_error_returns_empty(self):
        h = self._h()
        h._iter_local_claim_paths = lambda *a: (_ for _ in ()).throw(ValueError("x"))
        self.assertEqual(fn("_missing_claim_paths")(h, "", "I created /a/b.txt"), [])


class TestModelsHealth(unittest.TestCase):
    def _h(self, models, cache=None, rich_raises=False, probed=2):
        cache = cache or {}
        seen = {}

        def rich():
            if rich_raises:
                raise RuntimeError("down")
            return {"ok": True, "models": models}

        def probe(items):
            seen["n"] = len(items)
            return probed
        h = H(_model_health_cache_get=lambda mid: cache.get(mid), _model_health_probe_batch=probe,
              _model_health_ttl=lambda: 60, _models_rich=rich, time=time)
        h.seen = seen
        return h

    def test_basic_with_cache(self):
        ms = [{"id": "a", "provider": "p"}, {"id": "b", "provider": "q"}]
        h = self._h(ms, cache={"a": {"status": "ok", "last_ms": 5, "t": 9.7}})
        r = fn("_models_health")(h)
        self.assertTrue(r["ok"])
        self.assertEqual(r["count"], 2)
        self.assertEqual(r["limit"], 30)
        self.assertFalse(r["probe"])
        self.assertEqual(r["probed"], 0)
        self.assertEqual(r["ttl"], 60)
        self.assertEqual(r["models"][0]["status"], "ok")
        self.assertEqual(r["models"][0]["checked_at"], 9)
        self.assertEqual(r["models"][1]["status"], "unknown")
        self.assertIsNone(r["models"][1]["last_ms"])

    def test_limit_clamping(self):
        ms = [{"id": str(i)} for i in range(300)]
        f = fn("_models_health")
        self.assertEqual(f(self._h(ms), limit=1000)["limit"], 200)
        self.assertEqual(f(self._h(ms), limit=1000)["count"], 200)
        self.assertEqual(f(self._h(ms), limit=0)["limit"], 1)
        self.assertEqual(f(self._h(ms), limit=-5)["limit"], 1)
        self.assertEqual(f(self._h(ms), limit="abc")["limit"], 30)
        self.assertEqual(f(self._h(ms), limit=None)["limit"], 30)

    def test_probe(self):
        h = self._h([{"id": "a"}], probed=1)
        r = fn("_models_health")(h, probe=True)
        self.assertTrue(r["probe"])
        self.assertEqual(r["probed"], 1)
        self.assertEqual(h.seen["n"], 1)

    def test_catalog_failure(self):
        r = fn("_models_health")(self._h([], rich_raises=True))
        self.assertTrue(r["ok"])
        self.assertFalse(r["catalog_ok"])
        self.assertEqual(r["models"], [])


class _Prog(str):
    def __new__(cls, h="", words=frozenset(), tool="", evidence=frozenset(), sim_streak=0, reason=""):
        o = str.__new__(cls, h if isinstance(h, str) else str(h))
        o.h, o.words, o.tool, o.evidence, o.sim_streak, o.reason = h, words, tool, evidence, sim_streak, reason
        return o


class TestNoProgress(unittest.TestCase):
    def _h(self, empty=False, ev=frozenset(), jac=0.0):
        return H(_NoProgState=_Prog, _no_progress_empty=lambda r: empty,
                 _no_progress_env_float=lambda k, d: d, _no_progress_env_int=lambda k, d: d,
                 _no_progress_evidence=lambda r: ev,
                 _no_progress_hash=lambda n, a, r: "%s|%s|%s" % (n, a, r),
                 _no_progress_jaccard=lambda a, b: jac,
                 _no_progress_words=lambda r: frozenset(str(r).split()))

    def test_first_call_no_stop(self):
        st, streak, stop = fn("_no_progress_update")(self._h(), None, 0, "t", {}, "res one")
        self.assertEqual(streak, 0)
        self.assertFalse(stop)

    def test_same_hash_stops_on_second(self):
        f = fn("_no_progress_update")
        h = self._h()
        st, s, stop = f(h, None, 0, "t", {}, "res")
        self.assertFalse(stop)
        st, s, stop = f(h, st, s, "t", {}, "res")
        self.assertEqual((s, stop, st.reason), (1, False, ""))
        st, s, stop = f(h, st, s, "t", {}, "res")
        self.assertTrue(stop)
        self.assertEqual(st.reason, "hash")
        self.assertEqual(s, 2)

    def test_empty_result_counts(self):
        f = fn("_no_progress_update")
        h = self._h(empty=True)
        st, s, stop = f(h, None, 0, "t", {}, "a")
        st, s, stop = f(h, st, s, "t", {}, "b")
        self.assertTrue(stop)

    def test_mutated_resets(self):
        st, s, stop = fn("_no_progress_update")(self._h(), None, 5, "t", {}, "r", mutated=True)
        self.assertEqual((s, stop), (0, False))

    def test_productive_resets(self):
        h = self._h(ev=frozenset({"f1"}))
        st, s, stop = fn("_no_progress_update")(h, None, 5, "t", {}, {"ok": True})
        self.assertEqual((s, stop), (0, False))

    def test_semantic_similarity_stop(self):
        f = fn("_no_progress_update")
        h = self._h(jac=0.99)
        st, s, stop = None, 0, False
        for i in range(4):
            st, s, stop = f(h, st, s, "t", {}, "different %d" % i)
            if stop:
                break
        self.assertTrue(stop)
        self.assertEqual(st.reason, "sim")
        self.assertEqual(s, 3)

    def test_state_tools_not_sim(self):
        f = fn("_no_progress_update")
        h = self._h(jac=0.99)
        st, s, stop = None, 0, False
        for i in range(6):
            st, s, stop = f(h, st, s, "todo_write", {}, "different %d" % i)
        self.assertFalse(stop)

    def test_exception_returns_prev(self):
        h = self._h()
        h._no_progress_hash = lambda *a: (_ for _ in ()).throw(RuntimeError())
        self.assertEqual(fn("_no_progress_update")(h, "PREV", 3, "t", {}, "r"), ("PREV", 0, False))


class TestNt4(unittest.TestCase):
    def _h(self, responses, errs=None):
        calls = []
        it = iter(responses)

        def llm(prompt, max_tokens=0, timeout=0):
            calls.append((prompt, max_tokens, timeout))
            return next(it)
        h = H(_nt4_first_json=lambda t: json.loads(t) if t.strip().startswith("{") else None,
              _nt4_llm=llm, _nt4_validate=lambda o, s: errs if errs is not None else [],
              json=json, time=time)
        h.calls = calls
        return h

    def test_missing_prompt_and_schema(self):
        f = fn("_nt4_structured_output")
        h = self._h([])
        self.assertFalse(f(h, {"schema": {"a": 1}})["ok"])
        self.assertFalse(f(h, {"prompt": "  ", "schema": {"a": 1}})["ok"])
        self.assertIn("schema", f(h, {"prompt": "x"})["err"])
        self.assertFalse(f(h, {"prompt": "x", "schema": {}})["ok"])
        self.assertFalse(f(h, {"prompt": "x", "schema": []})["ok"])
        self.assertEqual(h.calls, [])

    def test_success_first_attempt(self):
        h = self._h([{"ok": True, "text": '{"a": 1}', "model": "m"}])
        r = fn("_nt4_structured_output")(h, {"prompt": "hi", "schema": {"type": "object"}})
        self.assertTrue(r["ok"])
        self.assertEqual(r["data"], {"a": 1})
        self.assertEqual(r["attempt"], 1)
        self.assertEqual(r["model"], "m")
        self.assertEqual(h.calls[0][1], 1500)
        self.assertEqual(h.calls[0][2], 50.0)
        self.assertIn("ZADATAK:\nhi", h.calls[0][0])

    def test_retry_with_shorter_prompt(self):
        h = self._h([{"ok": False, "err": "boom"}, {"ok": True, "text": '{"b": 2}'}])
        r = fn("_nt4_structured_output")(h, {"prompt": "p" * 1000, "schema": {"x": 1}})
        self.assertTrue(r["ok"])
        self.assertEqual(r["attempt"], 2)
        self.assertEqual(h.calls[1][2], 35.0)
        self.assertLess(len(h.calls[1][0]), len(h.calls[0][0]))

    def test_invalid_json_after_both(self):
        h = self._h([{"ok": True, "text": "nope"}, {"ok": True, "text": "nope2"}])
        r = fn("_nt4_structured_output")(h, {"prompt": "p", "schema": {"x": 1}})
        self.assertFalse(r["ok"])
        self.assertEqual(r["err"], "invalid JSON")
        self.assertEqual(r["raw"], "nope2")
        self.assertEqual(r["details"], ["nije JSON"])

    def test_validation_errors_reported(self):
        h = self._h([{"ok": True, "text": "{}"}] * 2, errs=["e%d" % i for i in range(15)])
        r = fn("_nt4_structured_output")(h, {"prompt": "p", "schema": {"x": 1}})
        self.assertFalse(r["ok"])
        self.assertEqual(len(r["details"]), 10)

    def test_max_tokens_clamp(self):
        f = fn("_nt4_structured_output")
        for given, exp in ((10, 50), (99999, 4000), ("bad", 1500), (200, 200)):
            h = self._h([{"ok": True, "text": "{}"}])
            f(h, {"prompt": "p", "schema": {"x": 1}, "max_tokens": given})
            self.assertEqual(h.calls[0][1], exp, given)

    def test_llm_failure_both(self):
        h = self._h([{"ok": False, "err": "e1"}, {"ok": False}])
        r = fn("_nt4_structured_output")(h, {"prompt": "p", "schema": {"x": 1}})
        self.assertFalse(r["ok"])
        self.assertEqual(r["raw"], "")
        self.assertEqual(r["details"], ["llm"])


class TestNt7(unittest.TestCase):
    def _h(self, root="ok", spec=None, run=None, diags=None):
        tmp = tempfile.mkdtemp()
        self.addCleanup(lambda: os.rmdir(tmp))
        seen = {}

        def nt_run(argv, cwd, tmo):
            seen["run"] = (argv, cwd, tmo)
            return run or {"ok": True, "rc": 0, "ms": 3, "out": "output", "cmd": "c"}
        h = H(_DEV_ACTIONS=("lint", "test", "build"), _default_tool_cwd=lambda: tmp,
              _dev_cmd=lambda kind, action, cwd, fix: spec if spec is not None else {"argv": ["echo"], "tool": "T"},
              _dev_kind=lambda cwd: "py", _dev_parse_diags=lambda o, t: diags or [],
              _dev_root=lambda c: tmp if root == "ok" else root, _nt_run=nt_run, os=os)
        h.seen, h.tmp = seen, tmp
        return h

    def test_bad_action(self):
        r = fn("_nt7_dev_run")(self._h(), {"action": "x"})
        self.assertFalse(r["ok"])
        self.assertIn("lint|test|build", r["err"])
        self.assertFalse(fn("_nt7_dev_run")(self._h(), None)["ok"])

    def test_cwd_denied(self):
        r = fn("_nt7_dev_run")(self._h(root=""), {"action": "lint"})
        self.assertEqual(r["code"], 403)
        r = fn("_nt7_dev_run")(self._h(root="/nonexistent_zz"), {"action": "lint"})
        self.assertEqual(r["code"], 403)

    def test_spec_error(self):
        r = fn("_nt7_dev_run")(self._h(spec={"err": "no tool", "cmd": "x"}), {"action": "TEST "})
        self.assertFalse(r["ok"])
        self.assertEqual((r["err"], r["cmd"], r["action"]), ("no tool", "x", "test"))

    def test_empty_argv(self):
        r = fn("_nt7_dev_run")(self._h(spec={"argv": []}), {"action": "build"})
        self.assertEqual(r["err"], "empty command")

    def test_success_and_timeout_clamp(self):
        h = self._h(spec={"argv": ["a", "b"], "note": "n", "tool": "ruff"}, diags=[{"d": 1}])
        r = fn("_nt7_dev_run")(h, {"action": "lint", "timeout": 1, "fix": 1})
        self.assertTrue(r["ok"])
        self.assertEqual(r["diagnostics"], [{"d": 1}])
        self.assertEqual(r["note"], "n")
        self.assertTrue(r["fix"])
        self.assertEqual(r["tool"], "ruff")
        self.assertEqual(h.seen["run"][2], 5)
        fn("_nt7_dev_run")(h, {"action": "lint", "timeout": 100000})
        self.assertEqual(h.seen["run"][2], 300 if False else min(900, 100000))

    def test_bad_timeout_default(self):
        h = self._h()
        fn("_nt7_dev_run")(h, {"action": "test", "timeout": "abc"})
        self.assertEqual(h.seen["run"][2], 120)

    def test_run_error_propagated_no_diags_for_test(self):
        h = self._h(run={"ok": False, "err": "bad", "rc": 1}, diags=[{"d": 1}])
        r = fn("_nt7_dev_run")(h, {"action": "test"})
        self.assertFalse(r["ok"])
        self.assertEqual(r["err"], "bad")
        self.assertNotIn("diagnostics", r)
        self.assertEqual(r["cmd"], "echo")


class TestOwnerActive(unittest.TestCase):
    def _h(self, tok_ok=False, sids=(), last=None, cur_sid="", cur_tok="", admin=False, is_owner=False):
        class CV:
            def get(self):
                return cur_tok
        return H(_CUR_TOKEN_V=CV(), _OWNER_LAST=last if last is not None else {}, _OWNER_SIDS=set(sids),
                 _cur_sid_any=lambda: cur_sid, _is_owner_token=lambda t: is_owner,
                 _owner_token_ok=lambda t=None: tok_ok if t is None else (t == "good"),
                 _token_admin_ok=lambda t: admin, time=time)

    def test_owner_token(self):
        self.assertTrue(fn("_owner_active")(self._h(tok_ok=True)))

    def test_sid_in_owner_sids(self):
        self.assertTrue(fn("_owner_active")(self._h(sids=["s1"]), "s1"))
        self.assertFalse(fn("_owner_active")(self._h(sids=["s1"]), "s2"))

    def test_per_sid_window(self):
        h = self._h(last={"by_sid": {"s": time.time() - 10, "old": time.time() - 500}})
        self.assertTrue(fn("_owner_active")(h, "s"))
        self.assertFalse(fn("_owner_active")(h, "old"))

    def test_sid_from_context(self):
        h = self._h(sids=["ctx"], cur_sid="ctx")
        self.assertTrue(fn("_owner_active")(h))

    def test_cur_sid_raises(self):
        h = self._h()
        h._cur_sid_any = lambda: 1 / 0
        self.assertFalse(fn("_owner_active")(h))

    def test_no_global_window_without_loopback(self):
        self.assertFalse(fn("_owner_active")(self._h(last={"ts": time.time()})))

    def test_loopback_window_requires_token(self):
        f = fn("_owner_active")
        last = {"loopback": True, "ts": time.time()}
        self.assertFalse(f(self._h(last=last, cur_tok="")))
        self.assertTrue(f(self._h(last=last, cur_tok="good")))
        self.assertTrue(f(self._h(last=last, cur_tok="x", admin=True)))
        self.assertTrue(f(self._h(last=last, cur_tok="x", is_owner=True)))
        self.assertFalse(f(self._h(last=last, cur_tok="x")))

    def test_loopback_expired(self):
        last = {"loopback": True, "ts": time.time() - 500}
        self.assertFalse(fn("_owner_active")(self._h(last=last, cur_tok="good")))

    def test_error_false(self):
        h = self._h()
        h._owner_token_ok = lambda *a: 1 / 0
        self.assertFalse(fn("_owner_active")(h))


class TestPermCheck(unittest.TestCase):
    def _h(self, sess=None, patterns=None, cands=("c1",), dangerous=False, match=None):
        return H(_PERM_LOCK=threading.Lock(), _PERM_SESS=sess if sess is not None else {}, _PERM_SESS_TTL=100,
                 _perm_candidates=lambda t, a: list(cands), _perm_dangerous=lambda t, g: dangerous,
                 _perm_match=match or (lambda pat, t, c: pat.split(":", 1)[-1] == c),
                 _perm_project=lambda: "proj",
                 _perm_read_fs=lambda: {"projects": {"proj": {"patterns": patterns or []}}}, time=time)

    def test_no_candidates(self):
        self.assertEqual(fn("_perm_check")(self._h(cands=()), "s", "Bash", {}), (False, ""))

    def test_session_allow(self):
        h = self._h(sess={("s", "bash", "c1"): time.time()})
        self.assertEqual(fn("_perm_check")(h, "s", " BASH ", {}), (True, "bash:c1"))

    def test_session_other_sid(self):
        h = self._h(sess={("other", "bash", "c1"): time.time()})
        self.assertEqual(fn("_perm_check")(h, "s", "bash", {}), (False, ""))

    def test_session_expired_removed(self):
        sess = {("s", "bash", "c1"): time.time() - 1000}
        h = self._h(sess=sess)
        self.assertEqual(fn("_perm_check")(h, "s", "bash", {}), (False, ""))
        self.assertEqual(sess, {})

    def test_session_dangerous_skipped(self):
        h = self._h(sess={("s", "bash", "c1"): time.time()}, dangerous=True)
        self.assertEqual(fn("_perm_check")(h, "s", "bash", {}), (False, ""))

    def test_project_pattern(self):
        h = self._h(patterns=["bash:nomatch", 5, "bash:c1"])
        self.assertEqual(fn("_perm_check")(h, "s", "bash", {}), (True, "bash:c1"))

    def test_project_pattern_dangerous(self):
        h = self._h(patterns=["bash:c1"], dangerous=True)
        self.assertEqual(fn("_perm_check")(h, "s", "bash", {}), (False, ""))

    def test_second_candidate_matches(self):
        h = self._h(patterns=["bash:c2"], cands=("c1", "c2"))
        self.assertEqual(fn("_perm_check")(h, "s", "bash", {}), (True, "bash:c2"))

    def test_error_denied(self):
        h = self._h()
        h._perm_read_fs = lambda: 1 / 0
        self.assertEqual(fn("_perm_check")(h, "s", "bash", {}), (False, ""))


class TestPluginMaybeReload(unittest.TestCase):
    def _h(self, on=True, interval=10.0, state=None, sig="new", raises=False):
        log = []
        scans = []
        refreshed = []

        def scan(verbose=False):
            scans.append(verbose)
            if raises:
                raise RuntimeError("scanfail")
        h = H(_PLUGIN_HOT_RELOAD_STATE=state if state is not None else {}, _PLUGIN_LOCK=threading.RLock(),
              _plugin_hot_reload_interval=lambda: interval, _plugin_hot_reload_on=lambda: on,
              _plugin_log=lambda m, lvl="info": log.append((m, lvl)),
              _plugin_refresh_sig=lambda: refreshed.append(1), _plugin_scan=scan,
              _plugin_signature=lambda: sig, time=time)
        h.log, h.scans, h.refreshed = log, scans, refreshed
        return h

    def test_disabled(self):
        h = self._h(on=False)
        self.assertFalse(fn("_plugin_maybe_reload")(h))
        self.assertEqual(h.scans, [])

    def test_first_call_scans(self):
        h = self._h()
        self.assertTrue(fn("_plugin_maybe_reload")(h))
        self.assertEqual(h.scans, [True])
        self.assertEqual(h.refreshed, [1])
        self.assertIn("last_check", h._PLUGIN_HOT_RELOAD_STATE)

    def test_throttled(self):
        h = self._h(state={"last_check": time.monotonic()})
        self.assertFalse(fn("_plugin_maybe_reload")(h))
        self.assertEqual(h.scans, [])

    def test_same_signature_no_scan(self):
        h = self._h(state={"sig": "s"}, sig="s")
        self.assertFalse(fn("_plugin_maybe_reload")(h))
        self.assertEqual(h.scans, [])

    def test_changed_signature_after_interval(self):
        h = self._h(state={"sig": "old", "last_check": time.monotonic() - 100}, sig="new")
        self.assertTrue(fn("_plugin_maybe_reload")(h))

    def test_scan_error_fail_open(self):
        h = self._h(raises=True)
        self.assertFalse(fn("_plugin_maybe_reload")(h))
        self.assertEqual(h.log[0][1], "warning")
        self.assertIn("scanfail", h.log[0][0])

    def test_log_error_swallowed(self):
        h = self._h(raises=True)
        h._plugin_log = lambda *a: 1 / 0
        self.assertFalse(fn("_plugin_maybe_reload")(h))


class TestRepoFiles(unittest.TestCase):
    def _h(self, walk=None, cache=None, ttl=1800):
        walked = []

        def w(root):
            walked.append(root)
            return walk(root) if walk else ([("a.py", frozenset("a.py"))], 1)
        return H(_REPO_FILES_CACHE=cache if cache is not None else {}, _REPO_FILES_CACHE_S=ttl,
                 _repo_files_walk=w, os=os, threading=threading, time=time), walked

    def test_list_walks_and_caches(self):
        with tempfile.TemporaryDirectory() as d:
            h, walked = self._h()
            r = fn("_repo_files_list")(h, d)
            self.assertEqual(r[0][0], "a.py")
            real = os.path.realpath(d)
            self.assertIn(real, h._REPO_FILES_CACHE)
            self.assertEqual(fn("_repo_files_list")(h, d), r)
            self.assertEqual(walked, [real])

    def test_list_cache_expired(self):
        with tempfile.TemporaryDirectory() as d:
            real = os.path.realpath(d)
            h, walked = self._h(cache={real: (time.time() - 5000, 0, [])})
            fn("_repo_files_list")(h, d)
            self.assertEqual(len(walked), 1)

    def test_list_non_dir(self):
        h, walked = self._h()
        self.assertEqual(fn("_repo_files_list")(h, "/nonexistent_zz"), [])
        self.assertEqual(walked, [])

    def test_list_walk_error(self):
        def bad(root):
            raise OSError("x")
        with tempfile.TemporaryDirectory() as d:
            h, _ = self._h(walk=bad)
            self.assertEqual(fn("_repo_files_list")(h, d), [])

    def test_list_cache_cleared_when_big(self):
        with tempfile.TemporaryDirectory() as d:
            cache = {"k%d" % i: (0, 0, []) for i in range(70)}
            h, _ = self._h(cache=cache)
            fn("_repo_files_list")(h, d)
            self.assertEqual(len(cache), 1)

    def _sh(self, paths, cap=50):
        def score(q, rel, ls):
            return 0 if rel.startswith(q) else (5 if q in rel else None)
        return H(_REPO_FILES_CAP=cap, _re=re, _repo_files_list=lambda r: paths, _repo_files_score=score, os=os)

    def test_search_no_root(self):
        f = fn("_repo_files_search")
        for root in ("", None, "  ", "/nonexistent_zz"):
            r = f(self._sh([]), root)
            self.assertFalse(r["ok"])
            self.assertEqual(r["files"], [])

    def test_search_empty_query_lists(self):
        paths = [("f%d.py" % i, frozenset("f%d.py" % i)) for i in range(10)]
        with tempfile.TemporaryDirectory() as d:
            r = fn("_repo_files_search")(self._sh(paths), d, limit=3)
            self.assertTrue(r["ok"])
            self.assertEqual(len(r["files"]), 3)
            self.assertEqual(r["count"], 10)
            self.assertEqual(r["root"], os.path.realpath(d))

    def test_search_query_scored_sorted(self):
        paths = [(p, frozenset(p)) for p in ("zzfoo.py", "foo.py", "bar.py", "src/foo_util.py")]
        with tempfile.TemporaryDirectory() as d:
            r = fn("_repo_files_search")(self._sh(paths), d, q="@FOO")
            self.assertEqual(r["q"], "foo")
            self.assertEqual([x["path"] for x in r["files"]], ["foo.py", "zzfoo.py", "src/foo_util.py"][:1]
                             + sorted(["zzfoo.py", "src/foo_util.py"], key=lambda p: (5, len(p), p)))
            self.assertEqual(r["count"], 3)

    def test_search_limit_clamps(self):
        paths = [("f%d" % i, frozenset("f%d" % i)) for i in range(20)]
        with tempfile.TemporaryDirectory() as d:
            f = fn("_repo_files_search")
            h = self._sh(paths, cap=5)
            self.assertEqual(len(f(h, d, limit=100)["files"]), 5)
            self.assertEqual(len(f(h, d, limit="bad")["files"]), 5)
            self.assertEqual(len(f(h, d, limit=0)["files"]), 5)
            self.assertEqual(len(f(h, d, limit=-3)["files"]), 1)
            self.assertEqual(len(f(h, d, q="f", limit=2)["files"]), 2)
            self.assertEqual(f(h, d, q="f")["count"], 5)

    def test_search_no_match(self):
        with tempfile.TemporaryDirectory() as d:
            r = fn("_repo_files_search")(self._sh([("a", frozenset("a"))]), d, q="zzz")
            self.assertTrue(r["ok"])
            self.assertEqual((r["count"], r["files"]), (0, []))


class TestReviewGate(unittest.TestCase):
    def _h(self, mode="warn", paths=("a.py",), diff="+x", finding="PASS", blocked=False, code=True, skip=False):
        logs, fails = [], []
        h = H(_GATE_CODE_RE=re.compile("code") if code else re.compile("NEVERMATCH"),
              _GATE_SKIP_RE=re.compile("sql") if skip else re.compile("NEVERMATCH"),
              _gate_fail=lambda out, why: fails.append(why), _gate_git_diff=lambda p: diff,
              _gate_mode=lambda k: mode, _gate_review_call=lambda p, timeout=0: finding,
              _gate_touched_paths=lambda out: list(paths), _review_blocked=lambda f: blocked,
              log=lambda m, lvl="info": logs.append(m), os=os)
        h.logs, h.fails = logs, fails
        return h

    def test_off_and_not_ok(self):
        f = fn("_review_gate")
        out = {"ok": True}
        self.assertIsNone(f(self._h(mode="off"), "code", out))
        self.assertEqual(out, {"ok": True})
        out = {"ok": False}
        f(self._h(), "code", out)
        self.assertEqual(out, {"ok": False})
        f(self._h(), "code", None)

    def test_non_code_text(self):
        out = {"ok": True}
        fn("_review_gate")(self._h(), "hello", out)
        self.assertEqual(out, {"ok": True})

    def test_skip_intent(self):
        out = {"ok": True}
        fn("_review_gate")(self._h(skip=True), "code sql", out)
        self.assertEqual(out["review_gate"], "skipped")

    def test_no_paths_and_no_diff(self):
        out = {"ok": True}
        fn("_review_gate")(self._h(paths=()), "code", out)
        self.assertEqual(out["review_gate"], "skipped")
        out = {"ok": True}
        fn("_review_gate")(self._h(diff="  \n"), "code", out)
        self.assertIn("diff", out["review_note"])

    def test_reviewer_unavailable(self):
        out = {"ok": True}
        h = self._h(finding="  ")
        fn("_review_gate")(h, "code", out)
        self.assertEqual(out["review_gate"], "unavailable")
        self.assertTrue(out["ok"])
        self.assertTrue(h.logs)

    def test_pass(self):
        out = {"ok": True}
        fn("_review_gate")(self._h(), "code", out)
        self.assertEqual(out["review_gate"], "pass")

    def test_block_warn_keeps_ok(self):
        out = {"ok": True}
        h = self._h(finding="P0 bad", blocked=True)
        fn("_review_gate")(h, "code", out)
        self.assertEqual(out["review_gate"], "block")
        self.assertTrue(out["ok"])
        self.assertEqual(out["review_findings"], "P0 bad")
        self.assertEqual(h.fails, [])

    def test_block_enforce(self):
        out = {"ok": True, "say": "done"}
        h = self._h(mode="enforce", finding="P1 " + "x" * 2000, blocked=True)
        fn("_review_gate")(h, "code", out)
        self.assertFalse(out["ok"])
        self.assertEqual(len(out["review_findings"]), 1200)
        self.assertTrue(out["say"].startswith("done"))
        self.assertIn("Review gate", out["say"])
        self.assertEqual(h.fails, ["review_block"])

    def test_exception_logged_not_raised(self):
        h = self._h()
        h._gate_git_diff = lambda p: 1 / 0
        out = {"ok": True}
        fn("_review_gate")(h, "code", out)
        self.assertNotIn("review_gate", out)
        self.assertTrue(any("skip" in m for m in h.logs))


class TestShellPolicyAndSandbox(unittest.TestCase):
    DESTR = re.compile(r"\brm\s+-rf\b|\bmkfs\b")

    def _h(self, level="workspace", roots=("/work", "/tmp/"), mutating=("write",), mshell=("shell",), sp=None):
        return H(_SHELL_ALLOW_ROOTS=list(roots), _SHELL_DESTRUCTIVE=self.DESTR, _re=re,
                 _sandbox_level=lambda: level, os=os, _MUTATING=set(mutating),
                 _MUTATING_SHELL=set(mshell), _shell_policy=sp or (lambda c: None))

    @contextlib.contextmanager
    def fallback(self, **env):
        base = {"GAMA_SHELL_POLICY": "1", "GAMA_SANDBOX_LEVEL": "workspace", "GAMA_ALLOW_DESTRUCTIVE": "0"}
        base.update(env)
        with mock.patch.dict(sys.modules, {"gama_sandbox_policy": None}), \
                mock.patch.dict(os.environ, base):
            yield

    def test_shell_policy_delegates_to_policy_module(self):
        fake = types.ModuleType("gama_sandbox_policy")
        seen = {}
        fake.shell_policy = lambda cmd, level=None: seen.update(cmd=cmd, level=level) or {"blocked": "x"}
        with mock.patch.dict(sys.modules, {"gama_sandbox_policy": fake}):
            r = fn("_shell_policy")(self._h(level="lvl"), "rm -rf /")
        self.assertEqual(r, {"blocked": "x"})
        self.assertEqual(seen, {"cmd": "rm -rf /", "level": "lvl"})

    def test_shell_policy_fallback_blocks_outside(self):
        with self.fallback():
            r = fn("_shell_policy")(self._h(), "rm -rf /etc/foo")
        self.assertFalse(r["ok"])
        self.assertEqual(r["blocked"], "shell_policy")
        self.assertIn("/etc/foo", r["err"])

    def test_shell_policy_fallback_no_path_blocked(self):
        with self.fallback():
            r = fn("_shell_policy")(self._h(), "rm -rf *")
        self.assertEqual(r["blocked"], "shell_policy")
        self.assertIn("bez putanje", r["err"])

    def test_shell_policy_fallback_allowed_inside(self):
        with self.fallback():
            self.assertIsNone(fn("_shell_policy")(self._h(), "rm -rf /work/x"))
            self.assertIsNone(fn("_shell_policy")(self._h(), "rm -rf /tmp/x"))

    def test_shell_policy_fallback_noop_cases(self):
        f = fn("_shell_policy")
        with self.fallback():
            self.assertIsNone(f(self._h(), "ls /etc"))
            self.assertIsNone(f(self._h(), ""))
            self.assertIsNone(f(self._h(), None))
            self.assertIsNone(f(self._h(), "rm -rf /work/x 2>/dev/null"))
        with self.fallback(GAMA_SHELL_POLICY="off"):
            self.assertIsNone(f(self._h(), "rm -rf /etc"))
        with self.fallback(GAMA_SANDBOX_LEVEL="full"):
            self.assertIsNone(f(self._h(), "rm -rf /etc"))
        with self.fallback(GAMA_ALLOW_DESTRUCTIVE="yes"):
            self.assertIsNone(f(self._h(), "rm -rf /etc"))

    def test_shell_policy_url_not_fs_target(self):
        with self.fallback():
            r = fn("_shell_policy")(self._h(), "rm -rf /work/x http://127.0.0.1:8981/a/b")
        self.assertIsNone(r)

    def test_gate_delegates_to_policy_module(self):
        fake = types.ModuleType("gama_sandbox_policy")
        seen = {}
        fake.level_gate = lambda name, lvl, mutating=None, mutating_shell=None, cmd="": seen.update(
            name=name, lvl=lvl, cmd=cmd) or "G"
        with mock.patch.dict(sys.modules, {"gama_sandbox_policy": fake}):
            r = fn("_sandbox_level_gate")(self._h(level="L"), "shell", {"script": "echo 1"})
        self.assertEqual(r, "G")
        self.assertEqual(seen, {"name": "shell", "lvl": "L", "cmd": "echo 1"})

    def test_gate_fallback_full_allows(self):
        with self.fallback():
            self.assertIsNone(fn("_sandbox_level_gate")(self._h(level="full"), "write", {}))

    def test_gate_fallback_read_only_blocks_mutating(self):
        with self.fallback():
            r = fn("_sandbox_level_gate")(self._h(level="read_only"), "write", {})
            self.assertEqual(r["blocked"], "sandbox_level")
            self.assertEqual(r["tool"], "write")
            self.assertIsNone(fn("_sandbox_level_gate")(self._h(level="read_only"), "read", {}))

    def test_gate_fallback_workspace_allows_mutating(self):
        with self.fallback():
            self.assertIsNone(fn("_sandbox_level_gate")(self._h(), "write", {}))

    def test_gate_fallback_shell_policy_blocks(self):
        blk = {"ok": False, "blocked": "shell_policy"}
        seen = []
        h = self._h(sp=lambda c: seen.append(c) or blk)
        with self.fallback():
            self.assertEqual(fn("_sandbox_level_gate")(h, "shell", {"command": "rm -rf /"}), blk)
        self.assertEqual(seen, ["rm -rf /"])

    def test_gate_fallback_allow_destructive_skips_policy(self):
        seen = []
        h = self._h(sp=lambda c: seen.append(c) or {"blocked": 1})
        with self.fallback(GAMA_ALLOW_DESTRUCTIVE="1"):
            self.assertIsNone(fn("_sandbox_level_gate")(h, "shell", {"cmd": "x"}))
        self.assertEqual(seen, [])

    def test_gate_fallback_error_returns_none(self):
        h = self._h()
        h._sandbox_level = lambda: 1 / 0
        with self.fallback():
            self.assertIsNone(fn("_sandbox_level_gate")(h, "write", None))


class TestTodoWrite(unittest.TestCase):
    def _h(self, d, plan=None, safe=lambda s: str(s or "").strip()):
        class CV:
            def get(self):
                return "ctx"
        steps = []
        h = H(_CUR_SID_V=CV(), _TODOS_DIR=os.path.join(d, "todos"), _TODO_API_LOCK=threading.Lock(),
              _pv_set_steps=plan or (lambda sid, s: steps.append((sid, s))),
              _todo_item_norm=lambda it: (None if not it else
                                          {"text": str(it.get("text") if isinstance(it, dict) else it),
                                           "done": bool(isinstance(it, dict) and it.get("done"))}),
              _todo_path=lambda s: os.path.join(d, "todos", s + ".json"), _todo_sid_safe=safe,
              json=json, os=os, threading=threading, time=time)
        h.steps = steps
        return h

    def test_sid_required_and_items_list(self):
        with tempfile.TemporaryDirectory() as d:
            h = self._h(d)
            f = fn("_todo_write")
            self.assertEqual(f(h, "", [])["err"], "sid is required")
            self.assertEqual(f(h, None, [])["err"], "sid is required")
            self.assertEqual(f(h, "s", "x")["err"], "items must be a list")
            self.assertEqual(f(h, "s", None)["err"], "items must be a list")

    def test_success_writes_file(self):
        with tempfile.TemporaryDirectory() as d:
            h = self._h(d)
            r = fn("_todo_write")(h, "s1", [{"text": "a", "done": True}, "b", None, {"text": "c"}])
            self.assertTrue(r["ok"])
            self.assertEqual(r["count"], 3)
            self.assertEqual(r["done"], 1)
            data = json.loads(Path(r["path"]).read_text(encoding="utf-8"))
            self.assertEqual(data["sid"], "s1")
            self.assertEqual(len(data["items"]), 3)
            self.assertEqual(os.listdir(os.path.join(d, "todos")), ["s1.json"])
            self.assertEqual(h.steps, [("s1", ["a", "b", "c"])])

    def test_cap_200(self):
        with tempfile.TemporaryDirectory() as d:
            r = fn("_todo_write")(self._h(d), "s", ["i%d" % i for i in range(300)])
            self.assertEqual(r["count"], 200)

    def test_empty_items(self):
        with tempfile.TemporaryDirectory() as d:
            r = fn("_todo_write")(self._h(d), "s", [])
            self.assertTrue(r["ok"])
            self.assertEqual((r["count"], r["done"]), (0, 0))

    def test_plan_error_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            h = self._h(d, plan=lambda *a: 1 / 0)
            self.assertTrue(fn("_todo_write")(h, "s", ["a"])["ok"])

    def test_write_error(self):
        with tempfile.TemporaryDirectory() as d:
            h = self._h(d)
            Path(d, "todos").write_text("file, not dir")
            r = fn("_todo_write")(h, "s", ["a"])
            self.assertFalse(r["ok"])
            self.assertTrue(r["err"].startswith("todos write:"))


if __name__ == "__main__":
    unittest.main()
