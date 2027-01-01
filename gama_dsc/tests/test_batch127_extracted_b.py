"""Batch 127 group B: wrapper forwarding (static AST) and package behavior with fake harnesses.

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
import time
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
    "_ui_brief_args": ("gama_core.runtime.ui_brief_args", [("args", NODEF), ("limit", 1200)]),
    "_approve_sid_on": ("gama_core.security.approve_sid_on", [("sid", NODEF)]),
    "_perf_mark": ("gama_core.runtime.perf_mark", [("stage", NODEF), ("sid", ""), ("extra", "")]),
    "_ev_restart_ok": ("gama_core.runtime.ev_restart_ok", [("sid", NODEF), ("why", "")]),
    "_parse_constraints": ("gama_core.text.parse_constraints", [("text", NODEF)]),
    "remember_scoped": ("gama_core.memory.remember_scoped",
                        [("text", NODEF), ("kind", "fact"), ("topic", None), ("sid", None), ("source", "harness")]),
    "_agent_types_all": ("gama_core.agent.agent_types_all", []),
    "_nt6_write_text": ("gama_core.integrations.nt6_write_text", [("path", NODEF), ("text", NODEF)]),
    "_nt3_code_token_new": ("gama_core.tools.nt3_code_token_new", [("tools", None), ("sid", "")]),
    "_tool_tmo": ("gama_core.tools.tool_tmo", [("name", NODEF), ("args", None)]),
    "_tool_index": ("gama_core.tools.tool_index", []),
    "_sc_try_fleet": ("gama_core.sessions.sc_try_fleet", [("text", NODEF)]),
    "_progressive_core_list": ("gama_core.agent.progressive_core_list", [("tools", NODEF)]),
    "_mem_scope": ("gama_core.memory.mem_scope", []),
    "_tool_mode_catalog": ("gama_core.tools.tool_mode_catalog", [("admin", False)]),
}
F = {n: getattr(import_module(m), n) for n, (m, _) in SPEC.items()}
HARNESS_DEFAULTS = {
    "_ui_brief_args": ["1200"], "_perf_mark": ["''", "''"], "_ev_restart_ok": ["''"],
    "remember_scoped": ["'fact'", "None", "None", "'harness'"], "_nt3_code_token_new": ["None", "''"],
    "_tool_tmo": ["None"], "_tool_mode_catalog": ["False"],
}
KW_FWD = {
    "_ui_brief_args": {"limit"}, "_perf_mark": {"sid", "extra"}, "_ev_restart_ok": {"why"},
    "remember_scoped": {"kind", "topic", "sid", "source"}, "_nt3_code_token_new": {"tools", "sid"},
    "_tool_tmo": {"args"}, "_tool_mode_catalog": {"admin"},
}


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
        f = gh._parse_constraints
        if getattr(f, "__name__", "") in ("_pub_none", "<lambda>"):
            self.skipTest("gated under external profile")
        self.assertEqual(f("exactly 5 words")["n"], 5)
        self.assertEqual(gh._tool_mode_catalog()[0]["id"], "lean")


class TestUiBriefArgs(unittest.TestCase):
    H = _ns(_secret_scrub=lambda s: s.replace("SECRET", "***"), json=json)

    def t(self, *a, **k):
        return F["_ui_brief_args"](self.H, *a, **k)

    def test_non_dict(self):
        self.assertEqual(self.t("abc SECRET"), {"_": "abc ***"})
        self.assertEqual(self.t(None), {"_": ""})

    def test_non_dict_limit(self):
        self.assertEqual(self.t("abcdef", limit=3), {"_": "abc"})

    def test_types(self):
        out = self.t({"a": "SECRET", "b": 1, "c": None, "d": True, "e": [1, 2], "f": {"x": "y"}, "g": object})
        self.assertEqual(out["a"], "***")
        self.assertEqual((out["b"], out["c"], out["d"]), (1, None, True))
        self.assertEqual(out["e"], "[1, 2]")
        self.assertEqual(out["f"], '{"x": "y"}')
        self.assertIn("object", out["g"])

    def test_max_12_keys_and_key_trunc(self):
        out = self.t({("k%d" % i) + "x" * 50: i for i in range(20)}, limit=100000)
        self.assertEqual(len(out), 12)
        self.assertTrue(all(len(k) <= 40 for k in out))

    def test_too_long_collapses(self):
        out = self.t({"a": "x" * 500, "b": "y" * 500}, limit=200)
        self.assertEqual(list(out), ["_"])
        self.assertEqual(len(out["_"]), 200)

    def test_scrub_error_swallowed(self):
        def boom(s):
            raise RuntimeError
        self.assertEqual(F["_ui_brief_args"](_ns(_secret_scrub=boom, json=json), {"a": "x"}), {})

    def test_missing_attr_eager(self):
        with self.assertRaises(AttributeError):
            F["_ui_brief_args"](_ns(json=json), {})
        with self.assertRaises(AttributeError):
            F["_ui_brief_args"](_ns(_secret_scrub=str), {})


class TestApproveSidOn(unittest.TestCase):
    def H(self, owner_tok=False, owner_act=False, mode="", sids=None, tm=None):
        return _ns(_APPROVE_LOCK=threading.Lock(), _APPROVE_SIDS=sids if sids is not None else {},
                   _agent_mode=lambda sid: mode, _owner_active=lambda s: owner_act,
                   _owner_token_ok=lambda: owner_tok, os=os, time=tm or time)

    def t(self, h, sid="s1"):
        return F["_approve_sid_on"](h, sid)

    def test_default_false(self):
        with mock.patch.dict(os.environ, {"GAMA_APPROVE_EDITS": "0"}):
            self.assertFalse(self.t(self.H()))

    def test_env_on(self):
        for v in ("1", "true", "ON", "Yes"):
            with mock.patch.dict(os.environ, {"GAMA_APPROVE_EDITS": v}):
                self.assertTrue(self.t(self.H()), v)

    def test_owner_overrides_env(self):
        with mock.patch.dict(os.environ, {"GAMA_APPROVE_EDITS": "1"}):
            self.assertFalse(self.t(self.H(owner_tok=True)))
            self.assertFalse(self.t(self.H(owner_act=True)))

    def test_modes(self):
        with mock.patch.dict(os.environ, {"GAMA_APPROVE_EDITS": "0"}):
            self.assertTrue(self.t(self.H(mode="manual")))
            for m in ("acceptedits", "bypass", "auto"):
                self.assertFalse(self.t(self.H(mode=m, sids={"s1": time.time()})))

    def test_sid_ttl(self):
        with mock.patch.dict(os.environ, {"GAMA_APPROVE_EDITS": "0"}):
            self.assertTrue(self.t(self.H(sids={"s1": time.time() - 10})))
            self.assertFalse(self.t(self.H(sids={"s1": time.time() - 3601})))
            self.assertFalse(self.t(self.H(sids={"s2": time.time()})))

    def test_owner_check_error_ignored(self):
        h = self.H(mode="manual")
        h._owner_token_ok = mock.Mock(side_effect=RuntimeError)
        with mock.patch.dict(os.environ, {"GAMA_APPROVE_EDITS": "0"}):
            self.assertTrue(self.t(h))

    def test_missing_attr_eager(self):
        with self.assertRaises(AttributeError):
            F["_approve_sid_on"](_ns(), "s")


class TestPerfMark(unittest.TestCase):
    def H(self, logs, cur=""):
        return _ns(_CUR_SID_V=_ns(get=lambda: cur), _PERF_TLS=threading.local(), json=json,
                   log=logs.append, time=time)

    def test_logs_and_writes(self):
        logs = []
        h = self.H(logs, cur="cursid")
        with tempfile.TemporaryDirectory() as d:
            old = os.getcwd()
            os.chdir(d)
            try:
                os.makedirs("workspace")
                self.assertIsNone(F["_perf_mark"](h, "start", extra="e" * 300))
                rec = json.loads(Path("workspace/_perf.jsonl").read_text().splitlines()[0])
            finally:
                os.chdir(old)
        self.assertEqual(rec["stage"], "start")
        self.assertEqual(rec["sid"], "cursid")
        self.assertEqual(len(rec["extra"]), 120)
        self.assertIn("PHASE_TRACE_V1 stage=start", logs[0])
        self.assertTrue(h._PERF_TLS.t0)

    def test_sid_priority_and_trunc(self):
        logs = []
        h = self.H(logs, cur="cur")
        h._PERF_TLS.sid = "tls"
        with tempfile.TemporaryDirectory() as d:
            old = os.getcwd()
            os.chdir(d)  # no workspace dir -> write failure swallowed
            try:
                F["_perf_mark"](h, "s")
                F["_perf_mark"](h, "s", sid="x" * 60)
            finally:
                os.chdir(old)
        self.assertIn("sid=tls", logs[0])
        self.assertIn("sid=" + "x" * 40 + " ", logs[1])

    def test_errors_swallowed(self):
        h = self.H([])
        h.log = mock.Mock(side_effect=RuntimeError)
        self.assertIsNone(F["_perf_mark"](h, "s"))

    def test_missing_attr_eager(self):
        with self.assertRaises(AttributeError):
            F["_perf_mark"](_ns(), "s")


class TestEvRestartOk(unittest.TestCase):
    def run_ev(self, mod, why=""):
        logs = []
        with mock.patch.dict(sys.modules, {"gama_evidence": mod}):
            r = F["_ev_restart_ok"](_ns(log=logs.append), "sid1", why)
        return r, logs

    def mod(self, b=True, edits=True, green=True, repair=True):
        return _ns(get=lambda sid: {"x": 1} if b else None, has_edits=lambda b: edits,
                   green_test=lambda b: green, can_repair=lambda sid, n: repair)

    def test_green_blocks(self):
        r, logs = self.run_ev(self.mod(), "why")
        self.assertFalse(r)
        self.assertIn("GATE_RESTART_BLOCK_V1", logs[0])

    def test_green_regression_allowed(self):
        for w in ("baseline", "regression"):
            r, logs = self.run_ev(self.mod(), w)
            self.assertTrue(r)
            self.assertIn("GATE_RESTART_ALLOW_REGRESSION_V1", logs[0])

    def test_budget_spent(self):
        r, logs = self.run_ev(self.mod(green=False, repair=False))
        self.assertFalse(r)
        self.assertIn("repair budzet", logs[0])

    def test_ok_and_no_bundle(self):
        self.assertTrue(self.run_ev(self.mod(green=False))[0])
        self.assertTrue(self.run_ev(self.mod(b=False))[0])

    def test_evidence_error_returns_true(self):
        m = _ns(get=mock.Mock(side_effect=RuntimeError))
        self.assertTrue(self.run_ev(m)[0])

    def test_missing_log_eager(self):
        with self.assertRaises(AttributeError):
            F["_ev_restart_ok"](_ns(), "s")


class TestParseConstraints(unittest.TestCase):
    H = _ns(_re=re)

    def t(self, s):
        return F["_parse_constraints"](self.H, s)

    def test_empty(self):
        for s in ("", None):
            self.assertEqual(self.t(s), {"n": None, "letter": None, "include": None})

    def test_n(self):
        self.assertEqual(self.t("Write EXACTLY 7 words")["n"], 7)
        self.assertEqual(self.t("tačno 12 riječi")["n"], 12)
        self.assertIsNone(self.t("exactly 123 words")["n"])

    def test_letter(self):
        self.assertEqual(self.t("without the letter E")["letter"], "e")
        self.assertEqual(self.t("bez slova 'Z'")["letter"], "z")

    def test_include(self):
        self.assertEqual(self.t("include the word banana")["include"], "banana")
        self.assertEqual(self.t("sadrži broj 42")["include"], "42")

    def test_include_stopwords_rejected(self):
        self.assertIsNone(self.t("it contains several nested conditions")["include"])

    def test_missing_re_eager(self):
        with self.assertRaises(AttributeError):
            F["_parse_constraints"](_ns(), "x")


class TestRememberScoped(unittest.TestCase):
    def H(self, d, x5=True, calls=None):
        calls = calls if calls is not None else []

        def ex(name, args):
            calls.append((name, args))
            return {"ok": True, "tool": name}
        return _ns(SESS_DIR=d, _safe_sid=lambda s: str(s).replace("/", "_"), _x5_on=lambda: x5,
                   exec_tool=ex, os=os, time=time)

    def test_empty(self):
        self.assertEqual(F["remember_scoped"](self.H("/nonexistent"), "  "), {"ok": False, "err": "empty"})
        self.assertEqual(F["remember_scoped"](self.H("/nonexistent"), None)["err"], "empty")

    def test_sid_scoped_file(self):
        with tempfile.TemporaryDirectory() as d:
            sd = os.path.join(d, "sub")
            r = F["remember_scoped"](self.H(sd), "a\nb", sid="a/b", source="src")
            self.assertTrue(r["ok"])
            self.assertEqual(r["scope"], "sid:a/b")
            self.assertTrue(r["file"].endswith("a_b.md"))
            txt = Path(r["file"]).read_text()
            self.assertIn("[src] [sid:a/b]: a b", txt)

    def test_global_fallback(self):
        calls = []
        r = F["remember_scoped"](self.H("/nonexistent", calls=calls), "hello", kind="k", topic=" T ")
        self.assertTrue(r["ok"])
        self.assertEqual(calls[0], ("memory_write", {"topic": "T", "fact": "hello", "kind": "k"}))
        calls.clear()
        F["remember_scoped"](self.H("/nonexistent", calls=calls), "x" * 100)
        self.assertEqual(calls[0][1]["topic"], "x" * 40)

    def test_sid_but_x5_off_goes_global(self):
        calls = []
        F["remember_scoped"](self.H("/nonexistent", x5=False, calls=calls), "t", sid="s")
        self.assertEqual(calls[0][0], "memory_write")

    def test_write_error_reported(self):
        with tempfile.TemporaryDirectory() as d:
            fp = os.path.join(d, "file")
            Path(fp).write_text("x")
            r = F["remember_scoped"](self.H(fp), "t", sid="s")
            self.assertFalse(r["ok"])
            self.assertIn("Error", r["err"])

    def test_exec_tool_error(self):
        h = self.H("/x")
        h.exec_tool = mock.Mock(side_effect=ValueError("bad"))
        self.assertEqual(F["remember_scoped"](h, "t"), {"ok": False, "err": "bad"})

    def test_missing_attr_eager(self):
        with self.assertRaises(AttributeError):
            F["remember_scoped"](_ns(), "")


class TestAgentTypesAll(unittest.TestCase):
    def run_at(self, custom, builtin=None):
        builtin = builtin if builtin is not None else [{"type": "Explore"}]
        mod = _ns(as_agent_types=(lambda: custom) if not isinstance(custom, Exception)
                  else mock.Mock(side_effect=custom))
        with mock.patch.dict(sys.modules, {"gama_agent_defs": mod}):
            return F["_agent_types_all"](_ns(_AGENT_TYPES=builtin)), builtin

    def test_builtin_copied(self):
        out, b = self.run_at([])
        self.assertEqual(out, [{"type": "Explore"}])
        self.assertIsNot(out[0], b[0])

    def test_custom_appended_no_shadow(self):
        out, _ = self.run_at([{"type": "explore", "x": 1}, {"type": "Mine"}, {"type": " "}, "bad", {"type": "mine", "d": 2}])
        self.assertEqual([x["type"] for x in out], ["Explore", "Mine"])

    def test_custom_error(self):
        out, _ = self.run_at(RuntimeError())
        self.assertEqual(out, [{"type": "Explore"}])

    def test_missing_attr_eager(self):
        with self.assertRaises(AttributeError):
            F["_agent_types_all"](_ns())


class TestNt6WriteText(unittest.TestCase):
    H = _ns(os=os)

    def test_atomic_write_chmod(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a", "b.json")
            self.assertEqual(F["_nt6_write_text"](self.H, p, "hi"), p)
            self.assertEqual(Path(p).read_text(), "hi")
            self.assertEqual(os.stat(p).st_mode & 0o777, 0o600)
            self.assertEqual(os.listdir(os.path.dirname(p)), ["b.json"])
            F["_nt6_write_text"](self.H, p, "new")
            self.assertEqual(Path(p).read_text(), "new")

    def test_relative_bare_name(self):
        with tempfile.TemporaryDirectory() as d:
            old = os.getcwd()
            os.chdir(d)
            try:
                F["_nt6_write_text"](self.H, "f.txt", "")
                self.assertTrue(os.path.exists(os.path.join(d, "workspace")) or os.path.exists("f.txt"))
                self.assertEqual(Path("f.txt").read_text(), "")
            finally:
                os.chdir(old)

    def test_non_str_text_errors_and_cleanup_absent(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(TypeError):
                F["_nt6_write_text"](self.H, os.path.join(d, "x"), 123)
            self.assertFalse(os.path.exists(os.path.join(d, "x")))

    def test_missing_os_eager(self):
        with self.assertRaises(AttributeError):
            F["_nt6_write_text"](_ns(), "p", "t")


class TestNt3CodeTokenNew(unittest.TestCase):
    def H(self, allow=("a", "b"), tokens=None, cur="ownertok"):
        return _ns(_CUR_TOKEN_V=_ns(get=lambda: cur), _NT3_CODE_TOKENS=tokens if tokens is not None else {},
                   _NT3_CODE_TOK_LOCK=threading.Lock(), _nt3_code_effective_allow=lambda: set(allow), time=time)

    def test_default(self):
        h = self.H()
        tok, allow = F["_nt3_code_token_new"](h)
        self.assertTrue(tok.startswith("gct_"))
        self.assertEqual(allow, {"a", "b"})
        rec = h._NT3_CODE_TOKENS[tok]
        self.assertEqual((rec["used"], rec["sid"], rec["owner_tok"]), (0, "", "ownertok"))
        self.assertAlmostEqual(rec["exp"] - time.time(), 600, delta=5)

    def test_tools_intersection(self):
        _, allow = F["_nt3_code_token_new"](self.H(), tools=[" a ", "z", ""])
        self.assertEqual(allow, {"a"})

    def test_empty_want_gives_empty(self):
        _, allow = F["_nt3_code_token_new"](self.H(), tools=[" ", ""])
        self.assertEqual(allow, set())

    def test_sid_truncated_expired_purged(self):
        toks = {"old": {"exp": 1}, "new": {"exp": time.time() + 100}}
        h = self.H(tokens=toks)
        tok, _ = F["_nt3_code_token_new"](h, sid="s" * 200)
        self.assertNotIn("old", toks)
        self.assertIn("new", toks)
        self.assertEqual(len(toks[tok]["sid"]), 120)

    def test_token_getter_error(self):
        h = self.H()
        h._CUR_TOKEN_V = _ns(get=mock.Mock(side_effect=RuntimeError))
        tok, _ = F["_nt3_code_token_new"](h)
        self.assertEqual(h._NT3_CODE_TOKENS[tok]["owner_tok"], "")

    def test_unique(self):
        h = self.H()
        self.assertNotEqual(F["_nt3_code_token_new"](h)[0], F["_nt3_code_token_new"](h)[0])

    def test_missing_attr_eager(self):
        with self.assertRaises(AttributeError):
            F["_nt3_code_token_new"](_ns())


class TestToolTmo(unittest.TestCase):
    def H(self, su=False, nl=False, prof="lite", tmo=None):
        return _ns(DEFAULT_TOOL_TMO=60, _TOOL_TMO=tmo if tmo is not None else {"shell": 120},
                   _no_limit=lambda: nl, _profile=lambda: prof, _superadmin=lambda: su, os=os)

    def t(self, h, name, args=None):
        return F["_tool_tmo"](h, name, args)

    def test_base(self):
        self.assertEqual(self.t(self.H(), "shell"), 120)
        self.assertEqual(self.t(self.H(), "other"), 60)

    def test_bad_base_falls_back(self):
        self.assertEqual(self.t(self.H(tmo={"x": "abc"}), "x"), 60)

    def test_extension_requires_privilege(self):
        self.assertEqual(self.t(self.H(), "shell", {"timeout": 900}), 120)
        for kw in ({"su": True}, {"nl": True}, {"prof": "full"}):
            self.assertEqual(self.t(self.H(**kw), "shell", {"timeout": 900}), 900, kw)

    def test_cap_and_env(self):
        h = self.H(su=True)
        with mock.patch.dict(os.environ, {"GAMA_TOOL_MAX_TIMEOUT": ""}):
            self.assertEqual(self.t(h, "shell", {"timeout_s": 99999}), 1800)
        with mock.patch.dict(os.environ, {"GAMA_TOOL_MAX_TIMEOUT": "3600"}):
            self.assertEqual(self.t(h, "shell", {"timeout": 99999}), 3600)
        with mock.patch.dict(os.environ, {"GAMA_TOOL_MAX_TIMEOUT": "junk"}):
            self.assertEqual(self.t(h, "shell", {"timeout": 99999}), 1800)

    def test_smaller_or_bad_timeout_ignored(self):
        h = self.H(su=True)
        self.assertEqual(self.t(h, "shell", {"timeout": 10}), 120)
        self.assertEqual(self.t(h, "shell", {"timeout": "abc"}), 120)
        self.assertEqual(self.t(h, "shell", "notdict"), 120)

    def test_missing_attr_eager(self):
        with self.assertRaises(AttributeError):
            F["_tool_tmo"](_ns(), "x")


class TestToolIndex(unittest.TestCase):
    def fn(self, n):
        return {"type": "function", "function": {"name": n}}

    def test_merge(self):
        h = _ns(TOOLS=[self.fn("a"), self.fn("b")], all_tools=lambda: [self.fn("a"), {"name": "flat"}, {}])
        idx = F["_tool_index"](h)
        self.assertEqual(set(idx), {"a", "b", "flat"})
        self.assertEqual(idx["a"], {"name": "a"})

    def test_all_tools_error_falls_back(self):
        h = _ns(TOOLS=[self.fn("a")], all_tools=mock.Mock(side_effect=RuntimeError))
        self.assertEqual(set(F["_tool_index"](h)), {"a"})

    def test_none_tools(self):
        self.assertEqual(F["_tool_index"](_ns(TOOLS=None, all_tools=lambda: None)), {})

    def test_bad_entry_swallowed(self):
        h = _ns(TOOLS=[], all_tools=lambda: [self.fn("a"), 5])
        self.assertIn("a", F["_tool_index"](h))

    def test_missing_attr_eager(self):
        with self.assertRaises(AttributeError):
            F["_tool_index"](_ns(TOOLS=[]))


class TestScTryFleet(unittest.TestCase):
    def H(self, fs):
        return _ns(_re=re, _sc_hit=lambda k, d: (k, d), fleet_status=lambda: fs)

    def t(self, fs, text):
        return F["_sc_try_fleet"](self.H(fs), text)

    def test_no_match(self):
        for s in ("", None, "hello", "fleet status please"):
            self.assertIsNone(self.t({"nodes": {"a": {"ok": True}}}, s))

    def test_match_nodes(self):
        k, d = self.t({"cvorovi": {"a": {"ok": True}, "b": {"ok": False}, "c": "x"}, "ukupno": 3}, "Fleet status?")
        self.assertEqual(k, "fleet_status")
        self.assertEqual(d["on"], ["a"])
        self.assertEqual(d["off"], ["b", "c"])
        self.assertEqual((d["online"], d["total"]), (1, 3))
        self.assertIn("remote: 1/3 online: a  |  offline: b, c", d["say"])

    def test_alt_phrases_and_keys(self):
        for s in ("status remote", "remote status!", "koji čvorovi rade", "koji su cvorovi online?"):
            r = self.t({"results": {"a": {"ok": True}}}, s)
            self.assertEqual(r[1]["on"], ["a"], s)

    def test_empty_returns_none(self):
        self.assertIsNone(self.t({}, "fleet status"))
        self.assertIsNone(self.t(None, "fleet status"))

    def test_online_only(self):
        r = self.t({"online": 2, "ukupno": 4}, "fleet status")
        self.assertEqual((r[1]["online"], r[1]["total"]), (2, 4))

    def test_fleet_error_propagates(self):
        h = self.H({})
        h.fleet_status = mock.Mock(side_effect=RuntimeError("x"))
        with self.assertRaises(RuntimeError):
            F["_sc_try_fleet"](h, "fleet status")

    def test_missing_attr_eager(self):
        with self.assertRaises(AttributeError):
            F["_sc_try_fleet"](_ns(), "x")


class TestProgressiveCoreList(unittest.TestCase):
    def H(self, core):
        return _ns(_PROGRESSIVE_CORE=core, _tool_canon=lambda n: (n or "").replace("mcp_", "") or None,
                   _tool_search_core_schema=lambda: {"function": {"name": "tool_search"}, "core": True})

    def tl(self, n):
        return {"function": {"name": n}}

    def test_order_follows_core(self):
        h = self.H(["b", "tool_search", "a", "missing"])
        out = F["_progressive_core_list"](h, [self.tl("a"), self.tl("b")])
        self.assertEqual([t["function"]["name"] for t in out], ["b", "tool_search", "a"])
        self.assertTrue(out[1]["core"])

    def test_canon_match_and_first_wins(self):
        first = self.tl("mcp_x")
        out = F["_progressive_core_list"](self.H(["x"]), [first, self.tl("mcp_x")])
        self.assertIs(out[0], first)

    def test_empty_and_none(self):
        h = self.H(["a", "tool_search"])
        self.assertEqual(len(F["_progressive_core_list"](h, None)), 1)
        self.assertEqual(F["_progressive_core_list"](self.H(["a"]), []), [])

    def test_missing_attr_eager(self):
        with self.assertRaises(AttributeError):
            F["_progressive_core_list"](_ns(), [])


class TestMemScope(unittest.TestCase):
    def H(self, tok="", owner=False, sid="", scope=None):
        return _ns(_CUR_SID_V=_ns(get=lambda: sid), _CUR_TOKEN_V=_ns(get=lambda: tok),
                   _SCOPE_BY_SID=scope or {}, _is_owner_token=lambda t: owner, hashlib=hashlib)

    def test_owner(self):
        self.assertEqual(F["_mem_scope"](self.H(tok="t", owner=True)), (True, "", "global"))

    def test_other_token_hashed(self):
        r = F["_mem_scope"](self.H(tok="tok"))
        self.assertEqual(r, (False, hashlib.sha256(b"tok").hexdigest()[:12], "user"))

    def test_no_token_sid_scope(self):
        self.assertEqual(F["_mem_scope"](self.H(sid="s", scope={"s": "u9"})), (False, "u9", "user"))

    def test_no_token_no_scope_global(self):
        self.assertEqual(F["_mem_scope"](self.H(sid="s")), (True, "", "global"))

    def test_error_defaults_to_global(self):
        h = self.H()
        h._is_owner_token = mock.Mock(side_effect=RuntimeError)
        self.assertEqual(F["_mem_scope"](h), (True, "", "global"))

    def test_missing_attr_eager(self):
        with self.assertRaises(AttributeError):
            F["_mem_scope"](_ns())


class TestToolModeCatalog(unittest.TestCase):
    def test_public(self):
        out = F["_tool_mode_catalog"](_ns())
        self.assertEqual([m["id"] for m in out], ["lean", "general", "code"])
        self.assertTrue(all(m["public"] for m in out))

    def test_admin(self):
        out = F["_tool_mode_catalog"](_ns(), admin=True)
        self.assertEqual([m["id"] for m in out], ["lean", "general", "code", "max", "business", "cua"])
        self.assertFalse(any(m["public"] for m in out[3:]))

    def test_fresh_list_each_call(self):
        a = F["_tool_mode_catalog"](_ns())
        a.append(1)
        self.assertEqual(len(F["_tool_mode_catalog"](_ns())), 3)

    def test_harness_unused(self):
        self.assertEqual(F["_tool_mode_catalog"](None), F["_tool_mode_catalog"](_ns()))


if __name__ == "__main__":
    unittest.main()
