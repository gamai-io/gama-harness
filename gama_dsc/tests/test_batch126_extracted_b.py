"""Batch 126 group B: wrapper forwarding (static AST) and package behavior with fake harnesses.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import hashlib
import inspect
import json
import os
import re
import sys
import tempfile
import threading
import types
import unittest
from importlib import import_module
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
HARNESS_TREE = ast.parse(HARNESS_SRC)
NODEF = inspect.Parameter.empty

SPEC = {
    "_is_action_narration": ("gama_core.text.is_action_narration", [("say", NODEF)]),
    "list_models": ("gama_core.llm.list_models", []),
    "_free_model_id": ("gama_core.llm.free_model_id", [("mid", NODEF)]),
    "_ct_get": ("gama_core.storage.ct_get", [("cid", NODEF), ("include_diff", True), ("token", "")]),
    "_ct_list": ("gama_core.storage.ct_list", [("limit", 20), ("token", "")]),
    "_serpapi": ("gama_core.web.serpapi", [("q", NODEF), ("n", 6)]),
    "_no_progress_empty": ("gama_core.validation.no_progress_empty", [("result", NODEF)]),
    "_rate_allow": ("gama_core.security.rate_allow", [("tok", NODEF)]),
    "_market": ("gama_core.business.market", [("args", NODEF)]),
    "_codeloop": ("gama_core.agent.codeloop", [("args", NODEF)]),
    "_rf_baseline": ("gama_core.validation.rf_baseline", [("path", NODEF)]),
    "_slash_memory_impl": ("gama_core.memory.slash_memory_impl", [("q", "")]),
    "_managed_norm": ("gama_core.security.managed_norm", [("data", NODEF)]),
    "_capability_guard": ("gama_core.security.capability_guard", [("say", NODEF), ("text", NODEF)]),
    "_ponuda_hist_find_token": ("gama_core.business.ponuda_hist_find_token", [("tok", NODEF)]),
}
F = {n: getattr(import_module(m), n) for n, (m, _) in SPEC.items()}
HARNESS_DEFAULTS = {"_ct_get": ["True", "''"], "_ct_list": ["20", "''"], "_serpapi": ["6"],
                    "_slash_memory_impl": ["''"]}
KW_FWD = {"_ct_get": {"include_diff", "token"}, "_ct_list": {"limit", "token"},
          "_serpapi": {"n"}, "_slash_memory_impl": {"q"}}


def _harness_def(name):
    for node in HARNESS_TREE.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    return None


def _ns(**kw):
    return types.SimpleNamespace(**kw)


class TestWrappers(unittest.TestCase):
    def test_wrapper_forwards_harness_module(self):
        for name, (mod, params) in SPEC.items():
            with self.subTest(name=name):
                fn = _harness_def(name)
                self.assertIsNotNone(fn)
                self.assertEqual([a.arg for a in fn.args.args], [p for p, _ in params])
                self.assertIsInstance(fn.body[-1], ast.Return)
                call = fn.body[-1].value
                self.assertEqual(call.func.id, name + "_core")
                self.assertEqual(ast.unparse(call.args[0]), "sys.modules[__name__]")
                self.assertEqual([ast.unparse(a) for a in call.args[1:]],
                                 [p for p, d in params if d is NODEF])
                self.assertEqual({k.arg for k in call.keywords}, KW_FWD.get(name, set()))
                for k in call.keywords:
                    self.assertEqual(ast.unparse(k.value), k.arg)

    def test_wrapper_defaults_preserved(self):
        for name, defs in HARNESS_DEFAULTS.items():
            with self.subTest(name=name):
                self.assertEqual([ast.unparse(d) for d in _harness_def(name).args.defaults], defs)

    def test_core_import_alias_present(self):
        for name, (mod, _) in SPEC.items():
            with self.subTest(name=name):
                pat = r"from\s+%s\s+import\s+%s\s+as\s+\w+_core" % (re.escape(mod), name)
                self.assertRegex(HARNESS_SRC, pat)

    def test_package_signatures(self):
        for name, (mod, params) in SPEC.items():
            with self.subTest(name=name):
                ps = list(inspect.signature(F[name]).parameters.values())
                self.assertEqual(ps[0].name, "harness")
                self.assertEqual([(p.name, p.default) for p in ps[1:]], params)

    def test_runtime_wrapper_live(self):
        try:
            import gama_harness as gh
        except Exception as e:
            self.skipTest("harness import failed: %s" % e)
        f = gh._no_progress_empty
        if getattr(f, "__name__", "") in ("_pub_none", "<lambda>"):
            self.skipTest("gated under external profile")
        self.assertEqual(f.__name__, "_no_progress_empty")
        self.assertTrue(f({"ok": True}))
        self.assertFalse(f({"x": 1}))
        self.assertEqual(gh._managed_norm({"default": "ask"})["default"], "ask")


class TestActionNarration(unittest.TestCase):
    H = _ns(_re=re)

    def t(self, s):
        return F["_is_action_narration"](self.H, s)

    def test_positive(self):
        for s in ("Sada izvršavam komandu.", "Pokrećem ih paralelno", "Provjeravam fajl:",
                  "Sada ću pokrenuti alat", "šaljem upit sada"):
            with self.subTest(s=s):
                self.assertTrue(self.t(s))

    def test_negative(self):
        for s in ("", None, "Evo odgovor: sada radim", "Hello world", "Na primjer, sada radim", "x" * 321):
            with self.subTest(s=s):
                self.assertFalse(self.t(s))

    def test_missing_re_attr_is_eager_attributeerror(self):
        with self.assertRaises(AttributeError):
            F["_is_action_narration"](_ns(), "x")

    def test_bad_re_swallowed(self):
        self.assertFalse(F["_is_action_narration"](_ns(_re=None), "Sada radim"))


class TestListModels(unittest.TestCase):
    def test_reads_cache_and_adds_ft(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "models_cache.txt").write_text(
                "openai/gpt\n\nnoslash\n  acme/x  \nollama/gama-ft\n", encoding="utf-8")
            h = _ns(WORKDIR=d, _models_map=lambda: {"openai": 1, "ollama": 1}, os=os)
            r = F["list_models"](h)
        ids = [m["id"] for m in r["models"]]
        self.assertEqual(ids, ["openai/gpt", "acme/x", "ollama/gama-ft", "gama-ft-v1/gama-ft-v1"])
        self.assertTrue(r["ok"])
        self.assertEqual(r["count"], 4)
        oks = {m["id"]: m["ok"] for m in r["models"]}
        self.assertTrue(oks["openai/gpt"])
        self.assertFalse(oks["acme/x"])
        self.assertEqual([p["id"] for p in r["presets"]], ["default", "low", "max"])

    def test_missing_cache(self):
        with tempfile.TemporaryDirectory() as d:
            r = F["list_models"](_ns(WORKDIR=d, _models_map=lambda: {}, os=os))
        self.assertEqual(r["count"], 2)

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["list_models"](_ns(WORKDIR="."))


class TestFreeModelId(unittest.TestCase):
    H = _ns(_free_models=lambda: {"a/b:free", "plain"})

    def t(self, m):
        return F["_free_model_id"](self.H, m)

    def test_cases(self):
        self.assertEqual(self.t("openrouter/a/b:free"), "a/b:free")
        self.assertEqual(self.t("openrouter_free/plain"), "plain")
        self.assertEqual(self.t("PLAIN"), "PLAIN")
        self.assertEqual(self.t("x/y:free"), "x/y:free")
        self.assertEqual(self.t("openrouter/z/free"), "z/free")
        self.assertIsNone(self.t("x/y"))
        self.assertIsNone(self.t(""))
        self.assertIsNone(self.t(None))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_free_model_id"](_ns(), "x")


class TestCt(unittest.TestCase):
    @staticmethod
    def owner(tok, sid):
        return "own-%s-%s" % (tok, sid)

    def h_get(self, man):
        return _ns(_ct_file_diff=lambda p, b, a, ex: "diff:%s:%s" % (p, ex),
                   _ct_read_manifest=lambda cid: man, _sid_owner_hash=self.owner)

    MAN = {"id": "c1", "owner": "own-t-s1", "sid": "s1",
           "files": [{"path": "a.py", "existed": True, "before_sha": "b"}, "junk"]}

    def test_get_ok_diff(self):
        r = F["_ct_get"](self.h_get(dict(self.MAN)), "c1", token="t")
        self.assertTrue(r["ok"])
        self.assertEqual(len(r["files"]), 1)
        self.assertEqual(r["files"][0]["diff"], "diff:a.py:True")
        self.assertEqual(r["files"][0]["before_sha"], "b")
        self.assertIsNone(r["files"][0]["after_sha"])

    def test_get_no_diff(self):
        r = F["_ct_get"](self.h_get(dict(self.MAN)), "c1", include_diff=False)
        self.assertNotIn("diff", r["files"][0])

    def test_get_missing_and_wrong_owner(self):
        r = F["_ct_get"](self.h_get(None), "x" * 100)
        self.assertEqual((r["ok"], r["err"], len(r["id"])), (False, "change does not exist", 64))
        r = F["_ct_get"](self.h_get(dict(self.MAN)), "c1", token="other")
        self.assertFalse(r["ok"])

    def test_get_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_ct_get"](_ns(), "c")

    def h_list(self, items):
        return _ns(_CHANGES_LOCK=threading.Lock(), _ct_index_load=lambda: items,
                   _ct_iso=lambda ts: "iso%s" % ts, _sid_owner_hash=self.owner)

    def test_list_sort_limit_filter(self):
        items = [{"id": "a", "ts": 1, "files": [{"path": "p"}]},
                 {"id": "b", "ts": 3, "owner": "own-t-s", "sid": "s"},
                 {"id": "c", "ts": 2, "owner": "zzz", "sid": "s"}]
        r = F["_ct_list"](self.h_list(items))
        self.assertEqual([c["id"] for c in r["changes"]], ["b", "c", "a"])
        self.assertEqual(r["count"], 3)
        self.assertEqual(r["changes"][2]["files"], ["p"])
        self.assertEqual(r["changes"][2]["ts_iso"], "iso1")
        r = F["_ct_list"](self.h_list(items), token="t")
        self.assertEqual([c["id"] for c in r["changes"]], ["b", "a"])
        self.assertEqual(len(F["_ct_list"](self.h_list(items), limit=1)["changes"]), 1)
        self.assertEqual(len(F["_ct_list"](self.h_list(items), limit="bad")["changes"]), 3)
        self.assertEqual(len(F["_ct_list"](self.h_list(items), limit=-5)["changes"]), 1)

    def test_list_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_ct_list"](_ns())


class _Resp:
    def __init__(self, code, data):
        self.status_code, self._d = code, data

    def json(self):
        return self._d


class TestSerpapi(unittest.TestCase):
    def mk(self, key="k", dead=False, resp=None, exc=None, requests_none=False):
        calls, marks = [], []

        def get(url, **kw):
            calls.append((url, kw))
            if exc:
                raise exc
            return resp

        h = _ns(_dead=lambda n: dead, _env_key=lambda n: key,
                _mark_dead=lambda n, s: marks.append((n, s)),
                requests=None if requests_none else _ns(get=get))
        return h, calls, marks

    def test_success(self):
        resp = _Resp(200, {"organic_results": [{"link": "u1", "title": "T", "snippet": "S"}, {"title": "nolink"}]})
        h, calls, marks = self.mk(resp=resp)
        out = F["_serpapi"](h, "q", 3)
        self.assertEqual(out, [{"url": "u1", "title": "T", "snippet": "S", "src": "serpapi"}])
        self.assertEqual(calls[0][1]["params"]["num"], 3)
        self.assertEqual(calls[0][1]["params"]["q"], "q")

    def test_gated_inputs(self):
        for kw in ({"key": ""}, {"dead": True}, {"requests_none": True}):
            h, calls, _ = self.mk(**kw)
            self.assertEqual(F["_serpapi"](h, "q"), [])
            self.assertEqual(calls, [])

    def test_bad_status_marks_dead(self):
        h, calls, marks = self.mk(resp=_Resp(429, {}))
        self.assertEqual(F["_serpapi"](h, "q"), [])
        self.assertEqual(marks, [("serpapi", 600)])

    def test_exception_and_default_n(self):
        h, calls, marks = self.mk(exc=RuntimeError("boom"))
        self.assertEqual(F["_serpapi"](h, "q"), [])
        self.assertEqual(calls[0][1]["params"]["num"], 6)

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_serpapi"](_ns(), "q")


class TestNoProgressEmpty(unittest.TestCase):
    H = _ns(_NO_PROGRESS_META_KEYS=("ok", "err"))

    def t(self, r):
        return F["_no_progress_empty"](self.H, r)

    def test_cases(self):
        for r in (None, "  ", [], (), {}, {"ok": True, "err": "x"},
                  {"a": None, "b": "", "c": [], "d": 0, "e": False}):
            with self.subTest(r=r):
                self.assertTrue(self.t(r))
        for r in ("x", [0], {"a": 1}, {"ok": 1, "z": "v"}, 5, 0):
            with self.subTest(r=r):
                self.assertFalse(self.t(r))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_no_progress_empty"](_ns(), None)


class TestRateAllow(unittest.TestCase):
    def h(self, per=3, now=1000.0, hits=None):
        return _ns(_RATE_HITS={} if hits is None else hits, _RATE_LOCK=threading.Lock(),
                   _RATE_PER_MIN=per, hashlib=hashlib, time=_ns(time=lambda: now))

    def test_limit(self):
        h = self.h(per=2)
        self.assertTrue(F["_rate_allow"](h, "t"))
        self.assertTrue(F["_rate_allow"](h, "t"))
        self.assertFalse(F["_rate_allow"](h, "t"))
        self.assertTrue(F["_rate_allow"](h, "other"))
        self.assertIn(hashlib.sha256(b"t").hexdigest()[:24], h._RATE_HITS)

    def test_window_expiry_and_anon(self):
        key = hashlib.sha256(b"anon").hexdigest()[:24]
        h = self.h(per=1, hits={key: [900.0]})
        self.assertTrue(F["_rate_allow"](h, None))
        self.assertFalse(F["_rate_allow"](h, ""))

    def test_cap_eviction(self):
        hits = {"k%d" % i: [float(i)] for i in range(4001)}
        h = self.h(per=5, hits=hits)
        self.assertTrue(F["_rate_allow"](h, "new"))
        self.assertLessEqual(len(h._RATE_HITS), 3100)

    def test_errors_fail_open(self):
        h = _ns(_RATE_HITS={}, _RATE_LOCK=threading.Lock(), _RATE_PER_MIN=1, hashlib=hashlib, time=None)
        self.assertTrue(F["_rate_allow"](h, "t"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_rate_allow"](_ns(), "t")


class TestMarketCodeloop(unittest.TestCase):
    def fake(self, modname, **fns):
        m = types.ModuleType(modname)
        for k, v in fns.items():
            setattr(m, k, v)
        return mock.patch.dict(sys.modules, {modname: m})

    def test_market_actions(self):
        fns = {"list": lambda: {"ok": 1},
               "search": lambda q: {"q": q},
               "install": lambda src, name=None, force=False: {"src": src, "name": name, "force": force},
               "uninstall": lambda n: {"un": n},
               "info": lambda n: {"info": n}}
        with self.fake("gama_market", **fns):
            M = F["_market"]
            self.assertEqual(M(None, None), {"ok": 1})
            self.assertEqual(M(None, {"action": "SEARCH", "query": "z"}), {"q": "z"})
            self.assertEqual(M(None, {"action": "install", "src": "s", "name": "n", "force": 1}),
                             {"src": "s", "name": "n", "force": True})
            self.assertEqual(M(None, {"action": "uninstall", "name": "n"}), {"un": "n"})
            self.assertEqual(M(None, {"action": "info", "name": "n"}), {"info": "n"})
            self.assertEqual(M(None, {"action": "bogus"}), {"ok": False, "err": "unknown action: bogus"})

    def test_market_error(self):
        def boom():
            raise RuntimeError("x" * 500)
        with self.fake("gama_market", list=boom):
            r = F["_market"](None, {})
        self.assertFalse(r["ok"])
        self.assertTrue(r["err"].startswith("market: "))
        self.assertLessEqual(len(r["err"]), 208)

    def test_codeloop_actions(self):
        fns = {"diagnose": lambda p, timeout: ("d", p, timeout),
               "autofix": lambda p, timeout: ("a", p, timeout),
               "loop": lambda p, iters: ("l", p, iters),
               "check": lambda paths, ruff_only: ("c", paths, ruff_only)}
        with self.fake("gama_codeloop", **fns):
            C = F["_codeloop"]
            self.assertEqual(C(None, None), ("d", "", 15.0))
            self.assertEqual(C(None, {"action": "diagnose", "path": "p", "timeout": 3}), ("d", "p", 3.0))
            self.assertEqual(C(None, {"action": "autofix", "path": "p"}), ("a", "p", 30.0))
            self.assertEqual(C(None, {"action": "loop", "path": "p"}), ("l", "p", 2))
            self.assertEqual(C(None, {"action": "loop", "path": "p", "iters": "5"}), ("l", "p", 5))
            self.assertEqual(C(None, {"action": "check", "path": "p", "ruff_only": 1}), ("c", "p", True))
            self.assertEqual(C(None, {"action": "check", "paths": ["a"], "path": "p"}), ("c", ["a"], False))
            self.assertEqual(C(None, {"action": "zzz"}), {"ok": False, "err": "unknown action: zzz"})

    def test_codeloop_errors(self):
        def perm(p, timeout):
            raise PermissionError("denied")

        def oth(p, timeout):
            raise ValueError("bad")
        with self.fake("gama_codeloop", diagnose=perm, autofix=oth, loop=lambda p, iters: 1):
            r = F["_codeloop"](None, {"action": "diagnose"})
            self.assertEqual(r, {"ok": False, "status": 403, "error": "denied"})
            r = F["_codeloop"](None, {"action": "autofix"})
            self.assertEqual(r, {"ok": False, "err": "codeloop: bad"})
            r = F["_codeloop"](None, {"action": "loop", "iters": "abc"})
            self.assertFalse(r["ok"])


class TestRfBaseline(unittest.TestCase):
    def h(self, items, check=None):
        return _ns(_EDIT_JOURNAL=_ns(lock=threading.Lock(), items=items),
                   _rf_check_text=check or (lambda t, p: ["E:" + t, "E:" + t]),
                   _rf_norm_err=lambda x: x.upper(), os=os)

    def test_found_latest(self):
        items = [{"path": "/tmp/zz_a", "before": "old"}, {"path": "/tmp/zz_b", "before": "other"},
                 {"path": "/tmp/zz_a", "before": "new"}]
        self.assertEqual(F["_rf_baseline"](self.h(items), "/tmp/zz_a"), {"E:NEW"})

    def test_not_found_and_empty(self):
        self.assertEqual(F["_rf_baseline"](self.h([{"path": "/q", "before": "x"}]), "/tmp/nope"), set())
        self.assertEqual(F["_rf_baseline"](self.h(None), "/tmp/nope"), set())

    def test_missing_before_is_empty_text(self):
        got = F["_rf_baseline"](self.h([{"path": "/tmp/p"}], lambda t, p: ["e%r" % t]), "/tmp/p")
        self.assertEqual(got, {"E''"})

    def test_check_error_swallowed(self):
        def bad(t, p):
            raise RuntimeError
        self.assertEqual(F["_rf_baseline"](self.h([{"path": "/tmp/p"}], bad), "/tmp/p"), set())

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_rf_baseline"](_ns(), "p")


class TestSlashMemory(unittest.TestCase):
    def h(self, ret):
        calls = []

        def ex(name, a):
            calls.append((name, a))
            if isinstance(ret, Exception):
                raise ret
            return ret
        return _ns(exec_tool_core=ex, json=json), calls

    def test_usage(self):
        h, calls = self.h({})
        for q in ("", "  ", None):
            self.assertEqual(F["_slash_memory_impl"](h, q), {"ok": False, "say": "Usage: /memory <query>"})
        self.assertEqual(F["_slash_memory_impl"](h), {"ok": False, "say": "Usage: /memory <query>"})
        self.assertEqual(calls, [])

    def test_ok_text_and_hits(self):
        h, calls = self.h({"ok": True, "text": "hello"})
        r = F["_slash_memory_impl"](h, " abc ")
        self.assertEqual((r["ok"], r["say"]), (True, "hello"))
        self.assertEqual(calls, [("memory_search", {"query": "abc", "k": 5})])
        h, _ = self.h({"hits": [{"a": "é"}]})
        self.assertIn("é", F["_slash_memory_impl"](h, "q")["say"])
        h, _ = self.h({"text": "x" * 5000})
        self.assertEqual(len(F["_slash_memory_impl"](h, "q")["say"]), 4000)

    def test_failures(self):
        h, _ = self.h("notdict")
        self.assertEqual(F["_slash_memory_impl"](h, "q")["say"], "memory search failed")
        h, _ = self.h({"ok": False, "err": "E" * 400})
        r = F["_slash_memory_impl"](h, "q")
        self.assertFalse(r["ok"])
        self.assertEqual(len(r["say"]), 300)
        h, _ = self.h({"ok": False})
        self.assertEqual(F["_slash_memory_impl"](h, "q")["say"], "memory search failed")
        h, _ = self.h(RuntimeError("boom"))
        self.assertEqual(F["_slash_memory_impl"](h, "q"), {"ok": False, "say": "memory error: boom"})

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_slash_memory_impl"](_ns(), "q")


class TestManagedNorm(unittest.TestCase):
    def t(self, d):
        return F["_managed_norm"](None, d)

    def test_full(self):
        r = self.t({"default": " ASK ", "deny": {"tools": ["a", " ", None, 1], "commands": ["rm"]},
                    "allow": {"tools": ["r"]}, "ask": {"tools": ["w"], "commands": ["git"]}})
        self.assertEqual(r, {"default": "ask", "deny_tools": ["a", "None", "1"], "deny_commands": ["rm"],
                             "allow_tools": ["r"], "ask_tools": ["w"], "ask_commands": ["git"]})

    def test_defaults(self):
        r = self.t({})
        self.assertEqual(r["default"], "allow")
        self.assertEqual(r["deny_tools"], [])
        self.assertEqual(self.t({"default": "weird"})["default"], "deny")
        self.assertEqual(self.t({"default": ""})["default"], "allow")  # falsy default falls back to allow
        self.assertEqual(self.t({"deny": "notdict", "allow": []})["deny_tools"], [])

    def test_errors(self):
        for bad in (None, [], "x", 3):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    self.t(bad)


class TestCapabilityGuard(unittest.TestCase):
    def h(self, ext=False, fast=None, tool=None):
        self.fast_calls, self.tool_calls = [], []

        def tf(t):
            self.fast_calls.append(t)
            return fast

        def te(n, a):
            self.tool_calls.append((n, a))
            return tool
        return _ns(_DENY_RE=re.compile(r"ne mogu|nemam pristup"), _SHOT_RE=re.compile(r"skrinshot"),
                   _external_profile=lambda: ext, _re=re, exec_tool=te, try_fast_screenshot=tf)

    def g(self, h, say, text):
        return F["_capability_guard"](h, say, text)

    def test_external_and_no_deny(self):
        self.assertEqual(self.g(self.h(ext=True), "ne mogu", "skrinshot"), "ne mogu")
        self.assertEqual(self.g(self.h(), "sve ok", "skrinshot"), "sve ok")
        self.assertEqual(self.g(self.h(), "", "t"), "")
        self.assertIsNone(self.g(self.h(), None, "t"))

    def test_screenshot(self):
        h = self.h(fast={"ok": True, "say": "SHOT"})
        r = self.g(h, "ne mogu", "skrinshot ekrana")
        self.assertTrue(r.startswith("SHOT"))
        self.assertIn("HC remote", r)
        self.assertEqual(self.fast_calls, ["skrinshot ekrana"])
        h = self.h(fast={"ok": True, "say": "S"})
        self.g(h, "ne mogu", "pokazi ekran")
        self.assertEqual(self.fast_calls, ["skrinshot pokazi ekran"])

    def test_image(self):
        h = self.h(tool={"ok": True, "say": "IMG"})
        self.assertEqual(self.g(h, "ne mogu", "generiši sliku mačke"), "IMG")
        self.assertEqual(self.tool_calls[0][0], "image")
        self.assertLessEqual(len(self.tool_calls[0][1]["prompt"]), 300)

    def test_fallback_correction(self):
        r = self.g(self.h(fast={"ok": False}), "ne mogu", "skrinshot")
        self.assertTrue(r.startswith("ne mogu\n\n(Ispravka"))
        self.assertIn("Ispravka", self.g(self.h(), "nemam pristup", "bla"))

    def test_exception_returns_say(self):
        h = self.h()
        h.try_fast_screenshot = mock.Mock(side_effect=RuntimeError)
        self.assertEqual(self.g(h, "ne mogu", "skrinshot"), "ne mogu")

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_capability_guard"](_ns(), "s", "t")


class TestPonudaFind(unittest.TestCase):
    def h(self, rows):
        self.loaded = []
        return _ns(_PONUDA_HIST=rows, _PONUDA_HIST_LOCK=threading.Lock(),
                   _ponuda_hist_load=lambda: self.loaded.append(1), _re=re)

    def test_find(self):
        rows = [{"num": "123/2024", "v": 1}, {"num": "123/2025", "v": 2}, {"num": "999", "v": 3}]
        f = F["_ponuda_hist_find_token"]
        self.assertEqual(f(self.h(rows), "ponuda 123/2024")["v"], 1)
        self.assertEqual(f(self.h(rows), "123/2025")["v"], 2)
        self.assertEqual(f(self.h(rows), "999")["v"], 3)
        self.assertEqual(f(self.h(rows), "123 / 2024")["v"], 1)
        self.assertEqual(self.loaded, [1])

    def test_last_match_wins_and_copy(self):
        rows = [{"num": "123", "v": 1}, {"num": "123/2020", "v": 2}]
        r = F["_ponuda_hist_find_token"](self.h(rows), "123")
        self.assertEqual(r["v"], 2)
        r["v"] = 9
        self.assertEqual(rows[1]["v"], 2)

    def test_negative(self):
        f = F["_ponuda_hist_find_token"]
        rows = [{"num": "123/2024"}, {"num": None}, {}]
        self.assertIsNone(f(self.h(rows), "123/2023"))
        self.assertIsNone(f(self.h(rows), "12"))
        self.assertIsNone(f(self.h(rows), None))
        self.assertIsNone(f(self.h(rows), "abc"))
        self.assertIsNone(f(self.h(rows), "777"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_ponuda_hist_find_token"](_ns(), "123")


if __name__ == "__main__":
    unittest.main()
