import ast
import hashlib
import inspect
import os
import sys
import threading
import time
import types
import unittest
import contextvars

from gama_core.memory import memory_pack_entry as mpe
from gama_core.security import sandbox_run_args as sra
from gama_core.tools import local_shell_entry as lse
from gama_core.web import get_impl as gi


def _ns(**kw):
    return types.SimpleNamespace(**kw)


# ---------------------------------------------------------------- sandbox_run
class TestSandboxRun(unittest.TestCase):
    def _fake_sw(self, fn):
        m = types.ModuleType("gama_sandboxwrap")
        m.wrap = fn
        return m

    def setUp(self):
        self._old = sys.modules.get("gama_sandboxwrap")

    def tearDown(self):
        if self._old is None:
            sys.modules.pop("gama_sandboxwrap", None)
        else:
            sys.modules["gama_sandboxwrap"] = self._old

    def test_success_passes_args(self):
        seen = {}

        def wrap(cmd, **kw):
            seen["cmd"] = cmd
            seen.update(kw)
            return {"ok": True}
        sys.modules["gama_sandboxwrap"] = self._fake_sw(wrap)
        r = sra._sandbox_run(_ns(), {"cmd": "echo", "workdir": "/tmp", "timeout": "5",
                                      "mode": "strict", "env_allow": ("A", "B")})
        self.assertEqual(r, {"ok": True})
        self.assertEqual(seen["cmd"], "echo")
        self.assertEqual(seen["timeout"], 5)
        self.assertEqual(seen["mode"], "strict")
        self.assertEqual(seen["env_allow"], ["A", "B"])
        self.assertEqual(seen["workdir"], "/tmp")

    def test_defaults_for_none_and_empty(self):
        seen = {}

        def wrap(cmd, **kw):
            seen.update(kw, cmd=cmd)
            return 1
        sys.modules["gama_sandboxwrap"] = self._fake_sw(wrap)
        self.assertEqual(sra._sandbox_run(_ns(), None), 1)
        self.assertEqual(seen["cmd"], "")
        self.assertEqual(seen["timeout"], 60)
        self.assertEqual(seen["mode"], "auto")
        self.assertIsNone(seen["env_allow"])
        sra._sandbox_run(_ns(), {"env_allow": "notalist", "timeout": 0})
        self.assertIsNone(seen["env_allow"])
        self.assertEqual(seen["timeout"], 60)

    def test_error_is_truncated(self):
        def wrap(cmd, **kw):
            raise RuntimeError("x" * 500)
        sys.modules["gama_sandboxwrap"] = self._fake_sw(wrap)
        r = sra._sandbox_run(_ns(), {"cmd": "a"})
        self.assertFalse(r["ok"])
        self.assertTrue(r["err"].startswith("sandbox_run: "))
        self.assertEqual(len(r["err"]), len("sandbox_run: ") + 200)

    def test_bad_timeout_caught(self):
        sys.modules["gama_sandboxwrap"] = self._fake_sw(lambda c, **k: {"ok": True})
        r = sra._sandbox_run(_ns(), {"timeout": "abc"})
        self.assertFalse(r["ok"])
        self.assertIn("sandbox_run:", r["err"])


