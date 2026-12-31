import json as stdlib_json
import os
import sys
import types
import unittest


_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import gama_ui_human_result as m  # noqa: E402


class JsonProxy:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def dumps(self, value, **kwargs):
        self.calls.append((value, kwargs))
        if self.fail:
            raise RuntimeError("json failure")
        return stdlib_json.dumps(value, **kwargs)


def make_ns(keys=("text", "out", "output", "path", "ok"), human=None, json_proxy=None):
    calls = []

    def default_human(value):
        calls.append(value)
        return value.get("human") if isinstance(value, dict) else None

    ns = types.SimpleNamespace(
        _UI_HUMAN_KEYS=keys,
        _ui_human_result=human or default_human,
        json=json_proxy or JsonProxy(),
    )
    return ns, calls


class TestUiHumanResult(unittest.TestCase):
    def test_scalar_and_non_dict_shapes(self):
        ns, _ = make_ns()
        cases = (
            ("already human", "already human"),
            (["a", 2], "['a', 2]"),
            (None, ""),
            (7, "7"),
            (0, ""),
        )
        for result, expected in cases:
            with self.subTest(result=result):
                self.assertEqual(m.ui_human_result(ns, result), expected)

    def test_error_dict_and_rc_prefix_shapes(self):
        ns, _ = make_ns()
        self.assertEqual(m.ui_human_result(ns, {"ok": False, "error": "bad"}), "GRESKA: bad")
        self.assertEqual(m.ui_human_result(ns, {"ok": False}), "GRESKA: nepoznato")
        self.assertEqual(m.ui_human_result(ns, {"rc": 3, "text": "failed"}), "rc=3  failed")
        self.assertEqual(m.ui_human_result(ns, {"rc": 0, "text": "ok"}), "ok")

    def test_human_keys_are_checked_in_declared_order_and_blank_values_continue(self):
        ns, _ = make_ns(keys=("text", "out", "path"))
        self.assertEqual(
            m.ui_human_result(ns, {"out": "second", "text": "  ", "path": "third"}),
            "second",
        )
        self.assertEqual(m.ui_human_result(ns, {"extra": "ignored", "path": "known"}), "known")

    def test_missing_and_extra_keys_use_ordered_scalar_fallback(self):
        ns, _ = make_ns(keys=("text",))
        result = {"z": "last", "extra": 4, "ok": True, "via": "skip", "a": 2}
        self.assertEqual(m.ui_human_result(ns, result), "z=last  extra=4  a=2")

    def test_nested_dict_calls_humanizer_and_uses_its_result(self):
        nested = {"text": "inside"}
        ns, calls = make_ns(human=lambda value: calls.append(value) or "NESTED")
        self.assertEqual(m.ui_human_result(ns, {"out": nested}), "NESTED")
        self.assertEqual(calls, [nested])

    def test_nested_none_result_falls_through_to_json(self):
        proxy = JsonProxy()
        nested = {"value": "inside"}
        ns, calls = make_ns(human=lambda value: calls.append(value) or None, json_proxy=proxy)
        result = {"out": nested}
        self.assertEqual(m.ui_human_result(ns, result), '{"out": {"value": "inside"}}')
        self.assertEqual(calls, [nested])
        self.assertEqual(proxy.calls[0][1], {"ensure_ascii": False})

    def test_nested_humanizer_error_uses_raw_result_fallback(self):
        nested = {"text": "inside"}

        def boom(value):
            raise ValueError("humanizer failure")

        ns, _ = make_ns(human=boom)
        result = {"out": nested}
        self.assertEqual(m.ui_human_result(ns, result), str(result))

    def test_list_humanizes_dict_items_and_limits_to_eight(self):
        seen = []

        def human(value):
            seen.append(value)
            return value.get("human")

        proxy = JsonProxy()
        values = [{"human": "one"}, {"value": 2}] + list(range(9))
        ns, _ = make_ns(keys=("rows",), human=human, json_proxy=proxy)
        self.assertEqual(
            m.ui_human_result(ns, {"rows": values}),
            'one\n{"value": 2}\n0\n1\n2\n3\n4\n5',
        )
        self.assertEqual(seen, values[:2])
        self.assertEqual(len(proxy.calls), 1)

    def test_json_failure_is_swallowed_by_raw_result_fallback(self):
        proxy = JsonProxy(fail=True)
        ns, _ = make_ns(keys=("text",), json_proxy=proxy)
        result = {"nested": {"x": 1}}
        self.assertEqual(m.ui_human_result(ns, result), str(result))
        self.assertEqual(len(proxy.calls), 1)

    def test_fallback_shape_excludes_metadata_and_caps_scalar_keys(self):
        ns, _ = make_ns(keys=())
        result = {
            "ok": True,
            "_gtl_receipt": "r",
            "via": "v",
            "cached": True,
            "ms": 1,
            "node": "n",
            "cwd": "/tmp",
            "first": "1",
            "second": 2,
            "third": False,
            "fourth": "4",
            "fifth": 5,
            "sixth": "6",
            "seventh": "7",
            "eighth": "8",
            "ninth": "not shown",
        }
        self.assertEqual(
            m.ui_human_result(ns, result),
            "first=1  second=2  third=False  fourth=4  fifth=5  sixth=6  seventh=7  eighth=8",
        )


class TestHarnessWrapper(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import gama_harness as h
        except Exception as exc:  # pragma: no cover
            raise unittest.SkipTest("gama_harness import failed: %r" % (exc,))
        cls.h = h

    def test_wrapper_forwards_harness_and_result_to_core(self):
        h = self.h
        seen = []
        original = h._ui_human_result_core
        h._ui_human_result_core = lambda *args: seen.append(args) or "wrapped"
        try:
            result = h._ui_human_result({"text": "x"})
        finally:
            h._ui_human_result_core = original
        self.assertEqual(result, "wrapped")
        self.assertEqual(len(seen), 1)
        self.assertIs(seen[0][0], sys.modules[h.__name__])
        self.assertEqual(seen[0][1], {"text": "x"})


if __name__ == "__main__":
    unittest.main()
