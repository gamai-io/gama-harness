import ast
import inspect
import re
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

import gama_harness as H
from gama_core.web import post_impl
from gama_core.business import math_answer_direct as mad
from gama_core.runtime import trace_current as tc


def _fake(**over):
    ns = types.SimpleNamespace(**dict(vars(H)))
    for k, v in over.items():
        setattr(ns, k, v)
    return ns


def _mh(core, ctx, sid="s", setter=None):
    return types.SimpleNamespace(
        _CUR_SID_V=types.SimpleNamespace(get=lambda: sid),
        _calc_ctx_set=setter or (lambda s, v: ctx.append((s, v))),
        _math_answer_core=core, _re=re)


class TestPostImpl(unittest.TestCase):
    def test_ast_and_signature(self):
        src = (ROOT / "gama_core/web/post_impl.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        cls = [n for n in tree.body if isinstance(n, ast.ClassDef)][0]
        self.assertEqual(cls.name, "_ExtractedHarnessHandlerMethods")
        fn = [n for n in cls.body if isinstance(n, ast.FunctionDef)][0]
        self.assertEqual(fn.name, "_do_POST_impl")
        self.assertEqual([a.arg for a in fn.args.args], ["harness", "self"])
        self.assertEqual(list(inspect.signature(post_impl._do_POST_impl).parameters), ["harness", "self"])

    def test_harness_wrapper(self):
        self.assertIs(H._do_POST_impl_core, post_impl._do_POST_impl)
        self.assertIn("_do_POST_impl_core(sys.modules[__name__], self)",
                      inspect.getsource(H.HarnessHandler._do_POST_impl))

    def test_prelude_attrs_exist_on_harness(self):
        tree = ast.parse((ROOT / "gama_core/web/post_impl.py").read_text(encoding="utf-8"))
        fn = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_do_POST_impl"][0]
        missing = []
        for st in fn.body:
            if (isinstance(st, ast.Assign) and isinstance(st.value, ast.Attribute)
                    and isinstance(st.value.value, ast.Name) and st.value.value.id == "h"):
                if not hasattr(H, st.value.attr):
                    missing.append(st.value.attr)
        self.assertEqual(missing, [])

    def test_external_profile_early_404(self):
        calls = []

        def fake_http_json(handler, code, obj, headers=None):
            calls.append((code, obj))
            return "sent"

        h = _fake(_external_profile=lambda: True, _http_json=fake_http_json)

        class Req:
            path = "/sister?x=1"
            headers = {}
            client_address = ("127.0.0.1", 1)

            def _is_loopback_client(self):
                return True

        r = post_impl._do_POST_impl(h, Req())
        self.assertEqual(r, "sent")
        self.assertEqual(calls[0][0], 404)
        self.assertFalse(calls[0][1]["ok"])


class TestMathAnswer(unittest.TestCase):
    def test_wrapper(self):
        self.assertIs(H.math_answer_core, mad.math_answer)
        self.assertEqual(list(inspect.signature(mad.math_answer).parameters), ["harness", "text"])

    def test_success_sets_ctx_last_number(self):
        ctx = []
        h = _mh(lambda t: {"ok": True, "say": "a **1,5** b **12.25**"}, ctx, "sid1")
        self.assertTrue(mad.math_answer(h, "x")["ok"])
        self.assertEqual(ctx, [("sid1", 12.25)])

    def test_comma_decimal(self):
        ctx = []
        mad.math_answer(_mh(lambda t: {"ok": True, "say": "**3,5**"}, ctx), "x")
        self.assertEqual(ctx, [("s", 3.5)])

    def test_negative_cases_no_ctx(self):
        ctx = []
        for res in ({"ok": False, "say": "**1**"}, {"ok": True, "say": "none"}, None, "str"):
            self.assertEqual(mad.math_answer(_mh(lambda t, r=res: r, ctx), "x"), res)
        self.assertEqual(ctx, [])

    def test_ctx_error_swallowed(self):
        def boom(s, v):
            raise RuntimeError("x")

        r = mad.math_answer(_mh(lambda t: {"ok": True, "say": "**2**"}, [], setter=boom), "x")
        self.assertTrue(r["ok"])

    def test_core_error_propagates(self):
        def bad(t):
            raise ValueError("core")

        with self.assertRaises(ValueError):
            mad.math_answer(_mh(bad, []), "x")

    def test_real_harness_returns(self):
        r = H.math_answer("koliko je 2+3")
        self.assertTrue(r is None or isinstance(r, dict))


class TestTrace(unittest.TestCase):
    def test_wrapper(self):
        self.assertIs(H._trace_core, tc._trace)
        self.assertEqual(list(inspect.signature(tc._trace).parameters), ["harness"])

    def test_cached_module(self):
        m = object()
        self.assertIs(tc._trace(types.SimpleNamespace(_TRACE=m)), m)

    def test_false_cached_returns_none(self):
        self.assertIsNone(tc._trace(types.SimpleNamespace(_TRACE=False)))

    def _with_mod(self, value):
        old = sys.modules.get("gama_trace", "MISSING")
        sys.modules["gama_trace"] = value
        self.addCleanup(lambda: sys.modules.pop("gama_trace", None) if old == "MISSING"
                        else sys.modules.__setitem__("gama_trace", old))

    def test_lazy_import_success(self):
        fake = types.ModuleType("gama_trace")
        self._with_mod(fake)
        h = types.SimpleNamespace(_TRACE=None)
        self.assertIs(tc._trace(h), fake)
        self.assertIs(h._TRACE, fake)

    def test_lazy_import_failure(self):
        self._with_mod(None)  # None in sys.modules forces ImportError
        h = types.SimpleNamespace(_TRACE=None)
        self.assertIsNone(tc._trace(h))
        self.assertIs(h._TRACE, False)


if __name__ == "__main__":
    unittest.main()
