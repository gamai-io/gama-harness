"""Offline characterization tests for gama_lsp_ast_rows.lsp_ast_rows and the harness wrapper."""
import os
import re
import sys
import types
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import gama_lsp_ast_rows as mod  # noqa: E402

SRC = '''\
def top():
    return 1


class Foo:
    def meth(self):
        return 2

    async def ameth(self):
        return 3

    class Inner:
        def deep(self):
            return 4


async def atop():
    return 5


def meth():
    return "dup"
'''


def _h(ret=None):
    return SimpleNamespace(_lsp_ret_path=ret or (lambda p: "REL:" + os.path.basename(str(p))))


class LspAstRowsTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.path = os.path.join(self._td.name, "m.py")
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(SRC)

    def rows(self, symbol, body=False, h=None, path=None):
        return mod.lsp_ast_rows(h or _h(), self.path if path is None else path, symbol, body=body)

    def test_missing_file_returns_empty(self):
        self.assertEqual(self.rows("top", path=self._td.name + "/nope.py"), [])

    def test_bad_path_types_return_empty(self):
        for p in (None, "", 123.5):
            self.assertEqual(mod.lsp_ast_rows(_h(), p, "top"), [])

    def test_directory_path_returns_empty(self):
        self.assertEqual(self.rows("top", path=self._td.name), [])

    def test_syntax_error_returns_empty(self):
        bad = os.path.join(self._td.name, "bad.py")
        with open(bad, "w") as f:
            f.write("def (:\n")
        self.assertEqual(self.rows("x", path=bad), [])

    def test_function_row_shape(self):
        r = self.rows("top")
        self.assertEqual(r, [{"name_path": "top", "kind": "Function", "file": "REL:m.py",
                              "line": 1, "end_line": 2}])
        self.assertNotIn("body", r[0])

    def test_async_function_and_class(self):
        self.assertEqual(self.rows("atop")[0]["kind"], "Function")
        c = self.rows("Foo")
        self.assertEqual(len(c), 1)
        self.assertEqual(c[0]["kind"], "Class")
        self.assertEqual(c[0]["line"], 5)

    def test_method_kind_and_qualified(self):
        r = self.rows("Foo/meth")
        # both the qualified method and the leaf-named top-level function match
        self.assertEqual(sorted(x["name_path"] for x in r), ["Foo/meth", "meth"])
        kinds = {x["name_path"]: x["kind"] for x in r}
        self.assertEqual(kinds, {"Foo/meth": "Method", "meth": "Function"})
        self.assertEqual(self.rows("Foo/ameth")[0]["kind"], "Method")

    def test_leaf_matches_multiple(self):
        r = self.rows("meth")
        self.assertEqual(sorted(x["name_path"] for x in r), ["Foo/meth", "meth"])
        kinds = {x["name_path"]: x["kind"] for x in r}
        self.assertEqual(kinds, {"Foo/meth": "Method", "meth": "Function"})

    def test_nested_class_and_method(self):
        r = self.rows("Foo/Inner")
        self.assertEqual(r[0]["kind"], "Class")
        d = self.rows("Inner/deep")
        self.assertEqual([x["name_path"] for x in d], ["Foo/Inner/deep"])
        self.assertEqual(d[0]["kind"], "Method")

    def test_suffix_match_with_slash(self):
        r = self.rows("Inner/deep")
        self.assertEqual(len(r), 1)

    def test_no_match(self):
        self.assertEqual(self.rows("zzz"), [])
        self.assertEqual(self.rows("Foo/zzz"), [])

    def test_empty_and_none_symbol(self):
        # "" leaf is "", nothing has empty name, q.endswith("/") false -> no rows
        self.assertEqual(self.rows(""), [])
        self.assertEqual(self.rows(None), [])

    def test_non_str_symbol_stringified(self):
        self.assertEqual(self.rows(0), [])
        self.assertEqual(self.rows(False), [])

    def test_body_true(self):
        r = self.rows("top", body=True)
        self.assertEqual(r[0]["body"], "def top():\n    return 1")
        m = self.rows("Foo/ameth", body=True)[0]["body"]
        self.assertTrue(m.startswith("async def ameth"))

    def test_body_truthy_values(self):
        self.assertIn("body", self.rows("top", body=1)[0])
        self.assertNotIn("body", self.rows("top", body=0)[0])
        self.assertNotIn("body", self.rows("top", body=None)[0])

    def test_unicode_names_and_body(self):
        p = os.path.join(self._td.name, "u.py")
        with open(p, "w", encoding="utf-8") as f:
            f.write('def çãő():\n    return "ñ→✓"\n')
        r = self.rows("çãő", body=True, path=p)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]["name_path"], "çãő")
        self.assertIn("ñ→✓", r[0]["body"])
        self.assertEqual(self.rows("日本", path=p), [])

    def test_invalid_bytes_replaced_not_fatal(self):
        p = os.path.join(self._td.name, "b.py")
        with open(p, "wb") as f:
            f.write(b'def ok():\n    return "\xff"\n')
        self.assertEqual(len(self.rows("ok", path=p)), 1)

    def test_empty_file(self):
        p = os.path.join(self._td.name, "e.py")
        open(p, "w").close()
        self.assertEqual(self.rows("x", path=p), [])

    def test_ret_path_receives_path_and_used_per_row(self):
        calls = []

        def ret(p):
            calls.append(p)
            return {"p": p}

        r = self.rows("meth", h=_h(ret))
        self.assertEqual(len(r), 2)
        self.assertEqual(calls, [self.path, self.path])
        self.assertEqual(r[0]["file"], {"p": self.path})

    def test_ret_path_returns_none(self):
        r = self.rows("top", h=_h(lambda p: None))
        self.assertIsNone(r[0]["file"])

    def test_ret_path_error_propagates_when_matched(self):
        def boom(p):
            raise RuntimeError("x")

        with self.assertRaises(RuntimeError):
            self.rows("top", h=_h(boom))

    def test_ret_path_not_called_without_match_or_failed_parse(self):
        def boom(p):
            raise RuntimeError("x")

        self.assertEqual(self.rows("zzz", h=_h(boom)), [])
        self.assertEqual(self.rows("top", h=_h(boom), path=self._td.name + "/no.py"), [])

    def test_missing_ret_path_attribute(self):
        with self.assertRaises(AttributeError):
            mod.lsp_ast_rows(SimpleNamespace(), self.path, "top")

    def test_body_default_false(self):
        r = mod.lsp_ast_rows(_h(), self.path, "top")
        self.assertNotIn("body", r[0])

    def test_end_line_none_when_missing(self):
        # functions defined in a one-liner still have end_line; verify int types
        r = self.rows("top")[0]
        self.assertIsInstance(r["line"], int)
        self.assertIsInstance(r["end_line"], int)


