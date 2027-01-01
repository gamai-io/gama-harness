"""Batch 118 group B: wrapper forwarding (static AST) + package behavior with fake harnesses.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import builtins
import collections
import contextlib
import inspect
import os
import re
import tempfile
import threading
import types
import unittest
from importlib import import_module
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
HARNESS_TREE = ast.parse(HARNESS_SRC)
NODEF = inspect.Parameter.empty

SPEC = {
    "_rewind_snapshot": ("gama_core.storage.rewind_snapshot", [("sid", NODEF), ("model", None)]),
    "_sess_prune": ("gama_core.sessions.sess_prune", [("maxn", None)]),
    "_dev_kind": ("gama_core.tools.dev_kind", [("cwd", NODEF)]),
    "_fmt_should_skip": ("gama_core.text.fmt_should_skip", [("path", NODEF)]),
    "_ctx_dependent": ("gama_core.tools.ctx_dependent", [("text", NODEF), ("sid", None)]),
    "_deferred_tools_for": ("gama_core.agent.deferred_tools_for", [("text", NODEF), ("tools", NODEF)]),
    "_model_failure_transient": ("gama_core.llm.model_failure_transient", [("res", NODEF)]),
    "_apply_tool_limit": ("gama_core.agent.apply_tool_limit", [("tools", NODEF)]),
    "_code_toolset": ("gama_core.agent.code_toolset", [("tools", NODEF)]),
    "_rg2_commit_gate": ("gama_core.validation.rg2_commit_gate", [("repo", NODEF)]),
    "_rg2_turn_changes": ("gama_core.validation.rg2_turn_changes", [("rid", None)]),
    "_esc_begin": ("gama_core.runtime.esc_begin", [("out", NODEF), ("text", NODEF)]),
    "_hang_watchdog_loop": ("gama_core.runtime.hang_watchdog_loop", []),
    "_p2_wall_budget": ("gama_core.runtime.p2_wall_budget", [("sid", "")]),
    "_env_file_set": ("gama_core.tools.env_file_set", [("key", NODEF), ("val", NODEF)]),
}
F = {n: getattr(import_module(m), n) for n, (m, _) in SPEC.items()}


def sig(fn):
    return [(p.name, p.default) for p in inspect.signature(fn).parameters.values()]


def H(**kw):
    return types.SimpleNamespace(**kw)


def harness_func(name):
    for node in HARNESS_TREE.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    return None


def tool(n):
    return {"function": {"name": n}}


def names(out):
    return [t["function"]["name"] for t in out]


class TestSignatures(unittest.TestCase):
    def test_signatures(self):
        for n, (_, params) in SPEC.items():
            with self.subTest(n=n):
                self.assertEqual(sig(F[n]), [("harness", NODEF)] + params)


class TestWrappers(unittest.TestCase):
    def test_wrapper_forwarding(self):
        for n, (mod, params) in SPEC.items():
            with self.subTest(n=n):
                self.assertIn("from %s import %s as %s_core" % (mod, n, n), HARNESS_SRC)
                fn = harness_func(n)
                self.assertIsNotNone(fn)
                self.assertEqual([a.arg for a in fn.args.args], [p for p, _ in params])
                src = ast.get_source_segment(HARNESS_SRC, fn)
                self.assertIn("%s_core(sys.modules[__name__]" % n, src)
                want = [d for _, d in params if d is not NODEF]
                self.assertEqual([ast.literal_eval(d) for d in fn.args.defaults], want)


class TestDevKind(unittest.TestCase):
    def kind(self, files=(), dirs=()):
        with tempfile.TemporaryDirectory() as d:
            for f in files:
                p = Path(d, f)
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("x")
            for x in dirs:
                Path(d, x).mkdir(parents=True, exist_ok=True)
            return F["_dev_kind"](H(os=os), d)

    def test_markers(self):
        self.assertEqual(self.kind(["package.json"]), "node")
        self.assertEqual(self.kind(["Cargo.toml"]), "rust")
        self.assertEqual(self.kind(["go.mod"]), "go")
        self.assertEqual(self.kind(["setup.py"]), "python")
        self.assertEqual(self.kind(dirs=["tests"]), "python")

    def test_walk_and_default(self):
        self.assertEqual(self.kind(["src/a.ts"]), "node")
        self.assertEqual(self.kind(["src/a.go"]), "go")
        self.assertEqual(self.kind(["src/a.rs"]), "rust")
        self.assertEqual(self.kind(["node_modules/x/a.ts"]), "python")
        self.assertEqual(self.kind(), "python")

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_dev_kind"](H(), ".")


class TestFmtShouldSkip(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.pop("GAMA_FMT_ON_EDIT", None)

    def tearDown(self):
        os.environ.pop("GAMA_FMT_ON_EDIT", None)
        if self._old is not None:
            os.environ["GAMA_FMT_ON_EDIT"] = self._old

    def call(self, p):
        return F["_fmt_should_skip"](H(os=os), p)

    def test_cases(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.py")
            Path(p).write_text("x=1\n")
            self.assertFalse(self.call(p))
            for v in ("0", "false", "OFF", "no"):
                os.environ["GAMA_FMT_ON_EDIT"] = v
                self.assertTrue(self.call(p))
            os.environ.pop("GAMA_FMT_ON_EDIT")
            big = os.path.join(d, "big.py")
            Path(big).write_text("\n" * 1501)
            self.assertTrue(self.call(big))
            Path(big).write_text("\n" * 1500)
            self.assertFalse(self.call(big))
        self.assertTrue(self.call("/x/site-packages/a.py"))
        self.assertTrue(self.call("/x/.venv/a.py"))

    def test_many_files(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(31):
                Path(d, "f%d.py" % i).write_text("")
            self.assertTrue(self.call(os.path.join(d, "f0.py")))

    def test_nonexistent_and_none(self):
        self.assertFalse(self.call(os.path.join(tempfile.gettempdir(), "nonexistent_zz", "a.py")))
        self.assertFalse(self.call(None))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_fmt_should_skip"](H(), "a.py")


class TestCtxDependent(unittest.TestCase):
    def call(self, text, hist, sid="s"):
        return F["_ctx_dependent"](H(_re=re, _sess_deque=lambda s: hist), text, sid=sid)

    def test_cases(self):
        hist = [{"role": "user"}, {"role": "assistant"}]
        self.assertFalse(self.call("", hist))
        self.assertFalse(self.call("which is third on your list?", [{"role": "user"}]))
        self.assertTrue(self.call("a zasto je to tako dugo objasnjenje molim", hist))
        self.assertTrue(self.call("kratko", hist))
        self.assertFalse(self.call("napisi mi program koji racuna fibonacci brojeve", hist))
        self.assertFalse(self.call("kratko", hist, sid=None))

    def test_deque_error_and_bad_harness(self):
        def boom(s):
            raise RuntimeError
        self.assertFalse(F["_ctx_dependent"](H(_re=re, _sess_deque=boom), "kratko", sid="s"))
        with self.assertRaises(AttributeError):
            F["_ctx_dependent"](H(), "x")


class TestModelFailureTransient(unittest.TestCase):
    def call(self, res, reason=""):
        return F["_model_failure_transient"](H(_re=re, _model_fail_reason=lambda r: reason), res)

    def test_cases(self):
        self.assertFalse(self.call(None))
        self.assertFalse(self.call({"ok": True}))
        self.assertFalse(self.call({"free": True}))
        self.assertFalse(self.call({"budget_precheck": 1}))
        self.assertFalse(self.call({"http_status": 400}, "x"))
        self.assertTrue(self.call({"http_status": 429}, "rate"))
        self.assertTrue(self.call({"http_status": 503}, "down"))
        self.assertFalse(self.call({"http_status": 404}, "nf"))
        self.assertFalse(self.call({"http_status": 500}, "invalid request"))
        self.assertTrue(self.call({"timeout": True}, ""))
        self.assertTrue(self.call({"dead": True}, ""))
        self.assertTrue(self.call({}, "connection reset"))
        self.assertFalse(self.call({}, "something else"))
        self.assertFalse(self.call({}, "content policy"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_model_failure_transient"](H(), {})


class TestApplyToolLimit(unittest.TestCase):
    def h(self, n, prio):
        return H(_TOOL_LIMIT_PRIORITY=prio, _lean_tool_name=lambda t: t["function"]["name"],
                 _tool_limit_n=lambda: n)

    def test_cases(self):
        tools = [tool(x) for x in "abcde"]
        self.assertIs(F["_apply_tool_limit"](self.h(0, ["c"]), tools), tools)
        self.assertIs(F["_apply_tool_limit"](self.h(5, ["c"]), tools), tools)
        self.assertEqual(names(F["_apply_tool_limit"](self.h(2, ["c", "e"]), tools)), ["c", "e"])
        self.assertEqual(names(F["_apply_tool_limit"](self.h(3, ["c"]), tools)), ["c", "a", "b"])
        self.assertEqual(F["_apply_tool_limit"](self.h(2, []), "notlist"), "notlist")

    def test_errors(self):
        h = self.h(1, [])
        h._tool_limit_n = lambda: 1 / 0
        self.assertEqual(F["_apply_tool_limit"](h, [1, 2]), [1, 2])
        with self.assertRaises(AttributeError):
            F["_apply_tool_limit"](H(), [])


class TestCodeToolset(unittest.TestCase):
    def h(self):
        return H(_CODE_TOOL_KEEP=["k1"], _PM_WRITE_TOOLS=["w1"], _TOOLS_CODE=["c1"])

    def test_filter(self):
        tools = [tool(n) for n in ["c1", "k1", "fs_a", "fs_b", "lsp_x", "git_s", "gitx", "junk", "plugin__z", "w1"]]
        out = F["_code_toolset"](self.h(), tools)
        self.assertEqual(names(out), ["c1", "k1", "fs_a", "fs_b", "lsp_x", "git_s", "gitx", "w1"])

    def test_too_few_returns_original(self):
        tools = [tool("c1"), tool("junk")]
        self.assertIs(F["_code_toolset"](self.h(), tools), tools)

    def test_empty_and_errors(self):
        self.assertIsNone(F["_code_toolset"](self.h(), None))
        bad = [{"function": None}] * 3
        self.assertEqual(F["_code_toolset"](self.h(), bad), bad)
        with self.assertRaises(AttributeError):
            F["_code_toolset"](H(), [])


class TestDeferredToolsFor(unittest.TestCase):
    def h(self, mod, topup=0, k=5):
        logs = []
        return H(_deferred_k=lambda: k, _deferred_query_norm=lambda t: t.upper(),
                 _deferred_topup=lambda: topup, _load_tool_lazy=lambda: mod,
                 log=lambda *a, **kw: logs.append(a)), logs

    def test_none_module(self):
        h, _ = self.h(None)
        self.assertIsNone(F["_deferred_tools_for"](h, "x", []))

    def test_select_and_topup(self):
        calls = {}

        def pt(text, k=None, tools=None):
            calls["pt"] = (text, k)
            return [tool("a")]

        def ts(q, k=None, tools=None):
            calls["ts"] = (q, k)
            return [tool("a"), tool("b")]
        m = types.SimpleNamespace(prompt_tools=pt, tool_search=ts)
        h, _ = self.h(m, topup=3, k=2)
        out = F["_deferred_tools_for"](h, "hi", [tool("z")])
        self.assertEqual(names(out), ["a", "b"])
        self.assertEqual(calls["pt"], ("hi", 2))
        self.assertEqual(calls["ts"], ("HI", 2))

    def test_no_topup_and_errors(self):
        m = types.SimpleNamespace(prompt_tools=lambda *a, **k: [tool("a")],
                                  tool_search=lambda *a, **k: 1 / 0)
        h, _ = self.h(m, topup=0)
        self.assertEqual(len(F["_deferred_tools_for"](h, "hi", None)), 1)
        h, _ = self.h(m, topup=2)
        self.assertEqual(len(F["_deferred_tools_for"](h, "hi", None)), 1)
        m2 = types.SimpleNamespace(prompt_tools=lambda *a, **k: 1 / 0)
        h, logs = self.h(m2)
        self.assertIsNone(F["_deferred_tools_for"](h, "hi", []))
        self.assertTrue(logs)
        with self.assertRaises(AttributeError):
            F["_deferred_tools_for"](H(), "x", [])


class TestSessPrune(unittest.TestCase):
    def h(self, n):
        S = collections.OrderedDict((str(i), i) for i in range(n))
        return H(SESSIONS=S, SESSIONS_LOCK=threading.Lock(), SESS_META={str(i): 1 for i in range(n)},
                 _SESS_DELETED=set(), os=os), S

    def test_prune_oldest(self):
        h, S = self.h(5)
        self.assertEqual(F["_sess_prune"](h, 3), 2)
        self.assertEqual(list(S), ["2", "3", "4"])
        self.assertEqual(h._SESS_DELETED, {"0", "1"})
        self.assertNotIn("0", h.SESS_META)

    def test_noop_cases(self):
        h, S = self.h(3)
        self.assertEqual(F["_sess_prune"](h, 3), 0)
        self.assertEqual(F["_sess_prune"](h, 0), 0)
        self.assertEqual(F["_sess_prune"](h, -1), 0)
        self.assertEqual(len(S), 3)

    def test_env_and_invalid(self):
        h, S = self.h(3)
        old = os.environ.pop("GAMA_MAX_SESSIONS", None)
        try:
            os.environ["GAMA_MAX_SESSIONS"] = "1"
            self.assertEqual(F["_sess_prune"](h), 2)
            os.environ["GAMA_MAX_SESSIONS"] = "zz"
            self.assertEqual(F["_sess_prune"](h), 0)
        finally:
            os.environ.pop("GAMA_MAX_SESSIONS", None)
            if old is not None:
                os.environ["GAMA_MAX_SESSIONS"] = old

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_sess_prune"](H())


class TestP2WallBudget(unittest.TestCase):
    KEYS = ("GAMA_P2_WALL_S", "GAMA_P2_WALL_CHAT_S", "GAMA_CHAT_TIMEOUT", "GAMA_HARBOR_P2_WALL_S")

    def setUp(self):
        self._saved = {k: os.environ.pop(k, None) for k in self.KEYS}

    def tearDown(self):
        for k in self.KEYS:
            os.environ.pop(k, None)
            if self._saved[k] is not None:
                os.environ[k] = self._saved[k]

    def h(self, v="", by=None):
        return H(os=os, _HARBOR_BRIDGE_V=types.SimpleNamespace(get=lambda: v), _HARBOR_BRIDGE_BY_SID=by or {})

    def test_cases(self):
        f = F["_p2_wall_budget"]
        self.assertEqual(f(self.h()), 3600.0)
        self.assertEqual(f(self.h(), "swe-1"), 600.0)
        self.assertEqual(f(self.h(), "swebench-1"), 600.0)
        self.assertEqual(f(self.h("tok")), 780.0)
        self.assertEqual(f(self.h(by={"s": "x"}), "s"), 780.0)
        os.environ["GAMA_HARBOR_P2_WALL_S"] = "100"
        self.assertEqual(f(self.h("tok")), 100.0)
        os.environ["GAMA_P2_WALL_CHAT_S"] = "42"
        self.assertEqual(f(self.h()), 42.0)
        os.environ["GAMA_P2_WALL_S"] = "7"
        self.assertEqual(f(self.h(), "swe-1"), 7.0)

    def test_invalid_env(self):
        f = F["_p2_wall_budget"]
        os.environ["GAMA_P2_WALL_S"] = "bad"
        os.environ["GAMA_P2_WALL_CHAT_S"] = "bad"
        os.environ["GAMA_CHAT_TIMEOUT"] = "bad"
        self.assertEqual(f(self.h()), 3600.0)
        self.assertEqual(f(self.h(), "swe-x"), 600.0)

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_p2_wall_budget"](H(os=os))


class TestEscBegin(unittest.TestCase):
    def h(self, used=0.0, est=1.0, limits=(2, 0), opencode=False, test_ok=False):
        return H(_ESC_COUNT={}, _ESC_LOCK=threading.Lock(), _ESC_SKIPPED={}, _ESC_SPENT={},
                 _esc_est_usd=lambda: est, _esc_limits=lambda: limits, _esc_req_id=lambda: "r1",
                 _esc_used_usd=lambda: used, _is_opencode_escalation=lambda o: opencode,
                 _traj_test_ok=lambda o: test_ok)

    def test_allow(self):
        h = self.h()
        self.assertEqual(F["_esc_begin"](h, {}, "t"), (True, ""))
        self.assertEqual(h._ESC_COUNT["r1"], 1)
        self.assertIn("r1", h._ESC_SPENT)

    def test_skips(self):
        h = self.h(opencode=True)
        self.assertEqual(F["_esc_begin"](h, {}, "t"), (False, "already"))
        self.assertEqual(h._ESC_SKIPPED["r1"], "already")
        self.assertEqual(F["_esc_begin"](self.h(limits=(0, 0)), {}, "t"), (False, "cap"))
        self.assertEqual(F["_esc_begin"](self.h(test_ok=True), {}, "t"), (False, "local_tests_ok"))
        self.assertEqual(F["_esc_begin"](self.h(used=9.5, limits=(2, 10)), {}, "t"), (False, "cap"))
        self.assertEqual(F["_esc_begin"](self.h(used=9.0, limits=(2, 10)), {}, "t"), (True, ""))

    def test_second_call_cap(self):
        h = self.h(limits=(1, 0))
        self.assertTrue(F["_esc_begin"](h, {}, "t")[0])
        self.assertEqual(F["_esc_begin"](h, {}, "t"), (False, "cap"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_esc_begin"](H(), {}, "t")


class _Stop(BaseException):
    pass


class TestHangWatchdogLoop(unittest.TestCase):
    def test_bad_harness_eager(self):
        with self.assertRaises(AttributeError):
            F["_hang_watchdog_loop"](H())

    def _run(self, stale, blocked, ticks):
        logs = []
        n = {"i": 0}

        def sleep(s):
            n["i"] += 1
            if n["i"] > ticks:
                raise _Stop

        h = H(_MAIN_BLOCK={"sig": "frm"}, _dump_threads=lambda: None if not stale else "/tmp/dump",
              _main_blocked_for=lambda: blocked, _stale_requests=lambda now, after: stale,
              log=lambda *a, **k: logs.append(a), os=os, threading=threading,
              time=types.SimpleNamespace(sleep=sleep, time=lambda: 1000.0))
        with self.assertRaises(_Stop):
            F["_hang_watchdog_loop"](h)
        return logs

    def test_stale_logged_and_throttled(self):
        logs = self._run([{"age": 500}], 0, 3)
        self.assertEqual(len(logs), 1)
        self.assertIn("stale=1", logs[0][0])
        self.assertIn("dump=/tmp/dump", logs[0][0])
        self.assertEqual(logs[0][1], "warning")

    def test_main_blocked(self):
        logs = self._run([], 200, 1)
        self.assertIn("main_blocked=200s frame=frm", logs[0][0])
        self.assertIn("dump=-", logs[0][0])

    def test_quiet(self):
        self.assertEqual(self._run([], 5, 2), [])


class TestEnvFileSet(unittest.TestCase):
    def test_rootless_ok_and_err(self):
        calls = []
        fos = types.SimpleNamespace(geteuid=lambda: 1000)
        h = H(_helper_call=lambda *a, **k: (calls.append((a, k)) or {"ok": True}), os=fos)
        self.assertTrue(F["_env_file_set"](h, "K", 5))
        self.assertEqual(calls[0], (("env_set",), {"key": "K", "value": "5"}))
        h = H(_helper_call=lambda *a, **k: {"ok": False, "err": "nope"}, os=fos)
        with self.assertRaisesRegex(RuntimeError, "nope"):
            F["_env_file_set"](h, "K", "v")
        h = H(_helper_call=lambda *a, **k: None, os=fos)
        with self.assertRaisesRegex(RuntimeError, "rootless"):
            F["_env_file_set"](h, "K", "v")

    def test_root_writes_only_redirected_temp(self):
        real = os
        etc = "/etc/gama-harness.env"
        mod = import_module("gama_core.tools.env_file_set")
        with tempfile.TemporaryDirectory() as d:
            target = os.path.join(d, "gama-harness.env")

            def redir(p):
                return p.replace(etc, target)

            def fake_open(p, *a, **k):
                return builtins.open(redir(p), *a, **k)
            fos = types.SimpleNamespace(
                geteuid=lambda: 0, getpid=real.getpid,
                path=types.SimpleNamespace(exists=lambda p: real.path.exists(redir(p))),
                replace=lambda a, b: real.replace(redir(a), redir(b)))
            mod.open = fake_open
            try:
                h = H(_helper_call=lambda *a, **k: self.fail("no helper"), os=fos)
                Path(target).write_text("A=1\nK=old\n")
                F["_env_file_set"](h, "K", "new")
                self.assertEqual(Path(target).read_text(), "A=1\nK=new\n")
                F["_env_file_set"](h, "Z", "9")
                self.assertEqual(Path(target).read_text(), "A=1\nK=new\nZ=9\n")
            finally:
                del mod.open

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_env_file_set"](H(), "k", "v")


class TestRg2CommitGate(unittest.TestCase):
    def h(self, mode="warn", res=None, exc=None, mode_exc=False):
        logs, calls = [], []

        def rr(a):
            calls.append(a)
            if exc:
                raise exc
            return res

        def rm():
            if mode_exc:
                raise RuntimeError
            return mode
        return H(_rg2_compact=lambda f: list(f), _rg2_mode=rm, _rg2_timeout=lambda: 9,
                 log=lambda *a, **k: logs.append(a), review_run=rr,
                 time=types.SimpleNamespace(time=lambda: 1.0)), calls, logs

    def test_off(self):
        h, calls, _ = self.h(mode="off")
        self.assertIsNone(F["_rg2_commit_gate"](h, "/r"))
        self.assertEqual(calls, [])

    def test_enforce_block(self):
        h, calls, logs = self.h("enforce", {"findings": [{"severity": "P0"}], "ms": 5})
        r = F["_rg2_commit_gate"](h, "/r")
        self.assertTrue(r["blocked"])
        self.assertEqual(r["verdict"], "block")
        self.assertEqual(calls[0], {"repo": "/r", "base": "HEAD", "fail_on": "P0", "timeout": 9})
        self.assertEqual(r["ms"], 5)
        self.assertTrue(logs)

    def test_warn_pass_degraded(self):
        h, calls, _ = self.h("warn", {"findings": [{"severity": "P0"}]})
        r = F["_rg2_commit_gate"](h, "/r")
        self.assertFalse(r["blocked"])
        self.assertEqual(r["verdict"], "warn")
        self.assertEqual(calls[0]["fail_on"], "none")
        h, _, _ = self.h("warn", {"findings": []})
        self.assertEqual(F["_rg2_commit_gate"](h, "/r")["verdict"], "pass")
        h, _, _ = self.h("warn", {"findings": [], "degraded": True})
        r = F["_rg2_commit_gate"](h, "/r")
        self.assertEqual(r["verdict"], "degraded")
        self.assertTrue(r["degraded"])

    def test_errors(self):
        h, _, _ = self.h("enforce", exc=RuntimeError("boom"))
        r = F["_rg2_commit_gate"](h, "/r")
        self.assertEqual(r["verdict"], "degraded")
        self.assertFalse(r["blocked"])
        self.assertEqual(r["err"], "boom")
        h, _, _ = self.h(mode_exc=True, res={"findings": []})
        self.assertEqual(F["_rg2_commit_gate"](h, "/r")["mode"], "warn")
        with self.assertRaises(AttributeError):
            F["_rg2_commit_gate"](H(), "/r")


class TestRg2TurnChanges(unittest.TestCase):
    def h(self, items, cur="r1", exc=False):
        def load():
            if exc:
                raise RuntimeError
            return items
        return H(_ct_index_load=load, _ct_req_get=lambda: cur,
                 _rg2_is_code=lambda p: p.endswith(".py"))

    def f(self, path, **kw):
        d = {"path": path, "after_path": "/a", "before_sha": "1", "after_sha": "2",
             "before_path": "/b", "existed": 1}
        d.update(kw)
        return d

    def test_filter(self):
        items = [
            {"request_id": "r1", "files": [self.f("a.py"), self.f("a.py"), self.f("b.txt"),
                                           self.f("c.py", after_path=None), self.f("d.py", after_sha="1"),
                                           "bad", self.f("")]},
            {"request_id": "r2", "files": [self.f("e.py")]},
            "junk",
        ]
        out = F["_rg2_turn_changes"](self.h(items), None)
        self.assertEqual(out, [{"path": "a.py", "before_path": "/b", "after_path": "/a", "existed": True}])
        out = F["_rg2_turn_changes"](self.h(items), rid="r2")
        self.assertEqual([x["path"] for x in out], ["e.py"])

    def test_empty_rid_takes_all(self):
        items = [{"request_id": "r1", "files": [self.f("a.py")]},
                 {"request_id": "r2", "files": [self.f("b.py")]}]
        out = F["_rg2_turn_changes"](self.h(items, cur=""), None)
        self.assertEqual([x["path"] for x in out], ["a.py", "b.py"])

    def test_errors(self):
        self.assertEqual(F["_rg2_turn_changes"](self.h([], exc=True)), [])
        with self.assertRaises(AttributeError):
            F["_rg2_turn_changes"](H())


class TestRewindSnapshot(unittest.TestCase):
    def h(self, recs=None, fs=None, fail=False):
        saved, logs = {}, []

        def save(sid, r):
            saved[sid] = r
            if fail:
                raise RuntimeError("disk")
        h = H(CONFIG={"model": "cfgm"}, _rewind_fs_create=lambda sid: fs,
              _rewind_load=lambda sid: list(recs or []), _rewind_save=save,
              _rewind_sid_lock=lambda sid: contextlib.nullcontext(),
              _sess_deque=lambda sid: [1, 2, 3], _sess_model_get=lambda sid: "",
              log=lambda *a, **k: logs.append(a), os=os,
              time=types.SimpleNamespace(time=lambda: 12.3456789))
        return h, saved, logs

    def test_first(self):
        h, saved, _ = self.h(fs={"id": "fx", "files": ["f"]})
        r = F["_rewind_snapshot"](h, "s1")
        self.assertEqual(r["turn_index"], 0)
        self.assertEqual(r["messages_len"], 3)
        self.assertEqual(r["model"], "cfgm")
        self.assertEqual(r["fsundo_id"], "fx")
        self.assertEqual(r["files"], ["f"])
        self.assertEqual(r["ts"], 12.346)
        self.assertEqual(r["cwd"], os.getcwd())
        self.assertEqual(saved["s1"], [r])

    def test_increment_model_default_sid(self):
        h, saved, _ = self.h(recs=[{"turn_index": 4}])
        r = F["_rewind_snapshot"](h, None, model="m")
        self.assertEqual(r["turn_index"], 5)
        self.assertEqual(r["model"], "m")
        self.assertNotIn("fsundo_id", r)
        self.assertEqual(r["files"], [])
        self.assertIn("default", saved)

    def test_bad_index_falls_back_len(self):
        h, _, _ = self.h(recs=[{"turn_index": "x"}, {"turn_index": "y"}])
        self.assertEqual(F["_rewind_snapshot"](h, "s")["turn_index"], 2)

    def test_save_failure(self):
        h, _, logs = self.h(fail=True)
        r = F["_rewind_snapshot"](h, "s")
        self.assertFalse(r["ok"])
        self.assertIn("disk", r["err"])
        self.assertTrue(logs)

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_rewind_snapshot"](H(), "s")


if __name__ == "__main__":
    unittest.main()
