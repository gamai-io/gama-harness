import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from gama_plugin_validate_args import plugin_validate_args as pva  # noqa: E402

H = types.SimpleNamespace()


def v(schema, args):
    return pva(H, schema, args)


def P(t):
    return {"properties": {"k": {"type": t}}}


class TestPluginValidateArgsModule(unittest.TestCase):
    def test_non_dict_schema_ok(self):
        for s in (None, [], "x", 5, ()):
            self.assertEqual(v(s, {"a": 1}), "")

    def test_empty_schema(self):
        self.assertEqual(v({}, {}), "")
        self.assertEqual(v({}, {"a": object()}), "")

    def test_required_missing(self):
        s = {"required": ["a", "b"], "properties": {}}
        self.assertEqual(v(s, {"a": 1}), "nedostaje obavezno polje 'b'")
        self.assertEqual(v(s, {}), "nedostaje obavezno polje 'a'")
        self.assertEqual(v(s, {"a": None, "b": None}), "")

    def test_required_unicode(self):
        s = {"required": ["čšž"]}
        self.assertEqual(v(s, {}), "nedostaje obavezno polje 'čšž'")
        self.assertEqual(v(s, {"čšž": 1}), "")

    def test_required_none_or_empty(self):
        self.assertEqual(v({"required": None}, {}), "")
        self.assertEqual(v({"required": []}, {}), "")

    def test_additional_properties_false(self):
        s = {"properties": {"a": {}}, "additionalProperties": False}
        self.assertEqual(v(s, {"a": 1}), "")
        self.assertEqual(v(s, {"z": 1, "b": 2}), "nedozvoljena polja: b, z")

    def test_additional_properties_limit_six_sorted(self):
        s = {"additionalProperties": False}
        r = v(s, dict((k, 1) for k in "hgfedcba"))
        self.assertEqual(r, "nedozvoljena polja: a, b, c, d, e, f")

    def test_additional_properties_true_or_missing(self):
        self.assertEqual(v({"additionalProperties": True}, {"x": 1}), "")
        self.assertEqual(v({"additionalProperties": 0}, {"x": 1}), "")

    def test_required_checked_before_extra(self):
        s = {"required": ["a"], "additionalProperties": False}
        self.assertEqual(v(s, {"x": 1}), "nedostaje obavezno polje 'a'")

    def test_types_ok(self):
        s = {"properties": {
            "s": {"type": "string"}, "i": {"type": "integer"}, "n": {"type": "number"},
            "b": {"type": "boolean"}, "a": {"type": "array"}, "o": {"type": "object"}}}
        self.assertEqual(v(s, {"s": "ž", "i": 3, "n": 1.5, "b": False, "a": [], "o": {}}), "")
        self.assertEqual(v(s, {"n": 2}), "")

    def test_types_errors(self):
        self.assertEqual(v(P("string"), {"k": 1}), "'k' mora biti string")
        self.assertEqual(v(P("integer"), {"k": 1.0}), "'k' mora biti integer")
        self.assertEqual(v(P("integer"), {"k": "1"}), "'k' mora biti integer")
        self.assertEqual(v(P("number"), {"k": "1"}), "'k' mora biti number")
        self.assertEqual(v(P("boolean"), {"k": 1}), "'k' mora biti boolean")
        self.assertEqual(v(P("array"), {"k": ()}), "'k' mora biti array")
        self.assertEqual(v(P("object"), {"k": []}), "'k' mora biti object")
        self.assertEqual(v(P("string"), {"k": None}), "'k' mora biti string")

    def test_bool_not_int_or_number(self):
        self.assertEqual(v(P("integer"), {"k": True}), "'k' mora biti integer")
        self.assertEqual(v(P("number"), {"k": False}), "'k' mora biti number")

    def test_unknown_or_nonstring_type_skipped(self):
        for t in ("null", "weird", None, ["string"], 5):
            self.assertEqual(v(P(t), {"k": object()}), "")

    def test_unicode_key_type_error(self):
        s = {"properties": {"ključ": {"type": "string"}}}
        self.assertEqual(v(s, {"ključ": 1}), "'ključ' mora biti string")

    def test_unsupported_keywords_ignored(self):
        s = {"properties": {"k": {"type": "integer", "enum": [1, 2], "minimum": 5,
                                  "maximum": 6, "default": 9}}}
        self.assertEqual(v(s, {"k": 100}), "")
        self.assertEqual(v(s, {}), "")

    def test_nested_not_validated(self):
        s = {"properties": {"o": {"type": "object",
                                  "properties": {"x": {"type": "string"}},
                                  "required": ["x"]}}}
        self.assertEqual(v(s, {"o": {"x": 1}}), "")
        self.assertEqual(v(s, {"o": 1}), "'o' mora biti object")

    def test_property_schema_falsy_or_none(self):
        self.assertEqual(v({"properties": {"k": None}}, {"k": 1}), "")
        self.assertEqual(v({"properties": None}, {"k": 1}), "")

    def test_returns_str(self):
        self.assertIsInstance(v({}, {}), str)
        self.assertIsInstance(v({"required": ["a"]}, {}), str)

    def test_malformed_args_none(self):
        self.assertTrue(v({"required": ["a"]}, None).startswith("validacija: "))
        self.assertTrue(v({"properties": {}}, None).startswith("validacija: "))

    def test_malformed_args_list(self):
        self.assertTrue(v({"required": ["a"]}, ["a"]).startswith("validacija: "))
        r = v({"required": ["a"], "properties": {"a": {"type": "string"}}}, ["a"])
        self.assertTrue(r.startswith("validacija: "))

    def test_malformed_props(self):
        self.assertTrue(v({"properties": [1]}, {"a": 1}).startswith("validacija: "))
        self.assertTrue(v({"properties": {"a": "str"}}, {"a": 1}).startswith("validacija: "))

    def test_malformed_required_int(self):
        self.assertTrue(v({"required": 5}, {}).startswith("validacija: "))

    def test_error_message_truncated(self):
        class Bad(dict):
            def items(self):
                raise RuntimeError("x" * 500)
        self.assertEqual(v({"properties": {}}, Bad()), "validacija: " + "x" * 100)

    def test_harness_ignored(self):
        self.assertEqual(pva(None, {"required": ["a"]}, {"a": 1}), "")


class TestWrapper(unittest.TestCase):
    def _gh(self):
        try:
            import gama_harness as gh
        except Exception as e:
            self.skipTest("gama_harness import failed: %r" % (e,))
        return gh

    def test_wrapper_forwards(self):
        gh = self._gh()
        import unittest.mock as m
        with m.patch.object(gh, "_plugin_validate_args_core") as core:
            core.return_value = "R"
            self.assertEqual(gh._plugin_validate_args({"a": 1}, {"b": 2}), "R")
            core.assert_called_once_with(sys.modules[gh.__name__], {"a": 1}, {"b": 2})

    def test_wrapper_real(self):
        gh = self._gh()
        self.assertEqual(gh._plugin_validate_args({"required": ["a"]}, {}),
                         "nedostaje obavezno polje 'a'")
        self.assertEqual(gh._plugin_validate_args(None, {}), "")


if __name__ == "__main__":
    unittest.main()