class WrapperTests(unittest.TestCase):
    """Exec the wrapper definition from gama_harness.py source in a fake namespace
    (avoids importing the heavy harness)."""

    def _load(self):
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        with open(os.path.join(root, "gama_harness.py"), encoding="utf-8") as f:
            text = f.read()
        m = re.search(r"^def _lsp_ast_rows\(path, symbol, body=False\):\n(?:    .*\n)+", text, re.M)
        self.assertIsNotNone(m)
        name = "fake_harness_for_lsp_rows"
        fake = types.ModuleType(name)
        sys.modules[name] = fake
        self.addCleanup(sys.modules.pop, name, None)
        fake.sys = sys
        fake.__dict__["_lsp_ast_rows_core"] = mod.lsp_ast_rows
        fake._lsp_ret_path = lambda p: "W:" + str(p)
        exec(compile(m.group(0), "wrapper", "exec"), fake.__dict__)
        return fake

    def test_wrapper_default_body_false_and_real_core(self):
        import tempfile
        fake = self._load()
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "w.py")
            with open(p, "w") as f:
                f.write(SRC)
            r = fake._lsp_ast_rows(p, "top")
            self.assertEqual(r[0]["file"], "W:" + p)
            self.assertNotIn("body", r[0])
            self.assertIn("body", fake._lsp_ast_rows(p, "top", body=True)[0])
            self.assertIn("body", fake._lsp_ast_rows(p, symbol="top", body=True)[0])

    def test_wrapper_forwards_harness_module_and_keyword(self):
        fake = self._load()
        seen = []

        def core(harness, path, symbol, body=None):
            seen.append((harness, path, symbol, body))
            return "R"

        fake._lsp_ast_rows_core = core
        self.assertEqual(fake._lsp_ast_rows("p", "s"), "R")
        self.assertEqual(fake._lsp_ast_rows("p", "s", body=True), "R")
        self.assertEqual(fake._lsp_ast_rows(None, None), "R")
        self.assertIs(seen[0][0], fake)
        self.assertEqual(seen[0][1:], ("p", "s", False))
        self.assertEqual(seen[1][3], True)
        self.assertEqual(seen[2][1:3], (None, None))

    def test_wrapper_passes_through_core_shapes(self):
        fake = self._load()
        for val in ([], None, {"a": 1}, [{"x": 1}]):
            fake._lsp_ast_rows_core = lambda *a, _v=val, **k: _v
            self.assertIs(fake._lsp_ast_rows("p", "s"), val)


if __name__ == "__main__":
    unittest.main()
