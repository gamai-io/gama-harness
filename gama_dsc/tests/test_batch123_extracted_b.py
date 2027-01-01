"""Batch 123 group B: wrapper forwarding (static AST) and package behavior with fake harnesses.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import base64
import hashlib
import inspect
import os
import re
import shutil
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
    "_nt3_sched_event_match": ("gama_core.runtime.nt3_sched_event_match", [("rule", NODEF), ("ev", NODEF)]),
    "_sc_try_read_file": ("gama_core.sessions.sc_try_read_file", [("text", NODEF)]),
    "_progressive_top_tools": ("gama_core.agent.progressive_top_tools",
                               [("text", NODEF), ("tools", NODEF), ("k", NODEF)]),
    "_ct_prune": ("gama_core.storage.ct_prune", []),
    "_clean_href": ("gama_core.web.clean_href", [("href", NODEF)]),
    "_bench_net_block": ("gama_core.security.bench_net_block", [("cmd", NODEF), ("sid", None)]),
    "_cwd_effective": ("gama_core.tools.cwd_effective", []),
    "_sigterm_exit": ("gama_core.runtime.sigterm_exit", [("signum", NODEF), ("frame", NODEF)]),
    "_llm_fix": ("gama_core.llm.llm_fix", [("args", NODEF)]),
    "_cli_agent": ("gama_core.agent.cli_agent", [("args", NODEF)]),
    "_episode": ("gama_core.runtime.episode", [("args", NODEF)]),
    "_slash_init_impl": ("gama_core.sessions.slash_init_impl", [("cwd", "")]),
    "_policy_text": ("gama_core.security.policy_text", [("args", NODEF)]),
    "_llm_fix_intent": ("gama_core.llm.llm_fix_intent", [("t", NODEF)]),
    "_test_snapshot": ("gama_core.storage.test_snapshot", [("cwd", NODEF)]),
}
F = {n: getattr(import_module(m), n) for n, (m, _) in SPEC.items()}
KW_FWD = {"_bench_net_block": {"sid"}, "_slash_init_impl": {"cwd"}}


def H(**kw):
    return types.SimpleNamespace(**kw)


def sig(fn):
    return [(p.name, p.default) for p in inspect.signature(fn).parameters.values()]


def harness_defs():
    return {n.name: n for n in HARNESS_TREE.body if isinstance(n, ast.FunctionDef)}


def raiser(*a, **k):
    raise RuntimeError("boom")


class TestWrappers(unittest.TestCase):
    def test_package_signatures(self):
        for n, (_, params) in SPEC.items():
            with self.subTest(fn=n):
                self.assertEqual(sig(F[n]), [("harness", NODEF)] + params)

    def test_wrapper_forwarding(self):
        defs = harness_defs()
        for n, (_, params) in SPEC.items():
            with self.subTest(fn=n):
                self.assertIn(n, defs)
                d = defs[n]
                self.assertEqual([a.arg for a in d.args.args], [p for p, _ in params])
                ret = d.body[-1]
                self.assertIsInstance(ret, ast.Return)
                call = ret.value
                self.assertEqual(call.func.id, n + "_core")
                self.assertEqual(ast.unparse(call.args[0]), "sys.modules[__name__]")
                fwd = [ast.unparse(a) for a in call.args[1:]]
                kws = {k.arg: ast.unparse(k.value) for k in call.keywords}
                for p, _ in params:
                    if p in KW_FWD.get(n, ()):
                        self.assertEqual(kws.get(p), p)
                    else:
                        self.assertIn(p, fwd)

    def test_imports_present(self):
        for n, (m, _) in SPEC.items():
            with self.subTest(fn=n):
                self.assertIn("from %s import %s as %s_core" % (m, n, n), HARNESS_SRC)

    def test_harness_defaults_preserved(self):
        defs = harness_defs()
        self.assertEqual([ast.unparse(x) for x in defs["_bench_net_block"].args.defaults], ["None"])
        self.assertEqual([ast.unparse(x) for x in defs["_slash_init_impl"].args.defaults], ["''"])


class TestNt3(unittest.TestCase):
    def test_match(self):
        f = F["_nt3_sched_event_match"]
        ev = {"method": "notifications/x", "server": "srv"}
        for rule in ("*", "mcp", "mcp:*", "notifications/x", "mcp:srv", "mcp:notifications/x",
                     "mcp:srv:notifications/x", "  mcp  "):
            self.assertTrue(f(None, rule, ev), rule)
        for rule in ("", None, "   ", "mcp:other", "mcp:srv:other", "other"):
            self.assertFalse(f(None, rule, ev), rule)
        self.assertFalse(f(None, "*", None))
        self.assertFalse(f(None, "*", "str"))
        self.assertTrue(f(None, "mcp", {}))


class TestReadFile(unittest.TestCase):
    def mk(self, ret):
        calls = []

        def call(name, a):
            calls.append((name, a))
            return ret

        return H(_re=re, _sc_call=call, _sc_hit=lambda k, d: (k, d), os=os), calls

    def test_hit_and_negative(self):
        f = F["_sc_try_read_file"]
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.txt")
            Path(p).write_text("x")
            h, calls = self.mk({"ok": True, "path": p, "lines": 3, "text": "x"})
            k, data = f(h, "read %s" % p)
            self.assertEqual(k, "read_file")
            self.assertEqual(data["lines"], 3)
            self.assertIn("3 linija", data["say"])
            self.assertEqual(calls, [("fs_read", {"path": p})])
            self.assertIsNone(f(h, "read %s/missing.txt" % d))
            self.assertIsNone(f(h, "hello world"))
            self.assertIsNone(f(h, None))
            self.assertIsNone(f(h, "read /" + "a" * 600))
            h2, _ = self.mk({"ok": False})
            self.assertIsNone(f(h2, "read %s" % p))
            h3, _ = self.mk("notdict")
            self.assertIsNone(f(h3, "pročitaj fajl %s" % p))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_sc_try_read_file"](H(), "read /x")


class TestProgressive(unittest.TestCase):
    def mk(self, reg=None, trag=None, lazy=None):
        return H(_PROGRESSIVE_CORE=("a",), _REGISTRY=reg, _TRAG=trag, _load_tool_lazy=lambda: lazy)

    def test_paths(self):
        f = F["_progressive_top_tools"]
        reg_inner = types.SimpleNamespace(ready=True, pick_tools=lambda t, tl, k, core: ["r", k])
        reg = types.SimpleNamespace(get=lambda: reg_inner)
        self.assertEqual(f(self.mk(reg=reg), "t", [], "3"), ["r", 3])
        trag = types.SimpleNamespace(pick=lambda t, tl, k, core_names: ["g", k])
        self.assertEqual(f(self.mk(trag=trag), "t", [], 2), ["g", 2])
        lazy = types.SimpleNamespace(prompt_tools=lambda t, k, tools: ["l", t, k])
        self.assertEqual(f(self.mk(lazy=lazy), None, [], 4), ["l", "", 4])
        self.assertIsNone(f(self.mk(), "t", [], 1))

    def test_errors_fall_through(self):
        f = F["_progressive_top_tools"]
        boom = types.SimpleNamespace(get=raiser)
        self.assertIsNone(f(self.mk(reg=boom), "t", [], 1))
        self.assertIsNone(f(self.mk(), "t", [], "bad"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_progressive_top_tools"](H(), "t", [], 1)


class TestCtPrune(unittest.TestCase):
    def mkh(self, base, items, idx, cmax, saved):
        return H(CHANGES_MAX=cmax, _CT_IDX=idx, _CT_ID_RE=re.compile(r"^c\d+$"),
                 _CT_INDEX_LOCK=threading.Lock(), _ct_base=lambda: base,
                 _ct_index_load=lambda: list(items), _ct_index_maybe_save=lambda: saved.append(1),
                 _ct_shutil=shutil, os=os)

    def test_prune(self):
        with tempfile.TemporaryDirectory() as base:
            ids = ["c%d" % i for i in range(5)]
            for i in ids:
                os.makedirs(os.path.join(base, i))
            items = [{"id": i, "ts": n} for n, i in enumerate(ids)]
            idx = {"items": items, "dirty": False}
            saved = []
            F["_ct_prune"](self.mkh(base, items, idx, 3, saved))
            self.assertEqual([x["id"] for x in idx["items"]], ["c2", "c3", "c4"])
            self.assertTrue(idx["dirty"])
            self.assertEqual(saved, [1])
            self.assertEqual(sorted(os.listdir(base)), ["c2", "c3", "c4"])

    def test_noop_under_limit_and_bad_ids(self):
        with tempfile.TemporaryDirectory() as base:
            os.makedirs(os.path.join(base, "keepme"))
            items = [{"id": "keepme", "ts": 1}, {"id": "c1", "ts": 2}]
            idx = {"items": items, "dirty": False}
            saved = []
            F["_ct_prune"](self.mkh(base, items, idx, 1, saved))
            self.assertTrue(os.path.isdir(os.path.join(base, "keepme")))  # invalid id not removed
            idx["dirty"] = False
            saved.clear()
            F["_ct_prune"](self.mkh(base, items, idx, 10, saved))
            self.assertFalse(idx["dirty"])
            self.assertEqual(saved, [])

    def test_swallows_and_bad_harness(self):
        h = H(CHANGES_MAX=1, _CT_IDX={}, _CT_ID_RE=None, _CT_INDEX_LOCK=None, _ct_base=None,
              _ct_index_load=raiser, _ct_index_maybe_save=None, _ct_shutil=None, os=os)
        self.assertIsNone(F["_ct_prune"](h))
        with self.assertRaises(AttributeError):
            F["_ct_prune"](H())


class TestCleanHref(unittest.TestCase):
    def test_cases(self):
        f = F["_clean_href"]
        self.assertEqual(f(None, None), "")
        self.assertEqual(f(None, "  http://a.com/?a=1&amp;b=2 "), "http://a.com/?a=1&b=2")
        self.assertEqual(f(None, "//x.org/p"), "https://x.org/p")
        enc = base64.urlsafe_b64encode(b"https://example.com/page").decode().rstrip("=")
        self.assertEqual(f(None, "https://www.bing.com/ck/a?!&u=a1" + enc + "&ntb=1"), "https://example.com/page")
        self.assertEqual(f(None, "https://duckduckgo.com/l/?uddg=https%3A%2F%2Fe.com%2Fx&rut=1"), "https://e.com/x")
        self.assertEqual(f(None, "https://www.bing.com/ck/a?u=a1"), "https://www.bing.com/ck/a?u=a1")


class TestBenchNet(unittest.TestCase):
    def mk(self, sid=""):
        logs = []
        return H(_BENCH_NET_RE=re.compile(r"(?i)\b(curl|wget|http)\b"),
                 _CUR_SID_V=types.SimpleNamespace(get=lambda: sid),
                 _re=re, log=lambda *a: logs.append(a), os=os), logs

    def test_behavior(self):
        f = F["_bench_net_block"]
        h, logs = self.mk("swe-1")
        with mock.patch.dict(os.environ, {"GAMA_BENCH_NET": "1"}):
            r = f(h, "curl http://example.com")
            self.assertFalse(r["ok"])
            self.assertEqual(r["blocked"], "bench_no_net")
            self.assertEqual(len(logs), 1)
            self.assertFalse(f(h, "curl http://localhost:8000")["ok"])  # group(1)=curl, only http* pattern exempts localhost
            self.assertIsNone(f(h, "http://localhost:8000"))
            self.assertIsNone(f(h, "ls"))
            self.assertIsNone(f(h, "  "))
            self.assertIsNone(f(h, None))
            self.assertIsNone(f(self.mk("other")[0], "curl http://a"))
            self.assertIsNotNone(f(self.mk("")[0], "wget x", sid="swebench-2"))
            self.assertIsNone(f(self.mk("swe-1")[0], "wget x", sid="nope"))
        with mock.patch.dict(os.environ, {"GAMA_BENCH_NET": "off"}):
            self.assertIsNone(f(h, "curl http://example.com"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_bench_net_block"](H(), "curl x")


class TestCwdEffective(unittest.TestCase):
    def mk(self, ext, tls_dir=None, wd="/WD"):
        return H(WORKDIR=wd, _WT_TLS=types.SimpleNamespace(dir=tls_dir), _external_profile=lambda: ext, os=os)

    def test_paths(self):
        f = F["_cwd_effective"]
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            self.assertEqual(f(self.mk(False, tls_dir=d)), d)
            self.assertEqual(f(self.mk(False, tls_dir="/nonexistent_zz")), "/WD")
            self.assertEqual(f(self.mk(False)), "/WD")
            with mock.patch.dict(os.environ, {"GAMA_PROJECT_DIR": d, "GAMA_WORKDIR": ""}):
                self.assertEqual(f(self.mk(True)), d)
                self.assertEqual(f(self.mk(False)), "/WD")
            with mock.patch.dict(os.environ, {"GAMA_PROJECT_DIR": "/nonexistent_zz", "GAMA_WORKDIR": d}):
                self.assertEqual(f(self.mk(True)), d)
            with mock.patch.dict(os.environ, {"GAMA_PROJECT_DIR": "", "GAMA_WORKDIR": ""}):
                self.assertEqual(f(self.mk(True)), os.path.realpath(os.getcwd()))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_cwd_effective"](H())


class TestSigterm(unittest.TestCase):
    def test_exit(self):
        calls = []
        fake_os = types.SimpleNamespace(_exit=lambda c: calls.append(("exit", c)))
        h = H(_sess_persist=lambda: calls.append("persist"), log=lambda *a: calls.append("log"), os=fake_os)
        F["_sigterm_exit"](h, 15, None)
        self.assertEqual(calls, ["log", "persist", ("exit", 0)])

    def test_errors_swallowed(self):
        calls = []
        fake_os = types.SimpleNamespace(_exit=lambda c: calls.append(c))
        h = H(_sess_persist=raiser, log=raiser, os=fake_os)
        F["_sigterm_exit"](h, 15, None)
        self.assertEqual(calls, [0])
        with self.assertRaises(AttributeError):
            F["_sigterm_exit"](H(), 15, None)


class TestLlmFix(unittest.TestCase):
    def test_fix_file_called(self):
        seen = {}
        mod = types.ModuleType("gama_llmfix")

        def fix_file(path, errors, llm_call=None, max_iters=2):
            seen.update(path=path, errors=errors, iters=max_iters, ans=llm_call("p"))
            return {"ok": True}

        mod.fix_file = fix_file
        h = H(llm_chat=lambda msgs, timeout: {"content": "ANS"})
        with mock.patch.dict(sys.modules, {"gama_llmfix": mod}):
            self.assertEqual(F["_llm_fix"](h, {"path": "f.py", "errors": ["e"], "max_iters": 5}), {"ok": True})
            self.assertEqual(seen, {"path": "f.py", "errors": ["e"], "iters": 5, "ans": "ANS"})
            F["_llm_fix"](h, None)
            self.assertEqual(seen["path"], "")
            self.assertEqual(seen["iters"], 2)

    def test_call_variants(self):
        mod = types.ModuleType("gama_llmfix")
        out = []
        mod.fix_file = lambda p, e, llm_call, max_iters: out.append(llm_call("x")) or {"ok": True}
        with mock.patch.dict(sys.modules, {"gama_llmfix": mod}):
            for r, exp in (({"ok": False, "content": "z"}, ""), ({"text": "T"}, "T"),
                           ("plain", "plain"), (None, "")):
                F["_llm_fix"](H(llm_chat=lambda m, timeout, r=r: r), {})
                self.assertEqual(out[-1], exp)
            F["_llm_fix"](H(llm_chat=raiser), {})
            self.assertEqual(out[-1], "")

    def test_errors(self):
        mod = types.ModuleType("gama_llmfix")
        mod.fix_file = raiser
        with mock.patch.dict(sys.modules, {"gama_llmfix": mod}):
            r = F["_llm_fix"](H(llm_chat=None), {})
            self.assertFalse(r["ok"])
            self.assertTrue(r["err"].startswith("llm_fix:"))
        with self.assertRaises(AttributeError):
            F["_llm_fix"](H(), {})


class TestCliAgent(unittest.TestCase):
    def mod(self):
        m = types.ModuleType("gama_cliagents")
        m.calls = []
        m.list_agents = lambda: ["a"]
        m.run = lambda *a, **k: m.calls.append(("run", a, k)) or {"ok": True}
        m.run_chain = lambda *a, **k: m.calls.append(("chain", a, k)) or {"ok": True}
        return m

    def test_actions(self):
        m = self.mod()
        f = F["_cli_agent"]
        with mock.patch.dict(sys.modules, {"gama_cliagents": m}):
            self.assertEqual(f(None, {"action": "LIST"}), {"ok": True, "agents": ["a"]})
            f(None, {"agent": "x", "prompt": "p", "model": "m", "timeout": 3, "cwd": "/c", "provider": "pr"})
            self.assertEqual(m.calls[-1], ("run", ("x", "p"),
                                           {"model": "m", "timeout": 3, "cwd": "/c", "provider": "pr"}))
            f(None, {"action": "run_chain", "agent": "x", "prompt": "p", "providers": "a, b,,c"})
            self.assertEqual(m.calls[-1][2]["providers"], ["a", "b", "c"])
            f(None, {"action": "run_chain", "providers": ["q"]})
            self.assertEqual(m.calls[-1][2]["providers"], ["q"])
            self.assertEqual(f(None, {"action": "zzz"}), {"ok": False, "err": "unknown action: zzz"})
            self.assertTrue(f(None, None)["ok"])  # defaults to run

    def test_exception(self):
        m = self.mod()
        m.run = raiser
        with mock.patch.dict(sys.modules, {"gama_cliagents": m}):
            r = F["_cli_agent"](None, {})
            self.assertFalse(r["ok"])
            self.assertTrue(r["err"].startswith("cli_agent:"))


class TestEpisode(unittest.TestCase):
    def mod(self):
        m = types.ModuleType("gama_episodes")
        m.log = []
        m.add = lambda *a, **k: m.log.append(("add", a, k)) or {"ok": True}
        m.search = lambda q, k, sid: m.log.append(("search", q, k, sid)) or [1]
        m.recent = lambda sid, k: m.log.append(("recent", sid, k)) or [2]
        m.stats = lambda: {"n": 0}
        m.prune = lambda keep_days: {"kept": keep_days}
        return m

    def test_actions(self):
        m = self.mod()
        f = F["_episode"]
        with mock.patch.dict(sys.modules, {"gama_episodes": m}):
            f(None, {"action": "add", "sid": "s", "text": "t", "tags": ["x"]})
            self.assertEqual(m.log[-1], ("add", ("s", "user", "t"), {"tags": ["x"], "meta": None}))
            self.assertEqual(f(None, {"query": "q"}), {"ok": True, "items": [1]})
            self.assertEqual(m.log[-1], ("search", "q", 5, None))
            self.assertEqual(f(None, {"action": "recent", "sid": "s"}), {"ok": True, "items": [2]})
            self.assertEqual(m.log[-1], ("recent", "s", 20))
            self.assertEqual(f(None, {"action": "stats"}), {"n": 0})
            self.assertEqual(f(None, {"action": "prune"}), {"kept": 90})
            self.assertEqual(f(None, {"action": "prune", "keep_days": 7}), {"kept": 7})
            self.assertEqual(f(None, {"action": "bad"}), {"ok": False, "err": "unknown action: bad"})

    def test_error(self):
        m = self.mod()
        with mock.patch.dict(sys.modules, {"gama_episodes": m}):
            r = F["_episode"](None, {"action": "search", "k": "abc"})
            self.assertFalse(r["ok"])
            self.assertTrue(r["err"].startswith("episode:"))


class TestSlashInit(unittest.TestCase):
    def test_create_and_exists(self):
        f = F["_slash_init_impl"]
        h = H(_cwd_effective=lambda: "", os=os)
        with tempfile.TemporaryDirectory() as d:
            Path(d, "b.py").write_text("")
            Path(d, ".hidden").write_text("")
            r = f(h, d)
            self.assertTrue(r["ok"])
            p = os.path.join(os.path.realpath(d), "AGENTS.md")
            self.assertEqual(r["path"], p)
            body = Path(p).read_text()
            self.assertIn("b.py", body)
            self.assertNotIn(".hidden", body)
            r2 = f(h, d)
            self.assertIn("already exists", r2["say"])

    def test_empty_missing_default(self):
        f = F["_slash_init_impl"]
        r = f(H(_cwd_effective=lambda: "/nonexistent_zz_dir", os=os))
        self.assertFalse(r["ok"])
        self.assertIn("does not exist", r["say"])
        with tempfile.TemporaryDirectory() as d:
            r = f(H(_cwd_effective=lambda: d, os=os))
            self.assertTrue(r["ok"])
            self.assertIn("(empty)", Path(r["path"]).read_text())

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_slash_init_impl"](H())


class TestPolicyText(unittest.TestCase):
    def test_flatten(self):
        f = F["_policy_text"]
        self.assertEqual(f(None, {"a": "x", "b": ["y", ("z",)], "c": {"d": "w"}, "n": 5}), "x\ny\nz\nw")
        self.assertEqual(f(None, None), "")
        self.assertEqual(f(None, "str"), "")
        self.assertEqual(f(None, {}), "")

    def test_depth_limit(self):
        f = F["_policy_text"]
        self.assertEqual(f(None, {"a": {"b": {"c": {"d": "ok"}}}}), "ok")
        self.assertEqual(f(None, {"a": {"b": {"c": {"d": {"e": "deep"}}}}}), "")


class TestLlmFixIntent(unittest.TestCase):
    def mk(self, resp):
        calls = []

        def chat(msgs, model=None, timeout=None):
            calls.append(msgs)
            if isinstance(resp, Exception):
                raise resp
            return resp

        return H(_LLM_FIX_CACHE={}, _re=re, llm_chat=chat), calls

    def test_fix_and_cache(self):
        f = F["_llm_fix_intent"]
        h, calls = self.mk({"message": {"content": ' "screenshot nodeba" '}})
        self.assertEqual(f(h, "skinrsot  nodeba"), "screenshot nodeba")
        self.assertEqual(f(h, "SKINRSOT nodeba"), "screenshot nodeba")
        self.assertEqual(len(calls), 1)
        self.assertIn("skinrsot nodeba", h._LLM_FIX_CACHE)

    def test_fallbacks(self):
        f = F["_llm_fix_intent"]
        h, _ = self.mk({"message": {"content": "same"}})
        self.assertEqual(f(h, "same"), "same")
        h, _ = self.mk({"message": {"content": "x" * 101}})
        self.assertEqual(f(h, "abc"), "abc")
        h, _ = self.mk({})
        self.assertEqual(f(h, "abc"), "abc")
        h, _ = self.mk(RuntimeError("net"))
        self.assertEqual(f(h, "Abc"), "Abc")
        self.assertEqual(h._LLM_FIX_CACHE["abc"], "Abc")

    def test_cache_clear_and_bad(self):
        f = F["_llm_fix_intent"]
        h, _ = self.mk({"message": {"content": "fixed"}})
        h._LLM_FIX_CACHE.update({"k%d" % i: "v" for i in range(501)})
        self.assertEqual(f(h, "zzz"), "fixed")
        self.assertEqual(h._LLM_FIX_CACHE, {})
        with self.assertRaises(AttributeError):
            f(H(), "x")


class TestSnapshot(unittest.TestCase):
    def mk(self):
        return H(_fh=lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest(), _re=re, os=os)

    def test_snapshot(self):
        f = F["_test_snapshot"]
        with tempfile.TemporaryDirectory() as d:
            for rel in ("test_a.py", "b_test.py", "conftest.py", "pytest.ini", "tox.ini", "main.py",
                        "sub/test_c.py", "node_modules/test_x.py", ".git/test_y.py", "__pycache__/test_z.py"):
                p = Path(d, rel)
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(rel)
            out = f(self.mk(), d)
            names = sorted(os.path.relpath(k, d) for k in out)
            self.assertEqual(names, ["b_test.py", "conftest.py", "pytest.ini", "sub/test_c.py",
                                     "test_a.py", "tox.ini"])
            self.assertTrue(all(len(v) == 16 for v in out.values()))

    def test_negative_and_boundary(self):
        f = F["_test_snapshot"]
        self.assertEqual(f(self.mk(), ""), {})
        self.assertEqual(f(self.mk(), None), {})
        self.assertEqual(f(self.mk(), "/nonexistent_zz"), {})
        with tempfile.TemporaryDirectory() as d:
            for i in range(70):
                Path(d, "test_%d.py" % i).write_text(str(i))
            self.assertEqual(len(f(self.mk(), d)), 70)  # cap only checked per directory level
            self.assertEqual(f(H(_fh=raiser, _re=re, os=os), d), {})
        with self.assertRaises(AttributeError):
            f(H(), "x")


if __name__ == "__main__":
    unittest.main()
