"""Offline characterization tests for gama_hist_steps_compact.hist_steps_compact and the harness wrapper."""
import ast
import inspect
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from gama_hist_steps_compact import hist_steps_compact  # noqa: E402


def H():
    return types.SimpleNamespace()


def run(traj, **kw):
    return hist_steps_compact(H(), traj, **kw)


def steps(n):
    return [{"tool": "t%d" % i, "ok": True} for i in range(n)]


class TestDefaultsAndLimits(unittest.TestCase):
    def test_default_limit_20(self):
        out = run(steps(30))
        self.assertEqual(len(out), 20)
        self.assertEqual(out[0]["tool"], "t10")
        self.assertEqual(out[-1]["tool"], "t29")

    def test_short_traj_all_kept(self):
        self.assertEqual(run(steps(3)), steps(3))

    def test_exact_limit(self):
        self.assertEqual(len(run(steps(20))), 20)

    def test_custom_limit(self):
        out = run(steps(10), limit=3)
        self.assertEqual([x["tool"] for x in out], ["t7", "t8", "t9"])

    def test_limit_zero_returns_all(self):
        self.assertEqual(len(run(steps(30), limit=0)), 30)

    def test_negative_limit_drops_head(self):
        out = run(steps(10), limit=-3)
        self.assertEqual([x["tool"] for x in out], ["t%d" % i for i in range(3, 10)])

    def test_float_limit_truncated(self):
        self.assertEqual(len(run(steps(10), limit=2.9)), 2)

    def test_str_numeric_limit(self):
        self.assertEqual(len(run(steps(10), limit="4")), 4)

    def test_str_bad_limit_returns_empty(self):
        self.assertEqual(run(steps(10), limit="abc"), [])

    def test_none_limit_returns_empty(self):
        self.assertEqual(run(steps(10), limit=None), [])

    def test_limit_larger_than_traj(self):
        self.assertEqual(len(run(steps(4), limit=100)), 4)


class TestTrajInputs(unittest.TestCase):
    def test_falsy(self):
        for v in (None, [], "", 0):
            self.assertEqual(run(v), [])

    def test_non_iterable_object(self):
        self.assertEqual(run(object()), [])
        self.assertEqual(run(5), [])

    def test_tuple_and_iterator(self):
        self.assertEqual(len(run(tuple(steps(3)))), 3)
        self.assertEqual(len(run(iter(steps(3)))), 3)

    def test_dict_traj_iterates_keys(self):
        self.assertEqual(run({"a": 1, "b": 2}), [{"tool": "a", "ok": True}, {"tool": "b", "ok": True}])

    def test_string_traj_iterates_chars(self):
        self.assertEqual([x["tool"] for x in run("ab")], ["a", "b"])

    def test_returns_copy_source_untouched(self):
        src = steps(3)
        snap = [dict(x) for x in src]
        out = run(src)
        self.assertIsNot(out, src)
        self.assertEqual(src, snap)
        self.assertIsNot(out[0], src[0])
        out[0]["tool"] = "changed"
        self.assertEqual(src[0]["tool"], "t0")

    def test_nested_not_shared(self):
        src = [{"tool": "x", "args": {"a": [1, 2]}}]
        out = run(src)
        out[0]["args"]["a"].append(3)
        self.assertEqual(src[0]["args"]["a"], [1, 2])


class TestItemTypes(unittest.TestCase):
    def test_dict_needs_tool_or_name(self):
        out = run([{"x": 1}, {"name": "n"}, {"tool": "t"}, {"tool": "", "name": ""}, {}])
        self.assertEqual(out, [{"name": "n"}, {"tool": "t"}])

    def test_str_items(self):
        out = run(["  hello  ", "", "   ", "x" * 200])
        self.assertEqual(out[0], {"tool": "hello", "ok": True})
        self.assertEqual(len(out), 2)
        self.assertEqual(out[1]["tool"], "x" * 120)

    def test_other_types_dropped(self):
        self.assertEqual(run([1, 2.0, None, True, [1], ("a",), object()]), [])

    def test_unicode(self):
        out = run(["ferramenta_ção_🔧", {"tool": "ü", "note": "日本語"}])
        self.assertEqual(out[0]["tool"], "ferramenta_ção_🔧")
        self.assertEqual(out[1]["note"], "日本語")


