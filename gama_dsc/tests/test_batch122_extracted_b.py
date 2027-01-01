"""Batch 122 group B: wrapper forwarding (static AST) and package behavior with fake harnesses.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import inspect
import json
import os
import re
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
    "_tool_gkey": ("gama_core.tools.tool_gkey", [("name", NODEF), ("args", NODEF), ("sid", NODEF)]),
    "_tool_mode_resolve": ("gama_core.tools.tool_mode_resolve",
                           [("requested", None), ("model", None), ("admin", False), ("token", None)]),
    "_free_err_code": ("gama_core.llm.free_err_code", [("jj", NODEF)]),
    "_watch_sig": ("gama_core.runtime.watch_sig", [("path", NODEF)]),
    "_vision_ollama": ("gama_core.media.vision_ollama",
                       [("prompt", NODEF), ("b64", NODEF), ("model", None), ("timeout", 90)]),
    "fleet_hc": ("gama_core.integrations.fleet_hc", [("node", NODEF), ("hccmd", NODEF), ("timeout", 120)]),
    "try_fast_image": ("gama_core.fastpath.try_fast_image", [("text", NODEF)]),
    "_wikipedia": ("gama_core.web.wikipedia", [("q", NODEF), ("n", 8)]),
    "_windows_names": ("gama_core.tools.windows_names", [("res", NODEF)]),
    "_rg2_autofix": ("gama_core.validation.rg2_autofix", [("findings", NODEF), ("file_map", NODEF)]),
    "_rg2_compact": ("gama_core.runtime.rg2_compact", [("findings", NODEF), ("file_map", None)]),
    "_native_usage_openai": ("gama_core.llm.native_usage_openai", [("u", NODEF)]),
    "_stale_requests": ("gama_core.runtime.stale_requests", [("now", None), ("limit", 300.0)]),
    "_budget_status": ("gama_core.runtime.budget_status", [("sid", None), ("extra", None)]),
    "_health_mcp_probe": ("gama_core.mcp.health_mcp_probe", []),
}
F = {n: getattr(import_module(m), n) for n, (m, _) in SPEC.items()}
KW_FWD = {
    "_tool_mode_resolve": {"requested", "model", "admin", "token"},
    "_vision_ollama": {"model", "timeout"},
    "fleet_hc": {"timeout"},
    "_wikipedia": {"n"},
    "_rg2_compact": {"file_map"},
    "_stale_requests": {"now", "limit"},
    "_budget_status": {"sid", "extra"},
}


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
    def test_wrapper_forwarding_static(self):
        for name, (mod, params) in SPEC.items():
            with self.subTest(name=name):
                node = harness_func(name)
                self.assertIsNotNone(node)
                self.assertEqual([a.arg for a in node.args.args], [p for p, _ in params])
                defaults = [ast.literal_eval(d) for d in node.args.defaults]
                self.assertEqual(defaults, [d for _, d in params if d is not NODEF])
                ret = node.body[-1]
                self.assertIsInstance(ret, ast.Return)
                call = ret.value
                self.assertEqual(call.func.id, name + "_core")
                self.assertEqual(ast.unparse(call.args[0]), "sys.modules[__name__]")
                pos = [ast.unparse(a) for a in call.args[1:]]
                kws = {k.arg: ast.unparse(k.value) for k in call.keywords}
                kwset = KW_FWD.get(name, set())
                self.assertEqual(set(kws), kwset)
                for k in kwset:
                    self.assertEqual(kws[k], k)
                self.assertEqual(pos, [p for p, _ in params if p not in kwset])

    def test_wrapper_imports_core(self):
        for name, (mod, _) in SPEC.items():
            with self.subTest(name=name):
                self.assertIn("from %s import %s as %s_core" % (mod, name, name), HARNESS_SRC)

    def test_package_signatures(self):
        for name, (mod, params) in SPEC.items():
            with self.subTest(name=name):
                self.assertEqual(sig(F[name]), [("harness", NODEF)] + params)

    def test_no_bare_harness_globals_fallback(self):
        for name, (mod, _) in SPEC.items():
            with self.subTest(name=name):
                src = inspect.getsource(import_module(mod))
                self.assertNotIn("import gama_harness", src)


class TestToolGkey(unittest.TestCase):
    def setUp(self):
        self.h = H(_SAFE_RUN_RE=re.compile(r"^\s*(ls|cat|grep)\b"),
                   _UNSAFE_CMD_RE=re.compile(r"(>|;|\brm\b)"), json=json, os=os)

    def test_fs_read_includes_stat(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.txt")
            Path(p).write_text("hello")
            st = os.stat(p)
            k = F["_tool_gkey"](self.h, "fs_read", {"path": p}, "S1")
            self.assertTrue(k.startswith("fs_read|"))
            self.assertIn("%d:%d" % (st.st_mtime_ns, st.st_size), k)
            self.assertTrue(k.endswith("|s:S1"))
            Path(p).write_text("hello world!!")
            os.utime(p, ns=(st.st_mtime_ns + 5, st.st_mtime_ns + 5))
            self.assertNotEqual(k, F["_tool_gkey"](self.h, "fs_read", {"path": p}, "S1"))

    def test_fs_missing_path_empty_stat(self):
        k = F["_tool_gkey"](self.h, "fs_glob", {"path": "/nonexistent/zzz"}, None)
        self.assertTrue(k.endswith("||s:"))

    def test_fs_args_none(self):
        k = F["_tool_gkey"](self.h, "fs_grep", None, "x")
        self.assertEqual(k, "fs_grep|{}||s:x")

    def test_fs_args_truncated_500(self):
        k = F["_tool_gkey"](self.h, "fs_read", {"q": "a" * 2000}, "s")
        self.assertLessEqual(len(k.split("|")[1]), 500)

    def test_run_safe_and_unsafe(self):
        g = F["_tool_gkey"]
        self.assertEqual(g(self.h, "run", {"cmd": " ls -la "}, "s"), "run|ls -la|s:s")
        self.assertEqual(g(self.h, "shell", {"command": "cat x"}, None), "shell|cat x|s:")
        self.assertIsNone(g(self.h, "run", {"cmd": "ls > f"}, "s"))
        self.assertIsNone(g(self.h, "run", {"cmd": "rm -rf x"}, "s"))
        self.assertIsNone(g(self.h, "run", {"cmd": "python x"}, "s"))
        self.assertIsNone(g(self.h, "run", {}, "s"))
        self.assertIsNone(g(self.h, "gamashell", {"cmd": "ls " + "a" * 300}, "s"))
        self.assertIsNotNone(g(self.h, "gamashell", {"cmd": "ls " + "a" * 296}, "s"))

    def test_other_tool_none(self):
        self.assertIsNone(F["_tool_gkey"](self.h, "fs_write", {"path": "x"}, "s"))
        self.assertIsNone(F["_tool_gkey"](self.h, None, {}, "s"))

    def test_exception_returns_none(self):
        bad = H(_SAFE_RUN_RE=None, _UNSAFE_CMD_RE=None, json=json, os=os)
        self.assertIsNone(F["_tool_gkey"](bad, "run", {"cmd": "ls"}, "s"))

    def test_bad_harness_eager_attribute_error(self):
        with self.assertRaises(AttributeError):
            F["_tool_gkey"](H(), "fs_read", {}, "s")
        with self.assertRaises(AttributeError):
            F["_tool_gkey"](H(_SAFE_RUN_RE=1, _UNSAFE_CMD_RE=1), "fs_read", {}, "s")


class TestToolModeResolve(unittest.TestCase):
    def mk(self, lean=False, admin_ok=False, **kw):
        logs = []
        h = H(_TOOL_MODE_HIDDEN=["max", "business", "cua"], _TOOL_MODE_PUBLIC=["lean", "full", "code"],
              _lean_tools_enabled=lambda m: lean,
              _tool_mode_admin=lambda t: admin_ok,
              _tool_mode_default=lambda: "full",
              _tool_mode_norm=lambda r: str(r or "").strip().lower(),
              log=lambda *a, **k: logs.append(a), os=os)
        h.logs = logs
        return h

    def test_public_mode(self):
        h = self.mk()
        self.assertEqual(F["_tool_mode_resolve"](h, "lean"), "lean")
        self.assertEqual(F["_tool_mode_resolve"](h, " CODE "), "code")

    def test_hidden_denied_and_logged(self):
        h = self.mk()
        self.assertEqual(F["_tool_mode_resolve"](h, "max"), "full")
        self.assertEqual(len(h.logs), 1)
        self.assertIn("TOOL_MODE_DENY_V1", h.logs[0][0])

    def test_hidden_admin_flag_and_token(self):
        self.assertEqual(F["_tool_mode_resolve"](self.mk(), "max", admin=True), "max")
        self.assertEqual(F["_tool_mode_resolve"](self.mk(admin_ok=True), "cua", token="t"), "cua")
        self.assertEqual(F["_tool_mode_resolve"](self.mk(admin_ok=False), "cua", token="t"), "full")

    def test_auto_lean(self):
        self.assertEqual(F["_tool_mode_resolve"](self.mk(lean=True), "auto", model="m"), "lean")
        self.assertEqual(F["_tool_mode_resolve"](self.mk(lean=False), "auto"), "full")

    def test_env_fallback(self):
        with mock.patch.dict(os.environ, {"GAMA_TOOL_MODE": "code"}):
            self.assertEqual(F["_tool_mode_resolve"](self.mk(), None), "code")
        with mock.patch.dict(os.environ, {"GAMA_TOOL_MODE": ""}):
            self.assertEqual(F["_tool_mode_resolve"](self.mk(lean=True), None), "lean")

    def test_unknown_mode_default(self):
        self.assertEqual(F["_tool_mode_resolve"](self.mk(), "bogus"), "full")

    def test_exception_in_norm_default(self):
        h = self.mk()
        h._tool_mode_norm = lambda r: 1 / 0
        self.assertEqual(F["_tool_mode_resolve"](h, "lean"), "full")

    def test_bad_harness_eager(self):
        with self.assertRaises(AttributeError):
            F["_tool_mode_resolve"](H(), "lean")
        h = self.mk()
        del h.log
        with self.assertRaises(AttributeError):
            F["_tool_mode_resolve"](h, "lean")


class TestFreeErrCode(unittest.TestCase):
    def test_cases(self):
        f = lambda j: F["_free_err_code"](None, j)
        self.assertIsNone(f(None))
        self.assertIsNone(f([1]))
        self.assertIsNone(f({}))
        self.assertIsNone(f({"error": None}))
        self.assertEqual(f({"error": {"code": 429, "message": "slow"}}), "slow")
        self.assertEqual(f({"error": {"status": "503", "message": "down"}}), "down")
        self.assertEqual(f({"error": {"code": 429}}), "engine_error")
        self.assertIsNone(f({"error": {"code": 400, "message": "bad input"}}))
        self.assertEqual(f({"error": "Rate limit reached"}), "Rate limit reached")
        self.assertEqual(f({"error": "rate-limit"}), "rate-limit")
        self.assertEqual(f({"error": "Engine overloaded"}), "Engine overloaded")
        self.assertIsNone(f({"error": "other"}))
        self.assertIsNone(f({"error": {"code": "x", "message": "m"}}))

    def test_harness_unused(self):
        self.assertIsNone(F["_free_err_code"](H(), {"error": "x"}))


class TestWatchSig(unittest.TestCase):
    def h(self):
        return H(os=os)

    def test_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "f")
            Path(p).write_text("abc")
            st = os.stat(p)
            self.assertEqual(F["_watch_sig"](self.h(), p), "%d:%d" % (st.st_mtime_ns, 3))

    def test_dir_md5_and_change(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "a").write_text("1")
            s1 = F["_watch_sig"](self.h(), d)
            self.assertRegex(s1, r"^[0-9a-f]{32}$")
            self.assertEqual(s1, F["_watch_sig"](self.h(), d))
            Path(d, "b").write_text("22")
            self.assertNotEqual(s1, F["_watch_sig"](self.h(), d))

    def test_missing_empty(self):
        self.assertEqual(F["_watch_sig"](self.h(), "/nonexistent/qq"), "")

    def test_empty_dir_md5_of_empty(self):
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(F["_watch_sig"](self.h(), d), hashlib.md5(b"").hexdigest())

    def test_bad_harness_eager(self):
        with self.assertRaises(AttributeError):
            F["_watch_sig"](H(), "/tmp")

    def test_error_swallowed(self):
        class O:
            @staticmethod
            def path_boom(*a):
                raise RuntimeError
        fake = H(os=types.SimpleNamespace(path=types.SimpleNamespace(
            realpath=lambda p: (_ for _ in ()).throw(RuntimeError("x")))))
        self.assertEqual(F["_watch_sig"](fake, "x"), "")


class TestVisionOllama(unittest.TestCase):
    def mk(self, resp=None, requests="set", exc=None):
        logs, calls = [], []

        class Req:
            def post(s, url, json=None, timeout=None):
                calls.append((url, json, timeout))
                if exc:
                    raise exc
                return resp
        h = H(log=lambda *a, **k: logs.append(a), os=os,
              requests=Req() if requests == "set" else None)
        h.logs, h.calls = logs, calls
        return h

    @staticmethod
    def resp(ok=True, data=None):
        return types.SimpleNamespace(ok=ok, json=lambda: data)

    def test_success_and_payload(self):
        h = self.mk(self.resp(True, {"response": " opis "}))
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("GAMA_VISION_OLLAMA_MODEL", None)
            r = F["_vision_ollama"](h, "P", "data:image/png;base64,QUJD")
        self.assertEqual(r, {"ok": True, "message": {"content": "opis"}, "via": "ollama-qwen2.5vl:3b"})
        url, body, to = h.calls[0]
        self.assertIn("127.0.0.1:11434", url)
        self.assertEqual(body["images"], ["QUJD"])
        self.assertEqual(body["prompt"], "P")
        self.assertFalse(body["stream"])
        self.assertEqual(to, 90)

    def test_model_param_env_timeout(self):
        h = self.mk(self.resp(True, {"response": "x"}))
        r = F["_vision_ollama"](h, "P", "RAW", model="m1", timeout=5)
        self.assertEqual(r["via"], "ollama-m1")
        self.assertEqual(h.calls[0][1]["images"], ["RAW"])
        self.assertEqual(h.calls[0][2], 5)
        with mock.patch.dict(os.environ, {"GAMA_VISION_OLLAMA_MODEL": "envm"}):
            r = F["_vision_ollama"](self.mk(self.resp(True, {"response": "x"})), "P", "R")
        self.assertEqual(r["via"], "ollama-envm")

    def test_negative(self):
        self.assertIsNone(F["_vision_ollama"](self.mk(requests=None), "P", "R"))
        self.assertIsNone(F["_vision_ollama"](self.mk(self.resp(False, {})), "P", "R"))
        self.assertIsNone(F["_vision_ollama"](self.mk(self.resp(True, {"response": "  "})), "P", "R"))
        self.assertIsNone(F["_vision_ollama"](self.mk(self.resp(True, None)), "P", "R"))

    def test_exception_logged(self):
        h = self.mk(exc=RuntimeError("boom"))
        self.assertIsNone(F["_vision_ollama"](h, "P", "R"))
        self.assertIn("VISION_OLLAMA_V1 skip: boom", h.logs[0][0])

    def test_non_str_b64_swallowed(self):
        h = self.mk(self.resp(True, {"response": "x"}))
        self.assertIsNone(F["_vision_ollama"](h, "P", None))

    def test_bad_harness_eager(self):
        with self.assertRaises(AttributeError):
            F["_vision_ollama"](H(), "P", "R")
        with self.assertRaises(AttributeError):
            F["_vision_ollama"](H(log=print, os=os), "P", "R")


class TestFleetHc(unittest.TestCase):
    def mk(self, smart=None, lock=None, inner=None):
        ev, calls = [], []
        h = H(_emit_change=lambda *a, **k: ev.append((a, k)),
              _hc_smart_cmd=lambda n, c: smart,
              _node_hc_lock=lambda n: lock,
              _fleet_hc_inner=lambda n, c, t: (calls.append((n, c, t)), inner or {"ok": True})[1])
        h.ev, h.calls = ev, calls
        return h

    def test_basic_forward_and_emit(self):
        h = self.mk()
        r = F["fleet_hc"](h, "n1", "screen")
        self.assertEqual(r, {"ok": True})
        self.assertEqual(h.calls, [("n1", "screen", 120)])
        self.assertEqual(h.ev[0][0][0], "HC n1: screen")
        self.assertEqual(h.ev[0][1], {"where": "n1", "topic": "hc"})

    def test_smart_cmd_overrides(self):
        h = self.mk(smart="SMART")
        F["fleet_hc"](h, "n1", "x", timeout=7)
        self.assertEqual(h.calls, [("n1", "SMART", 7)])

    def test_emit_truncated_and_swallowed(self):
        h = self.mk()
        F["fleet_hc"](h, "n", "a" * 500)
        self.assertEqual(len(h.ev[0][0][0]), len("HC n: ") + 160)
        h2 = self.mk()
        h2._emit_change = lambda *a, **k: 1 / 0
        self.assertEqual(F["fleet_hc"](h2, "n", "c"), {"ok": True})

    def test_lock_acquired_and_released(self):
        lk = mock.Mock()
        h = self.mk(lock=lk)
        F["fleet_hc"](h, "n", "c", timeout=2)
        lk.acquire.assert_called_once_with(timeout=5)
        lk.release.assert_called_once_with()

    def test_lock_acquire_failure_skips_release(self):
        lk = mock.Mock()
        lk.acquire.side_effect = RuntimeError
        h = self.mk(lock=lk)
        self.assertEqual(F["fleet_hc"](h, "n", "c"), {"ok": True})
        lk.release.assert_not_called()

    def test_lock_released_on_inner_error(self):
        lk = mock.Mock()
        h = self.mk(lock=lk)
        h._fleet_hc_inner = lambda *a: (_ for _ in ()).throw(ValueError("x"))
        with self.assertRaises(ValueError):
            F["fleet_hc"](h, "n", "c")
        lk.release.assert_called_once_with()

    def test_real_lock(self):
        lk = threading.Lock()
        h = self.mk(lock=lk)
        F["fleet_hc"](h, "n", "c")
        self.assertFalse(lk.locked())

    def test_bad_harness_eager(self):
        with self.assertRaises(AttributeError):
            F["fleet_hc"](H(), "n", "c")
        h = self.mk()
        del h._node_hc_lock
        with self.assertRaises(AttributeError):
            F["fleet_hc"](h, "n", "c")


class TestTryFastImage(unittest.TestCase):
    def mk(self, off=False, comfy=None, local=None):
        calls = {"comfy": [], "local": []}

        def c(p):
            calls["comfy"].append(p)
            if isinstance(comfy, Exception):
                raise comfy
            return comfy

        def l(p):
            calls["local"].append(p)
            return local
        h = H(_fastpath_off=lambda: off, _folda=lambda s: s, _re=re, _comfy_img=c, _local_img=l)
        h.calls = calls
        return h

    def test_comfy_success(self):
        h = self.mk(comfy={"ok": True, "say": "s", "file": "f", "download": "d", "via": "comfy"})
        r = F["try_fast_image"](h, "Napravi mi sliku: crveni auto.")
        self.assertEqual(r["fastpath"], "image")
        self.assertEqual(r["via"], "comfy")
        self.assertEqual(r["trajectory"][0]["args"], {"prompt": "crveni auto"})
        self.assertEqual(h.calls["local"], [])
        self.assertEqual((r["say"], r["file"], r["download"], r["steps"]), ("s", "f", "d", 1))

    def test_fallback_local_and_via(self):
        h = self.mk(comfy={"ok": False}, local={"ok": True, "local": True})
        r = F["try_fast_image"](h, "draw slika mountain")
        self.assertEqual(r["via"], "local")
        self.assertEqual(h.calls["local"], ["mountain"])
        h = self.mk(comfy=RuntimeError("x"), local={"ok": True})
        self.assertEqual(F["try_fast_image"](h, "render slika cat")["via"], "ai")

    def test_negative(self):
        self.assertIsNone(F["try_fast_image"](self.mk(off=True), "napravi sliku cat"))
        self.assertIsNone(F["try_fast_image"](self.mk(), "hello"))
        self.assertIsNone(F["try_fast_image"](self.mk(), None))
        self.assertIsNone(F["try_fast_image"](self.mk(comfy={"ok": True}), "napravi sliku a"))
        self.assertIsNone(F["try_fast_image"](self.mk(comfy=None, local=None), "napravi sliku cat"))
        h = self.mk(comfy={"ok": True})
        self.assertIsNone(F["try_fast_image"](h, "napravi sliku  ."))
        self.assertEqual(h.calls["comfy"], [])

    def test_bad_harness_eager(self):
        with self.assertRaises(AttributeError):
            F["try_fast_image"](H(), "x")
        h = self.mk()
        del h._local_img
        with self.assertRaises(AttributeError):
            F["try_fast_image"](h, "x")


class TestWikipedia(unittest.TestCase):
    def mk(self, resp=None, exc=None):
        dead, calls = [], []

        class Req:
            def get(s, url, params=None, headers=None, timeout=None):
                calls.append((url, params, timeout))
                if exc:
                    raise exc
                return resp
        h = H(_mark_dead=lambda *a: dead.append(a), _re=re, requests=Req())
        h.dead, h.calls = dead, calls
        return h

    def test_success(self):
        data = {"query": {"search": [{"title": "Foo Bar", "snippet": "a <span>b</span> c"},
                                      {"title": ""}, {"title": "Baz"}]}}
        resp = types.SimpleNamespace(status_code=200, ok=True, json=lambda: data)
        h = self.mk(resp)
        out = F["_wikipedia"](h, "foo", n=3)
        self.assertEqual(out[0], {"url": "https://en.wikipedia.org/wiki/Foo_Bar", "title": "Foo Bar",
                                  "snippet": "a b c", "src": "wikipedia"})
        self.assertEqual(len(out), 2)
        self.assertEqual(h.calls[0][1]["srlimit"], 3)
        self.assertEqual(h.calls[0][1]["srsearch"], "foo")

    def test_n_min_one(self):
        resp = types.SimpleNamespace(status_code=200, ok=True, json=lambda: {})
        h = self.mk(resp)
        self.assertEqual(F["_wikipedia"](h, "q", n=0), [])
        self.assertEqual(h.calls[0][1]["srlimit"], 1)

    def test_rate_limited_marks_dead(self):
        for code in (403, 429):
            h = self.mk(types.SimpleNamespace(status_code=code, ok=False, json=lambda: {}))
            self.assertEqual(F["_wikipedia"](h, "q"), [])
            self.assertEqual(h.dead, [("wikipedia", 300)])

    def test_not_ok_and_exception(self):
        h = self.mk(types.SimpleNamespace(status_code=500, ok=False, json=lambda: {}))
        self.assertEqual(F["_wikipedia"](h, "q"), [])
        self.assertEqual(h.dead, [])
        self.assertEqual(F["_wikipedia"](self.mk(exc=RuntimeError("net")), "q"), [])
        self.assertEqual(F["_wikipedia"](self.mk(types.SimpleNamespace(
            status_code=200, ok=True, json=lambda: {"query": None})), "q"), [])

    def test_bad_harness_eager(self):
        with self.assertRaises(AttributeError):
            F["_wikipedia"](H(), "q")
        with self.assertRaises(AttributeError):
            F["_wikipedia"](H(_mark_dead=None, _re=re), "q")


class TestWindowsNames(unittest.TestCase):
    def test_cases(self):
        f = lambda r: F["_windows_names"](None, r)
        self.assertEqual(f({"windows": ["A", " B ", "", None]}), ["A", "B"])
        self.assertEqual(f({"windows": [{"title": "T"}, {"name": "N"}, {"window": "W"}, {"x": 1}]}),
                         ["T", "N", "W"])
        self.assertEqual(f({"out": {"windows": ["X"]}}), ["X"])
        self.assertEqual(f({"out": {"out": {"windows": ["Y"]}}}), ["Y"])
        self.assertEqual(f({"out": "l1\n\n l2 \n"}), ["l1", "l2"])
        self.assertEqual(f("a\nb"), ["a", "b"])
        self.assertEqual(f({"windows": "p\nq"}), ["p", "q"])

    def test_negative(self):
        f = lambda r: F["_windows_names"](None, r)
        self.assertEqual(f(None), [])
        self.assertEqual(f(5), [])
        self.assertEqual(f({}), [])
        self.assertEqual(f({"windows": 7}), [])
        self.assertEqual(f([]), [])
        self.assertEqual(f(""), [])


class TestRg2Autofix(unittest.TestCase):
    def mk(self, af=None, sha=None, exc=None):
        logs, calls = [], []
        shas = list(sha or [])

        def autofix(a):
            calls.append(a)
            if exc:
                raise exc
            return af
        h = H(_nt_autofix=autofix, _sha256_file=lambda p: shas.pop(0) if shas else "", log=lambda *a, **k: logs.append(a), os=os)
        h.logs, h.calls = logs, calls
        return h

    def test_disabled(self):
        with mock.patch.dict(os.environ, {"GAMA_AUTOFIX_AFTER_REVIEW": "0"}):
            h = self.mk()
            self.assertIsNone(F["_rg2_autofix"](h, [{"severity": "P1", "path": "/x"}], {}))
            self.assertEqual(h.calls, [])

    def test_gates_no_p1_no_file(self):
        with mock.patch.dict(os.environ, {"GAMA_AUTOFIX_AFTER_REVIEW": "yes"}):
            h = self.mk()
            self.assertIsNone(F["_rg2_autofix"](h, [{"severity": "P2", "path": "/x"}], {}))
            self.assertIsNone(F["_rg2_autofix"](h, [], {}))
            self.assertIsNone(F["_rg2_autofix"](h, [{"severity": "P1"}], {}))
            self.assertIsNone(F["_rg2_autofix"](h, [{"severity": "P1", "path": "/nonexistent/q"}], {}))
            self.assertEqual(h.calls, [])

    def test_success_changed(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"GAMA_AUTOFIX_AFTER_REVIEW": "TRUE"}):
            p = os.path.join(d, "a.py")
            Path(p).write_text("x")
            h = self.mk(af={"ok": True, "fixed": True, "iters": 1, "final_rc": 0, "lint_rc": 0}, sha=["a", "b"])
            r = F["_rg2_autofix"](h, [{"severity": "P2"}, {"severity": "P1", "path": p}, {"severity": "P1", "path": "/z"}], {})
            self.assertEqual(r, {"file": p, "ok": True, "fixed": True, "changed": True, "iters": 1,
                                 "final_rc": 0, "lint_rc": 0})
            self.assertEqual(h.calls, [{"path": p, "max_iters": 1, "timeout": 60}])
            self.assertIn("AUTOFIX_AFTER_REVIEW a.py ok=True", h.logs[0][0])

    def test_unchanged_and_empty_sha(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"GAMA_AUTOFIX_AFTER_REVIEW": "on"}):
            p = os.path.join(d, "a.py")
            Path(p).write_text("x")
            h = self.mk(af={"ok": False}, sha=["a", "a"])
            r = F["_rg2_autofix"](h, [{"severity": "P1", "path": p}], {})
            self.assertFalse(r["changed"])
            self.assertFalse(r["ok"])
            h = self.mk(af={}, sha=["", "b"])
            self.assertFalse(F["_rg2_autofix"](h, [{"severity": "P1", "path": p}], {})["changed"])

    def test_exception(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"GAMA_AUTOFIX_AFTER_REVIEW": "1"}):
            p = os.path.join(d, "a.py")
            Path(p).write_text("x")
            h = self.mk(exc=RuntimeError("bad" * 100))
            r = F["_rg2_autofix"](h, [{"severity": "P1", "path": p}], {})
            self.assertEqual(r["file"], p)
            self.assertFalse(r["ok"])
            self.assertEqual(len(r["err"]), 160)
            self.assertEqual(h.logs[0][1], "warn")

    def test_bad_harness_eager(self):
        with self.assertRaises(AttributeError):
            F["_rg2_autofix"](H(), [], {})
        with self.assertRaises(AttributeError):
            F["_rg2_autofix"](H(_nt_autofix=1, _sha256_file=1, log=1), [], {})


class TestRg2Compact(unittest.TestCase):
    def h(self, mx=3):
        return H(_RG2_MAX_FINDINGS=mx, os=os)

    def test_basic_normalize(self):
        out = F["_rg2_compact"](self.h(), [{"severity": "p1x", "file": "a/b.py", "line": "7",
                                           "issue": " multi \n space ", "fix": "f  g"}])
        self.assertEqual(out, [{"severity": "P1", "file": "a/b.py", "line": 7, "issue": "multi space", "fix": "f g"}])

    def test_defaults_and_nondict_and_limit(self):
        out = F["_rg2_compact"](self.h(2), [None, {}, {"line": None}, {"file": "z"}])
        self.assertEqual(len(out), 1)  # slice first 2 (None, {}), None skipped
        self.assertEqual(out[0], {"severity": "P2", "file": "", "line": 0, "issue": "", "fix": ""})
        self.assertEqual(F["_rg2_compact"](self.h(), None), [])
        self.assertEqual(F["_rg2_compact"](self.h(0), [{}]), [])

    def test_truncation(self):
        out = F["_rg2_compact"](self.h(), [{"file": "f" * 400, "issue": "i" * 500, "fix": "x" * 500}])
        self.assertEqual((len(out[0]["file"]), len(out[0]["issue"]), len(out[0]["fix"])), (300, 300, 200))

    def test_file_map_resolution(self):
        fm = {"src/a.py": "/abs/src/a.py", "b.py": "/abs/b.py", "deep/c.py": "/abs/deep/c.py"}
        out = F["_rg2_compact"](self.h(5), [{"file": "src/a.py"}, {"file": "/b.py"}, {"file": "x/c.py"},
                                            {"file": "nope.py"}], fm)
        self.assertEqual([o.get("path") for o in out], ["/abs/src/a.py", "/abs/b.py", "/abs/deep/c.py", None])

    def test_empty_file_no_basename_match(self):
        out = F["_rg2_compact"](self.h(), [{}], {"a": "/x"})
        self.assertNotIn("path", out[0])

    def test_bad_line_raises(self):
        with self.assertRaises(ValueError):
            F["_rg2_compact"](self.h(), [{"line": "abc"}])

    def test_bad_harness_eager(self):
        with self.assertRaises(AttributeError):
            F["_rg2_compact"](H(), [])
        with self.assertRaises(AttributeError):
            F["_rg2_compact"](H(_RG2_MAX_FINDINGS=1), [])


class TestNativeUsage(unittest.TestCase):
    def test_cases(self):
        f = lambda u: F["_native_usage_openai"](None, u)
        self.assertEqual(f(None), {})
        self.assertEqual(f("x"), {})
        self.assertEqual(f({}), {"prompt_tokens": 0, "completion_tokens": 0})
        self.assertEqual(f({"prompt_tokens": "5", "total": 9}),
                         {"prompt_tokens": 5, "completion_tokens": 0, "total": 9})
        self.assertEqual(f({"completion_tokens": None}), {"completion_tokens": 0, "prompt_tokens": 0})
        self.assertEqual(f({"input_tokens": 3, "output_tokens": 4, "cache_read_input_tokens": 2,
                            "cache_creation_input_tokens": 1}),
                         {"prompt_tokens": 3, "completion_tokens": 4,
                          "cache_read_input_tokens": 2, "cache_creation_input_tokens": 1})
        self.assertEqual(f({"input_tokens": 3, "cache_read_input_tokens": 0}),
                         {"prompt_tokens": 3, "completion_tokens": 0})
        self.assertEqual(f({"promptTokenCount": 10, "candidatesTokenCount": 20}),
                         {"prompt_tokens": 10, "completion_tokens": 20})
        self.assertEqual(f({"input_tokens": 1, "promptTokenCount": 99}),
                         {"prompt_tokens": 1, "completion_tokens": 0})

    def test_bad_value_returns_empty(self):
        self.assertEqual(F["_native_usage_openai"](None, {"input_tokens": "abc"}), {})

    def test_does_not_mutate(self):
        u = {"prompt_tokens": "1"}
        F["_native_usage_openai"](None, u)
        self.assertEqual(u, {"prompt_tokens": "1"})


class TestStaleRequests(unittest.TestCase):
    def mk(self, active):
        return H(_REQ_ACTIVE=active, _REQ_LOCK=threading.Lock(), time=types.SimpleNamespace(time=lambda: 1000.0))

    def test_filter_sort_round(self):
        act = {"a": {"path": "/chat", "start_ts": 100.0}, "b": {"path": "/x", "start_ts": 500.55},
               "c": {"path": "/y", "start_ts": 900.0}, "d": {"path": "/stream/1", "start_ts": 1.0},
               "e": {"path": "/sse", "start_ts": 1.0}, "f": {"path": "/eyes.jpg", "start_ts": 1.0}}
        out = F["_stale_requests"](self.mk(act))
        self.assertEqual([o["rid"] for o in out], ["a", "b"])
        self.assertEqual(out[0]["age"], 900.0)
        self.assertEqual(out[1]["age"], 499.4)
        self.assertNotIn("rid", act["a"])  # copies

    def test_params_and_boundary(self):
        act = {"a": {"path": "/p", "start_ts": 700.0}}
        h = self.mk(act)
        self.assertEqual(len(F["_stale_requests"](h, limit=300.0)), 1)  # age == limit included
        self.assertEqual(F["_stale_requests"](h, limit=301), [])
        self.assertEqual(len(F["_stale_requests"](h, now=2000.0, limit=1300)), 1)
        self.assertEqual(F["_stale_requests"](h, now=2000.0, limit=1301), [])

    def test_bad_entries(self):
        act = {"a": {"path": "/p", "start_ts": "zz"}, "b": {"path": "/p"}}
        out = F["_stale_requests"](self.mk(act), now=1000.0, limit=300)
        self.assertEqual([o["rid"] for o in out], ["b"])  # missing start_ts -> age=now
        self.assertEqual(F["_stale_requests"](self.mk({}), ), [])

    def test_bad_limit_returns_empty(self):
        self.assertEqual(F["_stale_requests"](self.mk({}), limit="abc"), [])

    def test_bad_harness_eager(self):
        with self.assertRaises(AttributeError):
            F["_stale_requests"](H())
        with self.assertRaises(AttributeError):
            F["_stale_requests"](H(_REQ_ACTIVE={}, _REQ_LOCK=threading.Lock()))


class TestBudgetStatus(unittest.TestCase):
    def mk(self, tls=None, sess=None):
        return H(_BUDGET_TLS=tls if tls is not None else threading.local(),
                 _budget_limits=lambda: (5.0, 1000),
                 _budget_state=lambda: (1.123456789123, 42, 3),
                 _session_cost_24h=sess or (lambda s: 0.5),
                 _session_limit_usd=lambda: 2.0)

    def test_base(self):
        r = F["_budget_status"](self.mk())
        self.assertEqual(r, {"max_cost_usd": 5.0, "max_tokens": 1000, "spent_usd": 1.12345679,
                             "tokens": 42, "llm_calls": 3, "session_max_cost_usd": 2.0,
                             "session_cost_usd": 0.0})

    def test_sid_and_errors(self):
        self.assertEqual(F["_budget_status"](self.mk(), sid="s")["session_cost_usd"], 0.5)
        self.assertEqual(F["_budget_status"](self.mk(sess=lambda s: 1 / 0), sid="s")["session_cost_usd"], 0.0)

    def test_last_estimate_and_extra(self):
        tls = threading.local()
        tls.precheck = {"est": 1}
        r = F["_budget_status"](self.mk(tls), extra={"tokens": 99, "z": 1})
        self.assertEqual(r["last_estimate"], {"est": 1})
        self.assertEqual(r["tokens"], 99)
        self.assertEqual(r["z"], 1)
        tls.precheck = "notdict"
        self.assertNotIn("last_estimate", F["_budget_status"](self.mk(tls)))
        self.assertNotIn("z", F["_budget_status"](self.mk(), extra=["z"]))

    def test_bad_harness_eager(self):
        with self.assertRaises(AttributeError):
            F["_budget_status"](H())
        h = self.mk()
        del h._session_limit_usd
        with self.assertRaises(AttributeError):
            F["_budget_status"](h)


class TestHealthMcpProbe(unittest.TestCase):
    def mk(self, fast):
        return H(_health_mcp_fast=fast, os=os, threading=threading)

    def test_ok(self):
        self.assertEqual(F["_health_mcp_probe"](self.mk(lambda: (3, 2))), (3, 2, False))
        self.assertEqual(F["_health_mcp_probe"](self.mk(lambda: ("4", 1.0))), (4, 1, False))

    def test_fast_error_and_none(self):
        self.assertEqual(F["_health_mcp_probe"](self.mk(lambda: 1 / 0)), (0, 0, False))
        self.assertEqual(F["_health_mcp_probe"](self.mk(lambda: None)), (0, 0, False))

    def test_bad_result_timed_out(self):
        self.assertEqual(F["_health_mcp_probe"](self.mk(lambda: "x")), (0, 0, True))
        self.assertEqual(F["_health_mcp_probe"](self.mk(lambda: ("a", "b"))), (0, 0, True))

    def test_timeout(self):
        ev = threading.Event()
        with mock.patch.dict(os.environ, {"GAMA_HEALTH_MCP_MS": "50"}):
            t0 = time.time()
            r = F["_health_mcp_probe"](self.mk(lambda: ev.wait(2) and (1, 1)))
            dt = time.time() - t0
        ev.set()
        self.assertEqual(r, (0, 0, True))
        self.assertLess(dt, 1.5)

    def test_env_threshold_garbage_default(self):
        with mock.patch.dict(os.environ, {"GAMA_HEALTH_MCP_MS": "junk"}):
            self.assertEqual(F["_health_mcp_probe"](self.mk(lambda: (1, 1))), (1, 1, False))

    def test_bad_harness_eager(self):
        with self.assertRaises(AttributeError):
            F["_health_mcp_probe"](H())
        with self.assertRaises(AttributeError):
            F["_health_mcp_probe"](H(_health_mcp_fast=lambda: (0, 0), os=os))


if __name__ == "__main__":
    unittest.main()
