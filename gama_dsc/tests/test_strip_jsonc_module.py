"""Offline characterization tests for gama_strip_jsonc.strip_jsonc and the harness wrapper."""
import json
import re
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_strip_jsonc as m  # noqa: E402

H = types.SimpleNamespace()


def S(s):
    return m.strip_jsonc(H, s)


class TestComments(unittest.TestCase):
    def test_line_comment(self):
        self.assertEqual(S('{"a":1} // c'), '{"a":1} ')
        self.assertEqual(S('{"a":1, // c\n"b":2}'), '{"a":1, \n"b":2}')

    def test_line_comment_crlf_keeps_newline(self):
        self.assertEqual(S('1 // c\r\n2'), '1 \r\n2')
        self.assertEqual(S('1 // c\r2'), '1 \r2')

    def test_block_comment(self):
        self.assertEqual(S('{/* x */"a":1}'), '{"a":1}')
        self.assertEqual(S('[1,/* a\nb */2]'), '[1,2]')

    def test_block_comment_with_stars(self):
        self.assertEqual(S('a/** x **/b'), 'ab')
        self.assertEqual(S('a/**/b'), 'ab')

    def test_nested_markers(self):
        self.assertEqual(S('a/* // */b'), 'ab')
        self.assertEqual(S('a// /* \nb'), 'a\nb')

    def test_only_comment(self):
        self.assertEqual(S('// only'), '')
        self.assertEqual(S('/* only */'), '')

    def test_lone_slash_kept(self):
        self.assertEqual(S('a/b'), 'a/b')
        self.assertEqual(S('/'), '/')
        self.assertEqual(S('a/'), 'a/')


class TestStrings(unittest.TestCase):
    def test_url_in_string(self):
        s = '{"u":"https://x.io/a//b"}'
        self.assertEqual(S(s), s)

    def test_comment_markers_in_string(self):
        s = '{"a":"/* not */ // not"}'
        self.assertEqual(S(s), s)

    def test_escaped_quote(self):
        s = '{"a":"q\\" // still string"} // gone'
        self.assertEqual(S(s), '{"a":"q\\" // still string"} ')

    def test_escaped_backslash_then_quote_ends_string(self):
        s = '{"a":"x\\\\"} // gone'
        self.assertEqual(S(s), '{"a":"x\\\\"} ')

    def test_url_then_comment(self):
        s = '{"u":"http://a"/* c */,"v":"//"}'
        self.assertEqual(S(s), '{"u":"http://a","v":"//"}')

    def test_unterminated_string_preserved(self):
        s = '"abc // x'
        self.assertEqual(S(s), s)

    def test_json_loads_roundtrip(self):
        src = '{\n // c\n "u": "http://h/p", /* b */ "k": [1, 2]\n}'
        self.assertEqual(json.loads(S(src)), {"u": "http://h/p", "k": [1, 2]})


class TestTrailingCommas(unittest.TestCase):
    def test_trailing_commas_not_removed(self):
        self.assertEqual(S('[1,2,]'), '[1,2,]')
        self.assertEqual(S('{"a":1,}'), '{"a":1,}')

    def test_trailing_comma_before_comment_kept(self):
        self.assertEqual(S('[1,2, // c\n]'), '[1,2, \n]')
        with self.assertRaises(ValueError):
            json.loads(S('[1,2, // c\n]'))


class TestWhitespaceUnicode(unittest.TestCase):
    def test_whitespace_preserved(self):
        s = '  {\n\t"a" :\r\n 1 }\n  '
        self.assertEqual(S(s), s)

    def test_unicode_preserved(self):
        s = '{"š":"čćž 日本 🙂"} // ђ'
        self.assertEqual(S(s), '{"š":"čćž 日本 🙂"} ')

    def test_unicode_in_comment_removed(self):
        self.assertEqual(S('a/* 日本 */b'), 'ab')


class TestEdgeInputs(unittest.TestCase):
    def test_empty_and_none_returned_as_is(self):
        self.assertEqual(S(''), '')
        self.assertIsNone(S(None))

    def test_falsy_non_str_returned_as_is(self):
        self.assertEqual(S(0), 0)
        self.assertEqual(S([]), [])
        self.assertEqual(S(b''), b'')

    def test_truthy_non_str_without_len_raises(self):
        with self.assertRaises(TypeError):
            S(5)

    def test_unclosed_block_comment_swallows_rest(self):
        self.assertEqual(S('a/* never'), 'a')
        self.assertEqual(S('a/*'), 'a')
        self.assertEqual(S('a/* x *'), 'a')

    def test_unclosed_line_comment(self):
        self.assertEqual(S('a//'), 'a')
        self.assertEqual(S('a // x'), 'a ')

    def test_star_slash_alone_kept(self):
        self.assertEqual(S('a */ b'), 'a */ b')

    def test_no_comments_identity(self):
        s = '{"a":[1,2,{"b":null}]}'
        self.assertEqual(S(s), s)


class TestShapes(unittest.TestCase):
    def test_returns_str(self):
        for s in ['x', '//c', '/*c*/', '{"a":"//"}']:
            self.assertIsInstance(S(s), str)

    def test_idempotent(self):
        for s in ['{"a":1} // c', '{/*x*/"u":"http://a"}', 'a/* x', '"q\\" //"', '1 // c\r\n2']:
            once = S(s)
            self.assertEqual(S(once), once)

    def test_harness_arg_unused(self):
        self.assertEqual(m.strip_jsonc(None, 'a//b'), 'a')
        self.assertEqual(m.strip_jsonc(object(), 'a//b'), 'a')

    def test_module_has_no_imports(self):
        src = (ROOT / "gama_core" / "parsers" / "strip_jsonc.py").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"^\s*(import|from)\s", src, re.M))


class TestWrapper(unittest.TestCase):
    def test_wrapper_source_forwards_module_namespace(self):
        src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
        self.assertIn("from gama_strip_jsonc import strip_jsonc as _strip_jsonc_core", src)
        self.assertRegex(
            src,
            r"def _strip_jsonc\(s\):\n\s+return _strip_jsonc_core\(sys\.modules\[__name__\], s\)",
        )

    def test_wrapper_forwarding_simulated(self):
        calls = []
        fake_mod = types.ModuleType("fake_harness")

        def core(h, s):
            calls.append((h, s))
            return m.strip_jsonc(h, s)

        ns = {
            "sys": types.SimpleNamespace(modules={"fake_harness": fake_mod}),
            "__name__": "fake_harness",
            "_strip_jsonc_core": core,
        }
        exec("def _strip_jsonc(s):\n    return _strip_jsonc_core(sys.modules[__name__], s)\n", ns)
        self.assertEqual(ns["_strip_jsonc"]('{"a":1}//x'), '{"a":1}')
        self.assertEqual(calls, [(fake_mod, '{"a":1}//x')])


if __name__ == "__main__":
    unittest.main()