class TestCapping(unittest.TestCase):
    def test_long_string_truncated(self):
        out = run([{"tool": "t", "s": "a" * 2000}])
        self.assertEqual(out[0]["s"], "a" * 1600 + "…")

    def test_string_at_limit_not_marked(self):
        out = run([{"tool": "t", "s": "a" * 1600}])
        self.assertEqual(out[0]["s"], "a" * 1600)

    def test_list_capped_to_20(self):
        out = run([{"tool": "t", "l": list(range(50))}])
        self.assertEqual(out[0]["l"], list(range(20)))

    def test_tuple_becomes_list(self):
        self.assertEqual(run([{"tool": "t", "l": (1, 2)}])[0]["l"], [1, 2])

    def test_skip_keys_removed(self):
        d = {"tool": "t", "gate": 1, "gate_rank": 1, "truth": 1, "evidence_bundle": 1,
             "proof": 1, "evidence_sources": 1, "raw_html": "<p>", "keep": 1}
        self.assertEqual(run([d]), [{"tool": "t", "keep": 1}])

    def test_skip_keys_nested(self):
        self.assertEqual(run([{"tool": "t", "r": {"proof": 1, "v": 2}}])[0]["r"], {"v": 2})

    def test_depth_limit(self):
        d = {"tool": "t", "a": {"b": {"c": {"d": 1, "tool": "z", "name": "n", "ok": False, "zz": 2}}}}
        self.assertEqual(run([d])[0]["a"]["b"]["c"], {"tool": "z", "name": "n", "ok": False})

    def test_scalars_preserved(self):
        d = {"tool": "t", "a": None, "b": True, "c": 3, "d": 1.5}
        self.assertEqual(run([d])[0], d)

    def test_non_str_keys_stringified(self):
        self.assertEqual(run([{"tool": "t", 1: "x"}])[0]["1"], "x")

    def test_arbitrary_object_stringified(self):
        class O:
            def __str__(self):
                return "obj!"
        self.assertEqual(run([{"tool": "t", "o": O()}])[0]["o"], "obj!")

    def test_set_stringified(self):
        self.assertEqual(run([{"tool": "t", "s": {1}}])[0]["s"], "{1}")

    def test_exception_in_str_returns_empty(self):
        class Bad:
            def __str__(self):
                raise RuntimeError("x")
        self.assertEqual(run([{"tool": "t", "o": Bad()}]), [])

    def test_tool_non_str_truthy(self):
        self.assertEqual(run([{"tool": 5}]), [{"tool": 5}])


class TestHarnessArg(unittest.TestCase):
    def test_harness_variants_ignored(self):
        for h in (None, object(), H(), {}):
            self.assertEqual(hist_steps_compact(h, steps(2)), steps(2))

    def test_result_shape(self):
        out = run(steps(2))
        self.assertIsInstance(out, list)
        self.assertTrue(all(isinstance(x, dict) for x in out))


class TestWrapper(unittest.TestCase):
    """Compile the real wrapper from gama_harness.py source into a fake namespace (no heavy import)."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "gama_harness.py"), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        fn = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_hist_steps_compact"]
        assert fn, "wrapper missing"
        cls.fn_node = fn[0]

    def build(self, core):
        modname = "fake_harness_ns_hist"
        fake = types.ModuleType(modname)
        fake.sys = sys
        fake._hist_steps_compact_core = core
        sys.modules[modname] = fake
        self.addCleanup(sys.modules.pop, modname, None)
        code = compile(ast.Module(body=[self.fn_node], type_ignores=[]), "gama_harness.py", "exec")
        exec(code, fake.__dict__)
        return fake

    def test_default_limit_and_namespace(self):
        calls = []

        def core(h, traj, limit=20):
            calls.append((h, traj, limit))
            return "R"
        fake = self.build(core)
        self.assertEqual(fake._hist_steps_compact([1]), "R")
        self.assertIs(calls[0][0], fake)
        self.assertEqual(calls[0][1], [1])
        self.assertEqual(calls[0][2], 20)

    def test_keyword_and_positional_forwarding(self):
        seen = []
        fake = self.build(lambda h, t, limit=20: seen.append(limit) or [])
        fake._hist_steps_compact([], limit=5)
        fake._hist_steps_compact([], 7)
        self.assertEqual(seen, [5, 7])

    def test_wrapper_end_to_end(self):
        fake = self.build(hist_steps_compact)
        self.assertEqual(len(fake._hist_steps_compact(steps(30))), 20)
        self.assertEqual(len(fake._hist_steps_compact(steps(30), limit=2)), 2)
        self.assertEqual(fake._hist_steps_compact(None), [])

    def test_wrapper_signature(self):
        fake = self.build(hist_steps_compact)
        p = inspect.signature(fake._hist_steps_compact).parameters
        self.assertEqual(list(p), ["traj", "limit"])
        self.assertEqual(p["limit"].default, 20)


if __name__ == "__main__":
    unittest.main()