# ---------------------------------------------------------------- local_shell
class TestLocalShell(unittest.TestCase):
    def _h(self, raw_result=None, begin=None, raises=None, targets=False):
        calls = {"begin": [], "finish": [], "raw": []}

        def begin_f(cmd, cwd):
            calls["begin"].append((cmd, cwd))
            return begin

        def finish_f(ch, r):
            calls["finish"].append((ch, r))

        def raw(cmd, timeout=600, cwd=None, bg=False):
            calls["raw"].append((cmd, timeout, cwd, bg))
            if raises:
                raise raises
            return raw_result

        h = _ns(_SBX_ORIG=_ns(cmd=None, ts=0.0), _ct_shell_begin=begin_f,
                _ct_shell_finish=finish_f, _ct_shell_targets=lambda c, w: targets,
                _cwd_effective=lambda: "/eff", _local_shell_raw=raw,
                _sid_last_dir_get=lambda: None, log=lambda *a, **k: None,
                os=os, threading=threading, time=time)
        return h, calls

    def test_foreground_success(self):
        h, c = self._h(raw_result={"ok": True}, begin="CH")
        r = lse._local_shell(h, "ls", timeout=7)
        self.assertEqual(r, {"ok": True})
        self.assertEqual(c["begin"], [("ls", "/eff")])
        self.assertEqual(c["raw"], [("ls", 7, "/eff", False)])
        self.assertEqual(c["finish"], [("CH", {"ok": True})])

    def test_explicit_cwd_and_sid_dir(self):
        h, c = self._h(raw_result={})
        lse._local_shell(h, "ls", cwd="/given")
        self.assertEqual(c["raw"][0][2], "/given")
        h2, c2 = self._h(raw_result={})
        h2._sid_last_dir_get = lambda: "/sid"
        lse._local_shell(h2, "ls")
        self.assertEqual(c2["raw"][0][2], "/sid")

    def test_orig_cmd_used_when_fresh_and_reset(self):
        h, c = self._h(raw_result={})
        h._SBX_ORIG.cmd = "orig"
        h._SBX_ORIG.ts = time.time()
        lse._local_shell(h, "wrapped")
        self.assertEqual(c["begin"][0][0], "orig")
        self.assertEqual(c["raw"][0][0], "wrapped")
        self.assertIsNone(h._SBX_ORIG.cmd)
        self.assertEqual(h._SBX_ORIG.ts, 0.0)

    def test_orig_cmd_stale_ignored(self):
        h, c = self._h(raw_result={})
        h._SBX_ORIG.cmd = "orig"
        h._SBX_ORIG.ts = time.time() - 100
        lse._local_shell(h, "wrapped")
        self.assertEqual(c["begin"][0][0], "wrapped")

    def test_exception_finishes_and_reraises(self):
        h, c = self._h(raises=ValueError("boom"), begin="CH")
        with self.assertRaises(ValueError):
            lse._local_shell(h, "x")
        self.assertEqual(c["finish"][-1], ("CH", {"ok": False}))

    def test_bg_untracked(self):
        h, c = self._h(raw_result={"pid": 5}, begin=None, targets=True)
        r = lse._local_shell(h, "sleep 1", bg=True)
        self.assertTrue(r["rewind_untracked"])
        self.assertEqual(c["finish"], [])

    def test_bg_no_pid_finishes(self):
        h, c = self._h(raw_result={"pid": 0}, begin="CH")
        r = lse._local_shell(h, "x", bg=True)
        self.assertEqual(r, {"pid": 0})
        self.assertEqual(c["finish"], [("CH", {"pid": 0})])

    def test_bg_watcher_started_for_dead_pid(self):
        h, c = self._h(raw_result={"pid": 999999999}, begin="CH")
        r = lse._local_shell(h, "x", bg=True)
        self.assertEqual(r["rewind_tracked"], "when_done")
        for _ in range(100):
            if c["finish"]:
                break
            time.sleep(0.02)
        self.assertEqual(c["finish"], [("CH", {"ok": True})])


# ---------------------------------------------------------------- memory_pack
def _key(scope, sid, text, token="t"):
    hh = hashlib.sha1(text.strip().lower().encode()).hexdigest()
    tkh = hashlib.sha1(token.encode()).hexdigest()[:10]
    return "%s:%s:%s|%s|sid:%s|%s" % ("s", "u", tkh, sid, sid, hh)


class TestMemoryPack(unittest.TestCase):
    def _h(self, **over):
        tok = contextvars.ContextVar("tok", default="t")
        d = dict(_CUR_TOKEN_V=tok, _PACK_CACHE={}, _PACK_INFLIGHT=set(),
                 _PACK_LOCK=threading.Lock(), _PACK_TTL=60, _PUBMEM=None,
                 _cur_sid_now=lambda: "cs", _cwd_effective=lambda: "/w",
                 _external_profile=lambda: False, _mem_scope=lambda: ("o", "u", "s"),
                 _memory_pack_build=lambda *a, **k: None, _ms_mem_allowed=lambda t, s: True,
                 _x5_on=lambda: True, log=lambda *a, **k: None,
                 os=os, threading=threading, time=time)
        d.update(over)
        return _ns(**d)

    def setUp(self):
        self._old = os.environ.get("GAMA_MEM_PACK_WAIT_MS")

    def tearDown(self):
        if self._old is None:
            os.environ.pop("GAMA_MEM_PACK_WAIT_MS", None)
        else:
            os.environ["GAMA_MEM_PACK_WAIT_MS"] = self._old

    def test_short_and_greeting_empty(self):
        h = self._h()
        self.assertEqual(mpe._memory_pack(h, "short"), "")
        self.assertEqual(mpe._memory_pack(h, None), "")
        self.assertEqual(mpe._memory_pack(h, "  CAO CAO  "), "")

    def test_scope_gate_blocks(self):
        h = self._h(_ms_mem_allowed=lambda t, s: False)
        self.assertEqual(mpe._memory_pack(h, "some long enough text"), "")

    def test_external_profile_no_pubmem(self):
        h = self._h(_external_profile=lambda: True)
        self.assertEqual(mpe._memory_pack(h, "some long enough text"), "")

    def test_external_profile_pubmem(self):
        class P:
            def prompt_block(self, t, sid="", project=""):
                return "B:%s:%s:%s" % (t, sid, project)
        h = self._h(_external_profile=lambda: True, _PUBMEM=P())
        self.assertEqual(mpe._memory_pack(h, "hello there", sid="S"), "B:hello there:S:/w")

    def test_external_profile_error_returns_empty(self):
        class P:
            def prompt_block(self, *a, **k):
                raise RuntimeError("x")
        h = self._h(_external_profile=lambda: True, _PUBMEM=P())
        self.assertEqual(mpe._memory_pack(h, "hello there"), "")

    def test_fresh_cache_hit_and_sid_isolation(self):
        h = self._h()
        started = []
        h._memory_pack_build = lambda *a, **k: started.append(a)
        text = "a reasonably long query"
        h._PACK_CACHE[_key("s", "S1", text)] = (time.time(), "CACHED")
        self.assertEqual(mpe._memory_pack(h, text, sid="S1"), "CACHED")
        self.assertEqual(started, [])
        os.environ["GAMA_MEM_PACK_WAIT_MS"] = "50"
        self.assertEqual(mpe._memory_pack(h, text, sid="S2"), "")

    def test_stale_cache_returned_and_refresh_started(self):
        h = self._h(_PACK_TTL=0)
        ev = threading.Event()
        h._memory_pack_build = lambda text, pk, sid=None: ev.set()
        text = "another long query text"
        key = _key("s", "", text)
        h._PACK_CACHE[key] = (0, "STALE")
        self.assertEqual(mpe._memory_pack(h, text), "STALE")
        self.assertTrue(ev.wait(2))
        self.assertIn(key, h._PACK_INFLIGHT)

    def test_miss_waits_for_builder(self):
        h = self._h()
        os.environ["GAMA_MEM_PACK_WAIT_MS"] = "2000"

        def build(text, pk, sid=None):
            h._PACK_CACHE[pk] = (time.time(), "BUILT")
        h._memory_pack_build = build
        self.assertEqual(mpe._memory_pack(h, "needs a build please"), "BUILT")

    def test_miss_timeout_returns_empty(self):
        h = self._h()
        os.environ["GAMA_MEM_PACK_WAIT_MS"] = "100"
        self.assertEqual(mpe._memory_pack(h, "never built query"), "")


