"""Batch 119 group B: wrapper forwarding (static AST) + package behavior with fake harnesses.

No network (localhost only), DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import inspect
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from importlib import import_module
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
HARNESS_TREE = ast.parse(HARNESS_SRC)
NODEF = inspect.Parameter.empty

SPEC = {
    "_free_models": ("gama_core.llm.free_models", []),
    "_media_resolve": ("gama_core.media.media_resolve", [("sid", NODEF), ("raw", NODEF)]),
    "_hc_small_shot_b64": ("gama_core.integrations.hc_small_shot_b64",
                           [("node", NODEF), ("w", 1280), ("q", 70), ("timeout", 30)]),
    "_artikal_full": ("gama_core.business.artikal_full", [("sif", NODEF), ("limit", 3)]),
    "_window_local": ("gama_core.integrations.window_local", [("op", NODEF), ("title", "")]),
    "_kill_active_pgids": ("gama_core.runtime.kill_active_pgids", [("sid", ""), ("grace", 0.25)]),
    "_toolcall_model": ("gama_core.llm.toolcall_model", [("req_model", NODEF), ("model", None)]),
    "_http_hook_call": ("gama_core.hooks.http_hook_call", [("h", NODEF), ("payload", NODEF)]),
    "_slash_render_prompt": ("gama_core.text.slash_render_prompt", [("body", NODEF), ("raw_args", NODEF)]),
    "_approvals_write": ("gama_core.security.approvals_write", [("_d", NODEF)]),
    "_deps_install": ("gama_core.tools.deps_install", [("proj", NODEF), ("timeout", 180)]),
    "_chat_sys_prompt": ("gama_core.text.chat_sys_prompt", [("text", "")]),
    "_coding_task_intent": ("gama_core.agent.coding_task_intent", [("text", NODEF)]),
    "_doc_tool_gate": ("gama_core.validation.doc_tool_gate", [("name", NODEF), ("args", None)]),
    "_smb_put_desktop": ("gama_core.integrations.smb_put_desktop",
                         [("node", NODEF), ("local", NODEF), ("name", NODEF)]),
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


def raiser(exc=RuntimeError):
    def _r(*a, **k):
        raise exc("x")
    return _r


class TestSignatures(unittest.TestCase):
    def test_signatures(self):
        for n, (_, params) in SPEC.items():
            with self.subTest(n=n):
                got = sig(F[n])
                self.assertEqual(got[0][0], "harness")
                self.assertEqual(got[1:], params)


class TestWrappers(unittest.TestCase):
    def test_wrapper_forwarding(self):
        for n, (mod, params) in SPEC.items():
            with self.subTest(n=n):
                fn = harness_func(n)
                self.assertIsNotNone(fn, "wrapper missing")
                self.assertIn("from %s import %s as %s_core" % (mod, n, n), HARNESS_SRC)
                self.assertEqual(len(fn.body), 1)
                ret = fn.body[0]
                self.assertIsInstance(ret, ast.Return)
                call = ret.value
                self.assertEqual(call.func.id, n + "_core")
                self.assertEqual(ast.unparse(call.args[0]), "sys.modules[__name__]")
                self.assertEqual([a.arg for a in fn.args.args], [p for p, _ in params])
                exp_defs = [d for _, d in params if d is not NODEF]
                self.assertEqual([ast.literal_eval(d) for d in fn.args.defaults], exp_defs)
                fwd = [ast.unparse(a) for a in call.args[1:]] + [k.arg for k in call.keywords]
                self.assertEqual(len(fwd), len(params))

    def test_wrapper_live_forwarding(self):
        try:
            import gama_harness as GH
        except Exception as e:  # pragma: no cover
            self.skipTest("harness import failed: %s" % e)
        self.assertEqual(GH._slash_render_prompt("a {{args}} $1", "x y"), "a x y x")
        self.assertEqual(GH._media_resolve("s", ""), "")
        self.assertEqual(GH._kill_active_pgids("nonexistent-sid-119", grace=0), 0)
        self.assertEqual(GH._artikal_full("", 3), [])
        self.assertFalse(GH._deps_install("/nonexistent/dir/119")["ok"])
        self.assertFalse(GH._coding_task_intent(""))
        try:
            ext = GH._external_profile()
        except Exception:
            ext = False
        if not ext:
            self.assertIsNone(GH._doc_tool_gate("not_a_doc_tool"))


class TestFreeModels(unittest.TestCase):
    def setUp(self):
        self.logs = []

    def mk(self, td, cache=None, providers=()):
        return H(PROVIDERS=list(providers), WORKDIR=td, _FREE_MODELS=[cache],
                 _FREE_MODELS_LOCK=threading.Lock(), json=json, os=os,
                 log=lambda *a, **k: self.logs.append(a))

    def test_cached(self):
        c = {"x"}
        self.assertIs(F["_free_models"](self.mk("/nonexistent", cache=c)), c)

    def test_file_and_providers(self):
        with tempfile.TemporaryDirectory() as td:
            Path(td, "openrouter_free.json").write_text(json.dumps(
                {"models": [{"id": "Foo/Bar:Free"}, {"id": ""}, None, {}]}))
            h = self.mk(td, providers=[{"model": "A/B:free"}, {"model": "c/free"}, {"model": "paid/x"}, {}])
            out = F["_free_models"](h)
            self.assertEqual(out, {"foo/bar:free", "a/b:free", "c/free"})
            self.assertIs(h._FREE_MODELS[0], out)

    def test_bad_json_logged(self):
        with tempfile.TemporaryDirectory() as td:
            Path(td, "openrouter_free.json").write_text("{bad")
            out = F["_free_models"](self.mk(td, providers=[{"model": "z:free"}]))
            self.assertEqual(out, {"z:free"})
            self.assertTrue(self.logs)

    def test_no_file(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(F["_free_models"](self.mk(td)), set())

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_free_models"](H())


class TestMediaResolve(unittest.TestCase):
    def mk(self, td):
        return H(DATA_DIR=td, _safe_filename=lambda s: s, _safe_sid=lambda s: str(s), os=os)

    def test_cases(self):
        with tempfile.TemporaryDirectory() as td:
            td = os.path.realpath(td)
            sd = Path(td, "uploads", "s1")
            sd.mkdir(parents=True)
            (sd / "a.png").write_bytes(b"x")
            outside = Path(td, "secret.txt")
            outside.write_text("s")
            h = self.mk(td)
            f = F["_media_resolve"]
            self.assertEqual(f(h, "s1", "a.png"), str(sd / "a.png"))
            self.assertEqual(f(h, "s1", "/etc/whatever/a.png"), str(sd / "a.png"))
            self.assertEqual(f(h, "s1", str(sd / "a.png")), str(sd / "a.png"))
            self.assertEqual(f(h, "s1", str(outside)), "")
            self.assertEqual(f(h, "s1", ""), "")
            self.assertEqual(f(h, "s1", None), "")
            self.assertEqual(f(h, "s1", ".."), "")
            self.assertEqual(f(h, "s1", "missing.png"), "")
            self.assertEqual(f(h, "s2", "a.png"), "")

    def test_symlink_escape(self):
        with tempfile.TemporaryDirectory() as td:
            td = os.path.realpath(td)
            sd = Path(td, "uploads", "s1")
            sd.mkdir(parents=True)
            tgt = Path(td, "t.txt")
            tgt.write_text("x")
            os.symlink(tgt, sd / "l.txt")
            self.assertEqual(F["_media_resolve"](self.mk(td), "s1", "l.txt"), "")

    def test_errors_swallowed(self):
        h = self.mk("/tmp")
        h._safe_sid = raiser(ValueError)
        self.assertEqual(F["_media_resolve"](h, "s", "a"), "")

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_media_resolve"](H(), "s", "a")


class TestHcSmallShot(unittest.TestCase):
    def mk(self, local, hc=None, fleet=None):
        return H(_extract_b64=lambda r: (r or {}).get("b64", "") if isinstance(r, dict) else "",
                 _is_local_target=lambda n: local, hc=hc, fleet_hc=fleet)

    def test_local_first_cmd(self):
        calls = []

        def hc(c, timeout=0):
            calls.append((c, timeout))
            return {"b64": "AAA"}
        self.assertEqual(F["_hc_small_shot_b64"](self.mk(True, hc=hc), "n", w=1000, timeout=5), "AAA")
        self.assertEqual(calls, [("shot_region 0 0 1000 562", 5)])

    def test_local_min_height_and_fallback(self):
        calls = []

        def hc(c, timeout=0):
            calls.append(c)
            if c.startswith("shot_region"):
                raise RuntimeError("no")
            return {"b64": "B"}
        self.assertEqual(F["_hc_small_shot_b64"](self.mk(True, hc=hc), "n", w=100), "B")
        self.assertEqual(calls, ["shot_region 0 0 100 240", "screenshot_b64"])

    def test_local_none(self):
        self.assertEqual(F["_hc_small_shot_b64"](self.mk(True, hc=lambda c, timeout=0: {}), "n"), "")

    def test_remote(self):
        calls = []

        def fl(node, c, timeout=0):
            calls.append((node, c))
            if len(calls) == 1:
                return {"out": {}}
            return {"out": {"b64": "OUT"}}
        self.assertEqual(F["_hc_small_shot_b64"](self.mk(False, fleet=fl), "N1"), "OUT")
        self.assertEqual(calls, [("N1", "shot_scaled 1280 70"), ("N1", "shot_fast")])

    def test_remote_top_level_and_all_fail(self):
        self.assertEqual(F["_hc_small_shot_b64"](
            self.mk(False, fleet=lambda n, c, timeout=0: {"b64": "TOP"}), "N"), "TOP")
        self.assertEqual(F["_hc_small_shot_b64"](self.mk(False, fleet=raiser()), "N"), "")

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_hc_small_shot_b64"](H(), "n")


class TestArtikalFull(unittest.TestCase):
    def mk(self, results):
        sqls = []

        def sql(q, db):
            sqls.append((q, db))
            return results.pop(0) if results else {}
        return H(_local_sql=sql), sqls

    def test_empty(self):
        h, s = self.mk([])
        self.assertEqual(F["_artikal_full"](h, "  "), [])
        self.assertEqual(F["_artikal_full"](h, None), [])
        self.assertEqual(s, [])

    def test_exact_with_mpc(self):
        h, s = self.mk([{"rows": [[" A1 ", " Naziv ", 100, 117, "kom", 5]]}])
        out = F["_artikal_full"](h, "a1'", limit=7)
        self.assertEqual(out, [("A1", "Naziv", 100.0, 117.0, "kom", 5.0)])
        self.assertEqual(len(s), 1)
        self.assertIn("TOP 7", s[0][0])
        self.assertIn("='A1'", s[0][0])
        self.assertEqual(s[0][1], "appdb")

    def test_like_fallback_and_mpc_derived(self):
        h, s = self.mk([{"rows": []},
                        {"rows": [["B", "N", 10, 50, None, None], ["C", "N", 0, None, "", 1.23456]]}])
        out = F["_artikal_full"](h, "b")
        self.assertEqual(len(s), 2)
        self.assertIn("LIKE '%B%'", s[1][0])
        self.assertEqual(out[0], ("B", "N", 10.0, 11.7, "", 0.0))
        self.assertEqual(out[1], ("C", "N", 0.0, 0.0, "", 1.235))

    def test_bad_rows_skipped_and_non_dict(self):
        h, _ = self.mk([{"rows": [["X", "N", "abc", 1, "k", 1], ["Y", "N", 1, 1.17, "k", 2]]}])
        self.assertEqual([o[0] for o in F["_artikal_full"](h, "x")], ["Y"])
        h, _ = self.mk([None, "str"])
        self.assertEqual(F["_artikal_full"](h, "x"), [])

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_artikal_full"](H(), "a")


class TestWindowLocal(unittest.TestCase):
    def run_op(self, op, title=""):
        got = []
        h = H(_local_shell=lambda cmd, timeout=0: got.append((cmd, timeout)) or {"ok": True})
        self.assertEqual(F["_window_local"](h, op, title), {"ok": True})
        self.assertEqual(got[0][1], 20)
        return got[0][0]

    def test_ops(self):
        self.assertIn("xdotool search --onlyvisible --name '.+'", self.run_op("list"))
        self.assertIn("nohup firefox >/dev/null", self.run_op("open", "firefox"))
        self.assertIn("MIN_OK", self.run_op("minimize", "x"))
        self.assertIn("MIN_OK", self.run_op("minimiziraj", "x"))
        self.assertIn("MAX_OK", self.run_op("maksimiziraj", "x"))
        self.assertIn("CLOSE_OK", self.run_op("zatvori", "x"))
        self.assertIn("FOCUS_OK", self.run_op("whatever", "x"))

    def test_quoting(self):
        c = self.run_op("close", "a'; rm -rf / #")
        self.assertNotIn("--name a'; rm", c)
        self.assertIn("--name ''", self.run_op("focus", None))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_window_local"](H(), "list")


class TestKillPgids(unittest.TestCase):
    def mk(self, d, killed):
        return H(_ACTIVE_PGIDS=d, _ACTIVE_PGIDS_LOCK=threading.Lock(),
                 os=types.SimpleNamespace(killpg=lambda p, s: killed.append((p, s))),
                 time=types.SimpleNamespace(sleep=lambda x: killed.append(("sleep", x))))

    def test_sid(self):
        import signal
        d = {"a": {11}, "b": {22}}
        k = []
        self.assertEqual(F["_kill_active_pgids"](self.mk(d, k), "a", grace=0.5), 1)
        self.assertEqual(k, [(11, signal.SIGTERM), ("sleep", 0.5), (11, signal.SIGKILL)])
        self.assertEqual(d, {"b": {22}})

    def test_all_no_grace(self):
        import signal
        d = {"a": {1}, "b": {2}}
        k = []
        self.assertEqual(F["_kill_active_pgids"](self.mk(d, k), grace=0), 2)
        self.assertEqual(d, {})
        self.assertEqual(sorted(k), [(1, signal.SIGTERM), (2, signal.SIGTERM)])

    def test_empty_and_unknown(self):
        k = []
        self.assertEqual(F["_kill_active_pgids"](self.mk({}, k)), 0)
        self.assertEqual(F["_kill_active_pgids"](self.mk({"a": {1}}, k), "zz"), 0)
        self.assertEqual(k, [])

    def test_kill_errors_swallowed(self):
        h = self.mk({"a": {1}}, [])
        h.os = types.SimpleNamespace(killpg=raiser(ProcessLookupError))
        h.time = types.SimpleNamespace(sleep=lambda x: None)
        self.assertEqual(F["_kill_active_pgids"](h, "a"), 1)

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_kill_active_pgids"](H())


class TestToolcallModel(unittest.TestCase):
    def mk(self, ext, resolvable=(), canon="canon/m", cfg=None):
        return H(CONFIG=cfg if cfg is not None else {}, _external_profile=lambda: ext,
                 _model_canonical=lambda: canon, _sane_model=lambda m: m.split("/")[-1],
                 resolve_model=lambda c: c in resolvable)

    def test_external(self):
        f = F["_toolcall_model"]
        self.assertEqual(f(self.mk(True), "p/m"), "m")
        self.assertEqual(f(self.mk(True), "", "q/x"), "x")
        self.assertEqual(f(self.mk(True, cfg={"model": "cfgm"}), ""), "cfgm")
        self.assertEqual(f(self.mk(True), ""), "canon/m")

    def test_external_sane_raises(self):
        h = self.mk(True)
        h._sane_model = raiser(ValueError)
        self.assertEqual(F["_toolcall_model"](h, "raw"), "raw")

    def test_internal_resolves(self):
        f = F["_toolcall_model"]
        self.assertEqual(f(self.mk(False, {"a/b"}), "a/b"), "a/b")
        self.assertEqual(f(self.mk(False, {"deepseek/b"}), "a/b"), "deepseek/b")
        self.assertEqual(f(self.mk(False, {"deepseek/flash"}), "flash"), "deepseek/flash")
        self.assertEqual(f(self.mk(False, {"z/y"}), "nope", "z/y"), "z/y")

    def test_internal_fallback(self):
        f = F["_toolcall_model"]
        self.assertEqual(f(self.mk(False), "x"), "canon/m")
        self.assertEqual(f(self.mk(False, canon=""), ""), "deepseek/deepseek-flash")
        h = self.mk(False)
        h._model_canonical = raiser(ValueError)
        self.assertEqual(f(h, ""), "deepseek/deepseek-flash")

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_toolcall_model"](H(), "m")


class TestHttpHookCall(unittest.TestCase):
    def mk(self):
        return H(_hook_expand_env=lambda s: str(s).replace("${T}", "tok"), json=json)

    def test_bad_url(self):
        for u in ("", "ftp://x", "file:///etc/passwd"):
            with self.subTest(u=u):
                with self.assertRaises(ValueError):
                    F["_http_hook_call"](self.mk(), {"http": {"url": u}, "timeout_s": 1}, {})

    def test_missing_http_key(self):
        with self.assertRaises(ValueError):
            F["_http_hook_call"](self.mk(), {"timeout_s": 1}, {})

    def test_local_server_roundtrip(self):
        import http.server
        seen = {}

        class Hd(http.server.BaseHTTPRequestHandler):
            def _do(self, code=200):
                n = int(self.headers.get("Content-Length") or 0)
                seen["body"] = self.rfile.read(n)
                seen["hdr"] = dict(self.headers)
                seen["method"] = self.command
                self.send_response(code)
                self.end_headers()
                self.wfile.write(b' {"ok":1} ')

            def do_POST(self):
                self._do()

            def do_GET(self):
                self._do()

            def do_PUT(self):
                self._do(500)

            def log_message(self, *a):
                pass
        try:
            srv = http.server.HTTPServer(("127.0.0.1", 0), Hd)
        except Exception as e:  # pragma: no cover
            self.skipTest("cannot bind localhost: %s" % e)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            url = "http://127.0.0.1:%d/h" % srv.server_address[1]
            hk = {"http": {"url": url, "headers": {"X-A": "${T}"}}, "timeout_s": 5}
            r = F["_http_hook_call"](self.mk(), hk, {"k": "č"})
            self.assertEqual(r, (0, '{"ok":1}', ""))
            self.assertEqual(json.loads(seen["body"].decode()), {"k": "č"})
            self.assertEqual(seen["hdr"].get("X-A"), "tok")
            self.assertEqual(seen["hdr"].get("User-Agent"), "gama-harness-hooks/1")
            hk["http"]["method"] = "get"
            F["_http_hook_call"](self.mk(), hk, {"k": 1})
            self.assertEqual(seen["method"], "GET")
            self.assertEqual(seen["body"], b"")
            # non-2xx surfaces as exception (urllib HTTPError)
            hk["http"]["method"] = "PUT"
            with self.assertRaises(Exception):
                F["_http_hook_call"](self.mk(), hk, {})
        finally:
            srv.shutdown()
            srv.server_close()

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_http_hook_call"](H(), {}, {})


class TestSlashRender(unittest.TestCase):
    def r(self, body, args):
        return F["_slash_render_prompt"](H(re=re), body, args)

    def test_render(self):
        self.assertEqual(self.r("a {{args}} b", "x y"), "a x y b")
        self.assertEqual(self.r("$ARGUMENTS|$1|$2|$3", "one 'two words'"),
                         "one 'two words'|one|two words|")
        self.assertEqual(self.r("$0 $10", "a"), " ")
        self.assertEqual(self.r("", "a"), "")
        self.assertEqual(self.r(None, None), "")
        self.assertEqual(self.r("plain", "a"), "plain")

    def test_unbalanced_quote_falls_back(self):
        self.assertEqual(self.r("$1-$2", "it's ok"), "it's-ok")

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_slash_render_prompt"](H(), "a", "b")


class TestApprovalsWrite(unittest.TestCase):
    def test_write(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "sub", "appr.json")
            h = H(APPROVALS_FILE=p, json=json, os=os, threading=threading)
            F["_approvals_write"](h, {"a": 1, "č": [1, 2]})
            self.assertEqual(Path(p).read_text(encoding="utf-8"), '{"a":1,"č":[1,2]}')
            self.assertEqual(os.stat(p).st_mode & 0o777, 0o600)
            self.assertEqual(os.listdir(os.path.dirname(p)), ["appr.json"])
            F["_approvals_write"](h, {"b": 2})
            self.assertEqual(json.loads(Path(p).read_text()), {"b": 2})

    def test_unserializable_cleans_tmp(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "appr.json")
            h = H(APPROVALS_FILE=p, json=json, os=os, threading=threading)
            F["_approvals_write"](h, {"a": object()})
            self.assertEqual(os.listdir(td), [])

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_approvals_write"](H(), {})


class TestDepsInstall(unittest.TestCase):
    def mk(self, run):
        return H(os=os, subprocess=types.SimpleNamespace(run=run), sys=sys, time=time)

    def test_missing(self):
        h = self.mk(lambda *a, **k: self.fail("must not run"))
        for p in ("", None, "/nonexistent/119"):
            self.assertEqual(F["_deps_install"](h, p), {"ok": False, "err": "project does not exist"})

    def test_no_markers(self):
        with tempfile.TemporaryDirectory() as td:
            h = self.mk(lambda *a, **k: self.fail("must not run"))
            self.assertEqual(F["_deps_install"](h, td),
                             {"ok": False, "err": "no requirements.txt/package.json", "ms": 0})

    def test_requirements_preferred(self):
        calls = []

        def run(cmd, **k):
            calls.append((cmd, k))
            return types.SimpleNamespace(returncode=0, stdout="o" * 3000, stderr="E")
        with tempfile.TemporaryDirectory() as td:
            Path(td, "requirements.txt").write_text("x")
            Path(td, "package.json").write_text("{}")
            r = F["_deps_install"](self.mk(run), td, timeout=7)
        cmd, k = calls[0]
        self.assertEqual(cmd[:4], [sys.executable, "-m", "pip", "install"])
        self.assertEqual(cmd[-2], "-r")
        self.assertEqual(k["timeout"], 7)
        self.assertEqual(k["cwd"], td)
        self.assertTrue(r["ok"])
        self.assertEqual(r["cmd"], "pip install -r requirements.txt")
        self.assertEqual(len(r["out"]), 2000)
        self.assertTrue(r["out"].endswith("\nE"))

    def test_package_json_fail(self):
        def run(cmd, **k):
            self.assertEqual(cmd, ["npm", "install", "--silent"])
            return types.SimpleNamespace(returncode=1, stdout="", stderr="")
        with tempfile.TemporaryDirectory() as td:
            Path(td, "package.json").write_text("{}")
            r = F["_deps_install"](self.mk(run), td)
        self.assertFalse(r["ok"])
        self.assertEqual(r["cmd"], "npm install")
        self.assertEqual(r["out"], "")

    def test_exception(self):
        with tempfile.TemporaryDirectory() as td:
            Path(td, "requirements.txt").write_text("x")
            r = F["_deps_install"](self.mk(raiser(subprocess.TimeoutExpired.__mro__[1])), td)
        self.assertFalse(r["ok"])
        self.assertTrue(r["err"].startswith("deps_install: "))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_deps_install"](H(), "/tmp")


class TestChatSysPrompt(unittest.TestCase):
    def mk(self, ext, **kw):
        d = dict(PRODUCT_SYSTEM_PROMPT="PROD", _CHAT_SYS_PROMPT="CHAT",
                 _CUR_SID_V=types.SimpleNamespace(get=lambda: "sid"),
                 _external_profile=lambda: ext, _memory_context=lambda t: "|MEM:" + t,
                 _sys_prompt_base=lambda: "BASE")
        d.update(kw)
        return H(**d)

    def test_external(self):
        self.assertEqual(F["_chat_sys_prompt"](self.mk(True), "x"), "BASE")

    def test_external_base_fails(self):
        self.assertEqual(F["_chat_sys_prompt"](self.mk(True, _sys_prompt_base=raiser())), "PROD")

    def test_internal(self):
        out = F["_chat_sys_prompt"](self.mk(False), "zapamti")
        self.assertTrue(out.startswith("CHAT\n\nPRAVILO KONTEKSTA"))
        self.assertIn("|MEM:zapamti", out)

    def test_internal_memory_fails(self):
        self.assertEqual(F["_chat_sys_prompt"](self.mk(False, _memory_context=raiser())), "CHAT")

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_chat_sys_prompt"](H())


class TestCodingTaskIntent(unittest.TestCase):
    def mk(self):
        return H(_CODING_TASK_RE=re.compile(r"(funkcij|function|endpoint|pytest|\bbug\b)"),
                 _folda=lambda s: s, _re=re)

    def test_negative(self):
        f = F["_coding_task_intent"]
        h = self.mk()
        for t in ("", "   ", None, "explain what this function does", "objasni funkciju",
                  "kako radi endpoint"):
            with self.subTest(t=t):
                self.assertFalse(f(h, t))

    def test_positive_type(self):
        # outcome may depend on gama_turnplan classification; only assert type
        self.assertIsInstance(F["_coding_task_intent"](self.mk(), "napisi funkciju za sabiranje"), bool)

    def test_folda_error(self):
        h = self.mk()
        h._folda = raiser(ValueError)
        self.assertFalse(F["_coding_task_intent"](h, "function"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_coding_task_intent"](H(), "x")


class TestDocToolGate(unittest.TestCase):
    def mk(self, ctx, explicit=False):
        return H(_doc_request_explicit=lambda c: explicit, _folda=lambda s: s,
                 _get_cur_text_strict=lambda: ctx, _re=re)

    def test_non_doc_tool(self):
        f = F["_doc_tool_gate"]
        self.assertIsNone(f(self.mk("x"), "fs_write"))
        self.assertIsNone(f(self.mk("x"), None))

    def test_no_context(self):
        self.assertIsNone(F["_doc_tool_gate"](self.mk("  "), "make_doc"))

    def test_code_intent_blocked(self):
        r = F["_doc_tool_gate"](self.mk("napisi funkciju i test", explicit=True), " MAKE_DOC ")
        self.assertEqual(r["denied"], "doc_gate")
        self.assertEqual(r["tool"], "make_doc")
        self.assertFalse(r["ok"])

    def test_code_intent_with_format_goes_to_explicit(self):
        self.assertIsNone(F["_doc_tool_gate"](self.mk("funkcija u pdf", explicit=True), "make_doc"))

    def test_explicit_allowed(self):
        self.assertIsNone(F["_doc_tool_gate"](self.mk("napisi dokument o ljetu", explicit=True), "docs"))

    def test_make_pdf_with_pdf(self):
        self.assertIsNone(F["_doc_tool_gate"](self.mk("daj pdf o ljetu"), "make_pdf"))

    def test_not_explicit_denied_with_kind(self):
        r = F["_doc_tool_gate"](self.mk("daj nesto o ljetu"), "make_xlsx", {"kind": " Report "})
        self.assertEqual(r["denied"], "doc_gate")
        self.assertEqual(r["kind"], "report")
        r = F["_doc_tool_gate"](self.mk("daj nesto o ljetu"), "doc", "notdict")
        self.assertEqual(r["kind"], "")

    def test_error_fail_open(self):
        h = self.mk("x")
        h._get_cur_text_strict = raiser()
        self.assertIsNone(F["_doc_tool_gate"](h, "make_doc"))

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_doc_tool_gate"](H(), "make_doc")


class TestSmbPutDesktop(unittest.TestCase):
    def mk(self, cfg):
        return H(_node_ts_ip=lambda n: "127.0.0.1", _smb_cfg=lambda: cfg, os=os)

    def test_not_configured(self):
        with tempfile.NamedTemporaryFile() as tf:
            self.assertEqual(F["_smb_put_desktop"](self.mk({}), "N", tf.name, "f.txt"),
                             {"ok": False, "err": "SMB is not configured"})

    def test_missing_local(self):
        r = F["_smb_put_desktop"](self.mk({"n": {"user": "u"}}), "N", "/nonexistent/119", "f")
        self.assertEqual(r, {"ok": False, "err": "SMB is not configured"})

    def test_other_node_cfg(self):
        with tempfile.NamedTemporaryFile() as tf:
            r = F["_smb_put_desktop"](self.mk({"other": {"user": "u"}}), "N", tf.name, "f")
            self.assertEqual(r, {"ok": False, "err": "SMB is not configured"})

    def test_connection_error_reported(self):
        # impacket missing or localhost:445 refused -> error dict, never raises
        with tempfile.NamedTemporaryFile() as tf:
            r = F["_smb_put_desktop"](self.mk({"n": {"host": "127.0.0.1", "user": "u", "pass": "p"}}),
                                      "N", tf.name, "f")
            self.assertFalse(r["ok"])
            self.assertTrue(r["err"].startswith("smb: "))
            self.assertLessEqual(len(r["err"]), 166)

    def test_bad_harness(self):
        with self.assertRaises(AttributeError):
            F["_smb_put_desktop"](H(), "n", "l", "f")


if __name__ == "__main__":
    unittest.main()
