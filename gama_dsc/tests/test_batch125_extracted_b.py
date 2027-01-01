"""Batch 125 group B: wrapper forwarding (static AST) and package behavior with fake harnesses.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import contextvars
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
    "_supervisor_parse": ("gama_core.runtime.supervisor_parse", [("txt", NODEF)]),
    "_register_domain_tools": ("gama_core.tools.register_domain_tools", []),
    "_call_with_timeout": ("gama_core.runtime.call_with_timeout", [("fn", NODEF), ("seconds", NODEF), ("default", None)]),
    "_ui_static": ("gama_core.runtime.ui_static", [("name", NODEF)]),
    "_agents_touch": ("gama_core.runtime.agents_touch", [("sid", NODEF), ("state", None), ("tool", None), ("last_ms", None), ("path", None)]),
    "_ci_run": ("gama_core.tools.ci_run", [("args", NODEF)]),
    "_snapshot": ("gama_core.storage.snapshot", [("args", NODEF)]),
    "_rf_check_text": ("gama_core.validation.rf_check_text", [("text", NODEF), ("path", NODEF)]),
    "_approvals_prune": ("gama_core.security.approvals_prune", [("_d", NODEF), ("_now", None)]),
    "_approvals_ask_bypass": ("gama_core.security.approvals_ask_bypass", []),
    "_delegation_proof": ("gama_core.validation.delegation_proof", [("tools", NODEF)]),
    "try_fast_read_text": ("gama_core.fastpath.try_fast_read_text", [("text", NODEF)]),
    "_parse_winops": ("gama_core.tools.parse_winops", [("text", NODEF)]),
    "try_fast_vast_models": ("gama_core.fastpath.try_fast_vast_models", [("text", NODEF)]),
    "_fc_record_writes": ("gama_core.runtime.fc_record_writes", [("paths", NODEF), ("checks", None), ("sid", None)]),
}
F = {n: getattr(import_module(m), n) for n, (m, _) in SPEC.items()}
# harness wrapper default literals (in order, for trailing defaulted args)
HARNESS_DEFAULTS = {
    "_call_with_timeout": ["None"], "_agents_touch": ["None"] * 4,
    "_approvals_prune": ["None"], "_fc_record_writes": ["None", "None"],
}
# params forwarded by keyword (defaulted ones); required ones forwarded positionally
KW_FWD = {
    "_call_with_timeout": {"default"}, "_agents_touch": {"state", "tool", "last_ms", "path"},
    "_approvals_prune": {"_now"}, "_fc_record_writes": {"checks", "sid"},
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
                ret = fn.body[-1]
                self.assertIsInstance(ret, ast.Return)
                call = ret.value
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
                got = [ast.unparse(d) for d in _harness_def(name).args.defaults]
                self.assertEqual(got, defs)

    def test_core_import_alias_present(self):
        for name, (mod, _) in SPEC.items():
            with self.subTest(name=name):
                pat = r"from\s+%s\s+import\s+%s\s+as\s+%s_core" % (re.escape(mod), name, name)
                self.assertRegex(HARNESS_SRC, pat)

    def test_package_signatures(self):
        for name, (mod, params) in SPEC.items():
            with self.subTest(name=name):
                ps = list(inspect.signature(F[name]).parameters.values())
                self.assertEqual(ps[0].name, "harness")
                self.assertEqual([(p.name, p.default) for p in ps[1:]], params)

    def test_fastpath_wrappers_runtime(self):
        try:
            import gama_harness as gh
        except Exception as e:
            self.skipTest("harness import failed: %s" % e)
        for n in ("try_fast_read_text", "try_fast_vast_models"):
            f = getattr(gh, n)
            if getattr(f, "__name__", "") in ("_pub_none", "<lambda>"):
                self.skipTest("gated under external profile")
            self.assertEqual(f.__name__, n)


class TestSupervisorParse(unittest.TestCase):
    H = _ns(_re=re, json=json)

    def p(self, t):
        return F["_supervisor_parse"](self.H, t)

    def test_ok(self):
        d, r = self.p('{"verdict":"Done","x":1}')
        self.assertEqual((d["x"], r), (1, ""))

    def test_fenced(self):
        d, r = self.p('```json\n{"verdict":"continue"}\n```')
        self.assertEqual((d["verdict"], r), ("continue", ""))

    def test_negative(self):
        self.assertEqual(self.p(""), (None, "empty"))
        self.assertEqual(self.p(None), (None, "empty"))
        self.assertEqual(self.p("hello"), (None, "no_json"))
        self.assertEqual(self.p('{"verdict":"x"}'), (None, "bad_verdict"))
        r = self.p('{"verdict":}')
        self.assertIsNone(r[0])
        self.assertTrue(r[1].startswith("parse:"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_supervisor_parse"](_ns(_re=re), "x")
        with self.assertRaises(AttributeError):
            F["_supervisor_parse"](_ns(json=json), "x")


class TestRegisterDomainTools(unittest.TestCase):
    def _mods(self):
        calls = {}
        reg = types.ModuleType("gama_tools.registry")
        reg.register = lambda n, f: calls.__setitem__(n, f)
        reg.count = lambda: len(calls)
        pkg = types.ModuleType("gama_tools")
        pkg.registry = reg
        return calls, {"gama_tools": pkg, "gama_tools.registry": reg}

    def test_registers(self):
        calls, mods = self._mods()
        logs = []
        h = _ns(_register_registry_pilot=lambda: 2, kalkul=lambda *a: ("k",) + a,
                log=lambda m, *a: logs.append(m), make_pdf=lambda *a: ("pdf",) + a,
                web_fetch=lambda u, n: (u, n), zbroj=lambda e: "z:" + e)
        with mock.patch.dict(sys.modules, mods):
            F["_register_domain_tools"](h)
        self.assertEqual(set(calls), {"zbroj", "calculator", "kalkul", "make_pdf", "web_fetch"})
        self.assertEqual(calls["zbroj"]({"expr": "1+1"}), "z:1+1")
        self.assertEqual(calls["calculator"]({}), "z:")
        self.assertEqual(calls["kalkul"]({"cijena": 5}), ("k", 5, None, 17, None, None))
        self.assertEqual(calls["web_fetch"]({"q": "u"}), ("u", 6000))
        self.assertIn("pilot 2 ToolSpec", logs[-1])

    def test_registry_failure_logged(self):
        logs = []
        h = _ns(_register_registry_pilot=lambda: 0, kalkul=None, log=lambda m, *a: logs.append(m),
                make_pdf=None, web_fetch=None, zbroj=None)
        bad = types.ModuleType("gama_tools.registry")  # no register -> ImportError
        pkg = types.ModuleType("gama_tools")
        pkg.registry = bad
        with mock.patch.dict(sys.modules, {"gama_tools": pkg, "gama_tools.registry": bad}):
            F["_register_domain_tools"](h)
        self.assertTrue(logs and logs[0].startswith("TOOL_REGISTRY_V1 skip"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_register_domain_tools"](_ns())


class TestCallWithTimeout(unittest.TestCase):
    H = _ns(threading=threading)

    def test_success(self):
        self.assertEqual(F["_call_with_timeout"](self.H, lambda: 7, 1), 7)

    def test_timeout_returns_default(self):
        t0 = time.time()
        r = F["_call_with_timeout"](self.H, lambda: time.sleep(1.0), 0.1, default="d")
        self.assertEqual(r, "d")
        self.assertLess(time.time() - t0, 0.8)

    def test_exception_default(self):
        def boom():
            raise ValueError("x")
        self.assertEqual(F["_call_with_timeout"](self.H, boom, 1, default=5), 5)

    def test_bad_seconds_default(self):
        self.assertEqual(F["_call_with_timeout"](self.H, lambda: 1, "abc", default="z"), "z")

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_call_with_timeout"](_ns(), lambda: 1, 1)


class TestUiStatic(unittest.TestCase):
    def test_behavior(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as outside:
            Path(d, "a.html").write_bytes(b"<p>")
            Path(d, "b.exe").write_bytes(b"x")
            os.mkdir(os.path.join(d, "sub"))
            Path(d, "sub", "c.js").write_bytes(b"js")
            Path(outside, "o.html").write_bytes(b"o")
            h = _ns(_UI_DIR=d, _UI_MIME={".html": "text/html", ".js": "text/javascript"}, os=os)

            def u(n):
                return F["_ui_static"](h, n)
            self.assertEqual(u("a.html"), ("text/html", b"<p>"))
            self.assertEqual(u("/a.html"), ("text/html", b"<p>"))
            self.assertEqual(u("sub/c.js"), ("text/javascript", b"js"))
            self.assertIsNone(u("b.exe"))
            self.assertIsNone(u(""))
            self.assertIsNone(u(None))
            self.assertIsNone(u("a\x00.html"))
            self.assertIsNone(u("missing.html"))
            self.assertIsNone(u("../" + os.path.basename(outside) + "/o.html"))
            self.assertIsNone(u("sub"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_ui_static"](_ns(_UI_DIR="."), "a.html")


class TestAgentsTouch(unittest.TestCase):
    def mk(self):
        return _ns(_AGENTS={}, _AGENTS_LOCK=threading.Lock(), time=time)

    def test_create_default(self):
        h = self.mk()
        r = F["_agents_touch"](h, "  ")
        self.assertEqual((r["sid"], r["state"], r["tool"], r["last_ms"], r["path"]), ("default", "idle", "", 0, ""))
        self.assertIs(h._AGENTS["default"], r)

    def test_update_and_truncate(self):
        h = self.mk()
        r = F["_agents_touch"](h, "s1", state="run", tool="t" * 200, last_ms="12", path="p" * 300)
        self.assertEqual(r["state"], "run")
        self.assertEqual(len(r["tool"]), 80)
        self.assertEqual(r["last_ms"], 12)
        self.assertEqual(len(r["path"]), 160)
        since = r["since"]
        time.sleep(0.01)
        r2 = F["_agents_touch"](h, "s1", state="run")
        self.assertIs(r2, r)
        self.assertEqual(r2["since"], since)
        r3 = F["_agents_touch"](h, "s1", state="idle")
        self.assertGreater(r3["since"], since)

    def test_bad_last_ms(self):
        with self.assertRaises(ValueError):
            F["_agents_touch"](self.mk(), "s", last_ms="x")

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_agents_touch"](_ns(_AGENTS={}), "s")


class TestCiRun(unittest.TestCase):
    def fake(self):
        m = types.ModuleType("gama_cirunner")
        m.rec = []
        m.run_branch = lambda repo, base, run_tests: (m.rec.append(("b", repo, base, run_tests)) or {"ok": True})
        m.run_pr = lambda repo, pr, base, run_tests: (m.rec.append(("p", repo, pr, base, run_tests)) or {"ok": True})
        m.emit = lambda r, out: "/tmp/" + out
        return m

    def test_branch_defaults(self):
        m = self.fake()
        with mock.patch.dict(sys.modules, {"gama_cirunner": m}):
            r = F["_ci_run"](_ns(), None)
        self.assertEqual(r, {"ok": True})
        self.assertEqual(m.rec, [("b", ".", "HEAD~1", True)])

    def test_pr_and_emit(self):
        m = self.fake()
        with mock.patch.dict(sys.modules, {"gama_cirunner": m}):
            r = F["_ci_run"](_ns(), {"action": "PR", "repo": "r", "pr": 3, "base": "main", "run_tests": False, "out": "x"})
        self.assertEqual(m.rec, [("p", "r", 3, "main", False)])
        self.assertEqual(r["report_path"], "/tmp/x")

    def test_emit_error(self):
        m = self.fake()

        def bad(r, o):
            raise RuntimeError("e" * 500)
        m.emit = bad
        with mock.patch.dict(sys.modules, {"gama_cirunner": m}):
            r = F["_ci_run"](_ns(), {"out": "x"})
        self.assertEqual(len(r["emit_err"]), 200)

    def test_error(self):
        m = self.fake()
        m.run_branch = mock.Mock(side_effect=RuntimeError("boom"))
        with mock.patch.dict(sys.modules, {"gama_cirunner": m}):
            r = F["_ci_run"](_ns(), {})
        self.assertFalse(r["ok"])
        self.assertTrue(r["err"].startswith("ci_run: boom"))


class TestSnapshot(unittest.TestCase):
    def fake(self):
        m = types.ModuleType("gama_snapshot")
        m.rec = []

        def mkfn(n):
            def fn(*a, **k):
                m.rec.append((n, a, k))
                return {"ok": True, "n": n}
            return fn
        for n in ("take", "restore", "fork", "prune"):
            setattr(m, n, mkfn(n))
        setattr(m, "list", lambda: {"ok": True, "items": []})
        return m

    def run_(self, args):
        m = self.fake()
        with mock.patch.dict(sys.modules, {"gama_snapshot": m}):
            return F["_snapshot"](_ns(), args), m

    def test_list_default(self):
        self.assertEqual(self.run_(None)[0], {"ok": True, "items": []})

    def test_take(self):
        _, m = self.run_({"action": "take", "workdir": "w"})
        self.assertEqual(m.rec, [("take", ("w", "snap"), {})])

    def test_restore_fork_prune(self):
        _, m = self.run_({"action": "restore", "label": "L", "dest": "d", "force": 1})
        self.assertEqual(m.rec, [("restore", ("L", "d"), {"force": True})])
        _, m = self.run_({"action": "fork", "src": "s", "dest": "d"})
        self.assertEqual(m.rec, [("fork", ("s", "d"), {})])
        _, m = self.run_({"action": "prune"})
        self.assertEqual(m.rec, [("prune", (), {"keep": 10, "max_total_mb": 500})])

    def test_unknown_and_error(self):
        self.assertEqual(self.run_({"action": "zzz"})[0], {"ok": False, "err": "unknown action: zzz"})
        r, _ = self.run_({"action": "prune", "keep": "abc"})
        self.assertFalse(r["ok"])
        self.assertTrue(r["err"].startswith("snapshot: "))


class TestRfCheckText(unittest.TestCase):
    def test_text_written_and_cleaned(self):
        seen = {}

        def chk(p):
            seen["p"] = p
            seen["txt"] = Path(p).read_text()
            return ("e1", "e2")
        r = F["_rf_check_text"](_ns(_rf_check=chk, os=os), "print(1)", "ignored")
        self.assertEqual(r, ["e1", "e2"])
        self.assertEqual(seen["txt"], "print(1)")
        self.assertFalse(os.path.exists(seen["p"]))
        self.assertFalse(os.path.exists(os.path.dirname(seen["p"])))

    def test_none_and_error(self):
        self.assertEqual(F["_rf_check_text"](_ns(_rf_check=lambda p: None, os=os), None, ""), [])

        def boom(p):
            raise RuntimeError
        self.assertEqual(F["_rf_check_text"](_ns(_rf_check=boom, os=os), "x", ""), [])

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_rf_check_text"](_ns(os=os), "x", "")


class TestApprovalsPrune(unittest.TestCase):
    H = _ns(_approvals_max=lambda: 3, time=time)

    def test_expiry_used_and_invalid(self):
        d = {"items": {
            "a": {"id": "a", "expires": 50, "ts": 1},
            "b": {"id": "b", "expires": 50000, "ts": 2},
            "c": {"id": "c", "used": True, "used_ts": 100, "ts": 3},
            "d": {"id": "d", "used": True, "used_ts": 9000, "ts": 4},
            "e": "junk",
            "f": {"id": "f", "ts": 5},
        }}
        r = F["_approvals_prune"](self.H, d, _now=10000)
        self.assertEqual(r["version"], 1)
        self.assertEqual(set(r["items"]), {"b", "d", "f"})

    def test_cap_drops_oldest(self):
        items = {str(i): {"id": str(i), "ts": i} for i in range(1, 6)}
        r = F["_approvals_prune"](self.H, {"items": items}, _now=10)
        self.assertEqual(set(r["items"]), {"3", "4", "5"})

    def test_bad_items(self):
        self.assertEqual(F["_approvals_prune"](self.H, {"items": []}), {"version": 1, "items": {}})
        self.assertEqual(F["_approvals_prune"](self.H, {}, _now=1)["items"], {})

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_approvals_prune"](_ns(time=time), {})
        with self.assertRaises(AttributeError):
            F["_approvals_prune"](self.H, None)


class TestApprovalsAskBypass(unittest.TestCase):
    def mk(self, tok=False, sid="", owner=False, grant=False, **over):
        cv = contextvars.ContextVar("sid_t", default=sid)
        kw = dict(_CUR_SID_V=cv, _grant_active=lambda: grant, _owner_active=lambda s: owner,
                  _owner_token_ok=lambda: tok)
        kw.update(over)
        return _ns(**kw)

    def test_paths(self):
        f = F["_approvals_ask_bypass"]
        self.assertTrue(f(self.mk(tok=True)))
        self.assertTrue(f(self.mk(owner=True)))
        self.assertTrue(f(self.mk(grant=True)))
        self.assertFalse(f(self.mk()))

    def test_inner_errors_swallowed(self):
        def boom(*a):
            raise RuntimeError
        self.assertFalse(F["_approvals_ask_bypass"](self.mk(_owner_active=boom, _grant_active=boom)))
        self.assertFalse(F["_approvals_ask_bypass"](self.mk(_owner_token_ok=boom)))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_approvals_ask_bypass"](_ns())


class TestDelegationProof(unittest.TestCase):
    H = _ns(_ALIAS_TOOLS={"deleg": "delegate"}, _DELEGATION_PROOF_TOOLS={"delegate", "ask_agent"})

    def p(self, t):
        return F["_delegation_proof"](self.H, t)

    def test_positive(self):
        self.assertTrue(self.p([{"tool": "delegate", "ok": True}]))
        self.assertTrue(self.p([{"name": "DELEG", "evidence_id": "e"}]))
        self.assertTrue(self.p([{"tool": "ask_agent", "out": {"evidence": True}}]))
        self.assertTrue(self.p([{"tool": "ask_agent", "result": {"ok": True}}]))

    def test_negative(self):
        self.assertFalse(self.p(None))
        self.assertFalse(self.p([]))
        self.assertFalse(self.p(["x", {"tool": "other", "ok": True}]))
        self.assertFalse(self.p([{"tool": "delegate", "ok": "yes"}]))
        self.assertFalse(self.p([{"tool": "delegate", "out": {"ok": False}}]))
        self.assertFalse(self.p([{"tool": "delegate", "out": "ok"}]))

    def test_bad_alias_table_tolerated(self):
        h = _ns(_ALIAS_TOOLS=None, _DELEGATION_PROOF_TOOLS={"delegate"})
        self.assertTrue(F["_delegation_proof"](h, [{"tool": "delegate", "ok": True}]))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_delegation_proof"](_ns(_ALIAS_TOOLS={}), [])


class TestTryFastReadText(unittest.TestCase):
    def mk(self, off=False, roots=True, deny=False):
        return _ns(_fastpath_off=lambda: off, _fs_deny_name=lambda p: deny,
                   _nt_in_roots=lambda p: roots, _re=re, os=os)

    def test_off_and_nomatch(self):
        f = F["try_fast_read_text"]
        self.assertIsNone(f(self.mk(off=True), "read /etc/hostname"))
        self.assertIsNone(f(self.mk(), "hello"))
        self.assertIsNone(f(self.mk(), "read relative.txt"))
        self.assertIsNone(f(self.mk(), "read /etc/hostname " + "x" * 300))
        self.assertIsNone(f(self.mk(), None))

    def test_read_temp_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.realpath(os.path.join(d, "a.txt"))
            Path(p).write_text("A" * 5000)
            r = F["try_fast_read_text"](self.mk(), "read '%s'." % p)
            self.assertTrue(r["ok"])
            self.assertEqual(r["fastpath"], "read_file")
            self.assertEqual(r["say"], p + ":\n" + "A" * 4000)
            self.assertEqual(r["trajectory"][0]["args"], {"path": p})
            self.assertIsNone(F["try_fast_read_text"](self.mk(roots=False), "read " + p))
            self.assertIsNone(F["try_fast_read_text"](self.mk(deny=True), "read " + p))
            self.assertIsNone(F["try_fast_read_text"](self.mk(), "read " + d))
            self.assertIsNone(F["try_fast_read_text"](self.mk(), "read " + p + "zz"))

    def test_safe_system_path_bypasses_roots(self):
        if not os.path.isfile("/etc/hostname"):
            self.skipTest("no /etc/hostname")
        r = F["try_fast_read_text"](self.mk(roots=False), "procitaj /etc/hostname")
        self.assertTrue(r and r["ok"])

    def test_read_error(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.realpath(os.path.join(d, "a.txt"))
            Path(p).write_text("x")
            with mock.patch("builtins.open", side_effect=OSError("denied")):
                r = F["try_fast_read_text"](self.mk(), "read " + p)
            self.assertFalse(r["ok"])
            self.assertIn("Cannot read", r["say"])

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["try_fast_read_text"](_ns(_fastpath_off=lambda: True), "x")


class TestParseWinops(unittest.TestCase):
    H = _ns(
        _WIN_VERB={"minimiziraj": "min", "zatvori": "close"},
        _app_between=lambda a, m: a.strip(),
        _mach_in=lambda s: "pc1" if "pc1" in s else "",
        re=re,
    )

    def p(self, t):
        return F["_parse_winops"](self.H, t)

    def test_open(self):
        self.assertEqual(self.p("Otvori notepad na pc1"), [("open", "notepad", "pc1")])

    def test_verb(self):
        self.assertEqual(self.p("minimiziraj chrome na pc1"), [("min", "chrome", "pc1")])

    def test_empty_and_no_machine(self):
        self.assertEqual(self.p(""), [])
        self.assertEqual(self.p(None), [])
        self.assertEqual(self.p("otvori notepad na nikome"), [])
        self.assertEqual(self.p("zatvori chrome"), [])

    def test_dedup(self):
        r = self.p("otvori notepad na pc1 otvori notepad na pc1")
        self.assertEqual(r.count(("open", "notepad", "pc1")), 1)

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_parse_winops"](_ns(_WIN_VERB={}, _app_between=None, _mach_in=None), "x")


class TestTryFastVastModels(unittest.TestCase):
    def mk(self, st=None, off=False):
        return _ns(_fastpath_off=lambda: off, _re=re, _vast_state_live=lambda: st or {})

    def test_gates(self):
        f = F["try_fast_vast_models"]
        self.assertIsNone(f(self.mk(off=True), "vast modeli"))
        self.assertIsNone(f(self.mk(), "pokazi modele"))
        self.assertIsNone(f(self.mk(), "vast"))
        self.assertIsNone(f(self.mk(), "restart vast modeli"))
        self.assertIsNone(f(self.mk(), None))

    def test_output(self):
        st = {"vast": {"gpu": "RTX", "ollama": [{"name": "m1", "size_vram": 2e9}, {}], "vllm": "qwen"},
              "nodev2": {"err": "down"}}
        r = F["try_fast_vast_models"](self.mk(st), "Vast modeli GPU")
        self.assertTrue(r["ok"])
        self.assertEqual((r["fastpath"], r["steps"], r["trajectory"]), ("vast_models", 0, []))
        s = r["say"]
        self.assertIn("GPU: RTX", s)
        self.assertIn("m1 (2.0 GB VRAM), ? (0.0 GB VRAM)", s)
        self.assertIn("vLLM: qwen", s)
        self.assertIn("GPU: down", s)
        self.assertIn("nema aktivnog vLLM modela", s)

    def test_empty_state(self):
        r = F["try_fast_vast_models"](self.mk({}), "nodev2 model")
        self.assertIn("GPU: nepoznato", r["say"])
        self.assertIn("nema učitanih modela", r["say"])

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["try_fast_vast_models"](_ns(_fastpath_off=lambda: True, _re=re), "x")


class TestFcRecordWrites(unittest.TestCase):
    def mk(self, raises=False):
        notes, logs = [], []

        def note(sid, p):
            if raises:
                raise RuntimeError
            notes.append((sid, p))
        return _ns(_fc_note_write=note, log=lambda *a: logs.append(a)), notes, logs

    def test_warnings_joined_dedup(self):
        h, notes, logs = self.mk()
        r = F["_fc_record_writes"](h, ["a", "", None, "b", "c"],
                                   {"a": {"warning": "W1"}, "b": {"warning": "W1"}, "c": {"warning": "W2"}}, "s")
        self.assertEqual(r, "W1 | W2")
        self.assertEqual(notes, [("s", "a"), ("s", "b"), ("s", "c")])
        self.assertEqual(len(logs), 2)

    def test_no_warning(self):
        h, notes, _ = self.mk()
        self.assertIsNone(F["_fc_record_writes"](h, ["a"]))
        self.assertIsNone(F["_fc_record_writes"](h, None))
        self.assertEqual(notes, [(None, "a")])

    def test_note_errors_swallowed(self):
        h, _, _ = self.mk(raises=True)
        self.assertIsNone(F["_fc_record_writes"](h, ["a"], {"a": {"warning": "w"}}))

    def test_log_error_swallowed(self):
        def bad(*a):
            raise RuntimeError
        h = _ns(_fc_note_write=lambda s, p: None, log=bad)
        self.assertEqual(F["_fc_record_writes"](h, ["a"], {"a": {"warning": "w"}}), "w")

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_fc_record_writes"](_ns(log=print), [])


if __name__ == "__main__":
    unittest.main()