# ---------------------------------------------------------------- GET impl
class TestGetImpl(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import gama_harness
        cls.g = gama_harness

    def _harness(self, **over):
        d = dict(vars(self.g))
        d.update(over)
        return types.SimpleNamespace(**d)

    def _handler(self, path, headers=None):
        rec = types.SimpleNamespace(path=path, headers=headers or {}, sent=[], hdrs=[])
        rec.send_response = lambda c: rec.sent.append(c)
        rec.send_header = lambda k, v: rec.hdrs.append((k, v))
        rec.end_headers = lambda: None
        return rec

    def test_ast_and_signature(self):
        tree = ast.parse(inspect.getsource(gi))
        cls = [n for n in tree.body if isinstance(n, ast.ClassDef)]
        self.assertEqual([c.name for c in cls], ["_ExtractedHarnessHandlerMethods"])
        fn = cls[0].body[0]
        self.assertEqual(fn.name, "_do_GET_impl")
        self.assertEqual([a.arg for a in fn.args.args], ["harness", "self"])
        self.assertEqual(list(inspect.signature(gi._do_GET_impl).parameters), ["harness", "self"])

    def test_no_bare_globals_call(self):
        self.assertNotIn("globals()", inspect.getsource(gi))

    def test_wrapper_delegates(self):
        H = self.g.HarnessHandler
        seen = {}
        orig = self.g._do_GET_impl_core
        self.assertIs(orig, gi._do_GET_impl)
        self.g._do_GET_impl_core = lambda harness, s: seen.update(h=harness, s=s) or "R"
        try:
            self.assertEqual(H._do_GET_impl("SELF"), "R")
        finally:
            self.g._do_GET_impl_core = orig
        self.assertIs(seen["h"], sys.modules[self.g.__name__])
        self.assertEqual(seen["s"], "SELF")

    def test_external_profile_blocks_status(self):
        out = []
        h = self._harness(_external_profile=lambda: True,
                          _http_json=lambda s, code, obj, headers=None: out.append((code, obj)))
        gi._do_GET_impl(h, self._handler("/status?x=1"))
        self.assertEqual(out[0][0], 404)
        self.assertFalse(out[0][1]["ok"])
        out.clear()
        gi._do_GET_impl(h, self._handler("/admin/whatever"))
        self.assertEqual(out[0][0], 404)

    def test_cluster_api_redirect(self):
        h = self._harness(_external_profile=lambda: False)
        r = self._handler("/cluster_api/")
        self.assertIsNone(gi._do_GET_impl(h, r))
        self.assertEqual(r.sent, [302])
        self.assertIn(("Content-Length", "0"), r.hdrs)
        self.assertTrue(any(k == "Location" for k, _ in r.hdrs))

    def test_ui_rev(self):
        out = []
        h = self._harness(_external_profile=lambda: False, _ui_rev=lambda: "REV1",
                          _http_json=lambda s, code, obj, headers=None: out.append((code, obj, headers)))
        gi._do_GET_impl(h, self._handler("/ui/rev"))
        self.assertEqual(out, [(200, {"ok": True, "rev": "REV1"}, {"Cache-Control": "no-store"})])

    def test_ui_missing_index_404(self):
        out = []
        h = self._harness(_external_profile=lambda: False, _ui_static=lambda n: None,
                          _http_json=lambda s, code, obj, headers=None: out.append((code, obj)))
        gi._do_GET_impl(h, self._handler("/ui"))
        self.assertEqual(out[0][0], 404)
        self.assertIn("index.html", out[0][1]["err"])


if __name__ == "__main__":
    unittest.main()
