"""Batch 148: static tests for compacted extracted wrapper blocks in gama_harness.py.

Wrappers went from 5 lines (import, blank, blank, def, return) to 3 lines
(import, def, return). Tests are static (AST/source) and never import gama_harness.
"""
import ast
import re
import unittest
from pathlib import Path

HARNESS = Path(__file__).resolve().parents[2] / "gama_harness.py"
IMPORT_RE = re.compile(r"^from (\S+) import (\w+) as (\w+)\s*$")

SRC = HARNESS.read_text(encoding="utf-8")
LINES = SRC.split("\n")
TREE = ast.parse(SRC)


def _is_sys_modules_name(node):
    return (
        isinstance(node, ast.Subscript)
        and isinstance(node.value, ast.Attribute)
        and node.value.attr == "modules"
        and isinstance(node.value.value, ast.Name)
        and node.value.value.id == "sys"
        and isinstance(node.slice, ast.Name)
        and node.slice.id == "__name__"
    )


def _collect():
    """Return list of (funcdef, import_match, import_lineno) for compacted wrappers."""
    out = []
    for nd in TREE.body:
        if not isinstance(nd, ast.FunctionDef) or nd.decorator_list:
            continue
        idx = nd.lineno - 1
        if idx == 0:
            continue
        m = IMPORT_RE.match(LINES[idx - 1])
        if not m or len(nd.body) != 1 or not isinstance(nd.body[0], ast.Return):
            continue
        call = nd.body[0].value
        if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                and call.func.id == m.group(3)):
            continue
        out.append((nd, m, idx))  # idx is 0-based def line; import at idx-1
    return out


WRAPPERS = _collect()


class CompactedWrapperTests(unittest.TestCase):
    def test_count_at_least_1900(self):
        self.assertGreaterEqual(len(WRAPPERS), 1900)

    def test_import_immediately_precedes_def(self):
        bad = []
        for nd, m, idx in WRAPPERS:
            if not IMPORT_RE.match(LINES[idx - 1]) or LINES[idx - 1].strip() == "":
                bad.append(nd.name)
            if not LINES[idx].startswith("def " + nd.name + "("):
                bad.append(nd.name)
        self.assertEqual(bad, [])

    def test_return_line_directly_follows_def_signature(self):
        bad = []
        for nd, m, idx in WRAPPERS:
            ret = nd.body[0]
            if ret.lineno - 1 < idx or LINES[ret.lineno - 1].strip() == "":
                bad.append(nd.name)
            if not LINES[ret.lineno - 1].lstrip().startswith("return " + m.group(3) + "("):
                bad.append(nd.name)
        self.assertEqual(bad, [])

    def test_no_blank_lines_between_import_and_def(self):
        bad = [nd.name for nd, m, idx in WRAPPERS
               if any(not LINES[i].strip() for i in range(idx - 1, idx + 1))]
        self.assertEqual(bad, [])
        # No leftover 5-line pattern for one-return wrapper bodies (docstring
        # helper functions legitimately keep their blank lines).
        by_line = {nd.lineno: nd for nd in TREE.body if isinstance(nd, ast.FunctionDef)}
        for i, line in enumerate(LINES[:-3]):
            m = IMPORT_RE.match(line)
            if m and m.group(3).endswith("_core"):
                if (LINES[i + 1] == "" and LINES[i + 2] == ""
                        and LINES[i + 3].startswith("def ")):
                    nd = by_line.get(i + 4)
                    if (nd and len(nd.body) == 1 and isinstance(nd.body[0], ast.Return)
                            and isinstance(nd.body[0].value, ast.Call)
                            and isinstance(nd.body[0].value.func, ast.Name)
                            and nd.body[0].value.func.id == m.group(3)):
                        self.fail("uncompacted wrapper at line %d" % (i + 1))

    def test_first_argument_is_sys_modules_name(self):
        bad = []
        for nd, m, idx in WRAPPERS:
            # Legacy root-module wrappers (gama_*) forward raw params without
            # a harness module; gama_core package wrappers always pass it.
            if not m.group(1).startswith("gama_core"):
                continue
            call = nd.body[0].value
            if not call.args or not _is_sys_modules_name(call.args[0]):
                bad.append(nd.name)
        self.assertEqual(bad, [])

    def test_params_and_keywords_forwarded(self):
        bad = []
        for nd, m, idx in WRAPPERS:
            if not m.group(1).startswith("gama_core"):
                continue  # legacy root-module shims have custom extra wiring
            a = nd.args
            call = nd.body[0].value
            has_harness = bool(call.args) and _is_sys_modules_name(call.args[0])
            rest = call.args[1:] if has_harness else call.args
            expected_pos = [p.arg for p in a.posonlyargs + a.args]
            got_pos, got_star = [], None
            for x in rest:
                if isinstance(x, ast.Starred):
                    got_star = x.value.id if isinstance(x.value, ast.Name) else "?"
                elif isinstance(x, ast.Name):
                    got_pos.append(x.id)
                else:
                    got_pos.append("?")
            kw = {}
            got_dstar = None
            for k in call.keywords:
                if k.arg is None:
                    got_dstar = k.value.id if isinstance(k.value, ast.Name) else "?"
                else:
                    kw[k.arg] = k.value.id if isinstance(k.value, ast.Name) else "?"
            # every declared parameter must be forwarded exactly once
            forwarded = got_pos + list(kw.values())
            declared = expected_pos + [p.arg for p in a.kwonlyargs]
            if sorted(forwarded) != sorted(declared):
                bad.append(nd.name)
                continue
            for k, v in kw.items():
                if k != v:
                    bad.append(nd.name)
            if (a.vararg.arg if a.vararg else None) != got_star:
                bad.append(nd.name)
            if (a.kwarg.arg if a.kwarg else None) != got_dstar:
                bad.append(nd.name)
            # positional params forwarded in declared order
            if got_pos != expected_pos[: len(got_pos)]:
                bad.append(nd.name)
        self.assertEqual(bad, [])

    def test_no_duplicate_import_alias_for_wrappers(self):
        counts = {}
        for line in LINES:
            m = IMPORT_RE.match(line)
            if m:
                counts[m.group(3)] = counts.get(m.group(3), 0) + 1
        dups = [m.group(3) for nd, m, idx in WRAPPERS if counts[m.group(3)] != 1]
        self.assertEqual(dups, [])

    def test_wrapper_aliases_unique_across_wrappers(self):
        aliases = [m.group(3) for nd, m, idx in WRAPPERS]
        self.assertEqual(len(aliases), len(set(aliases)))

    def test_wrapper_names_unique(self):
        names = [nd.name for nd, m, idx in WRAPPERS]
        self.assertEqual(len(names), len(set(names)))

    def test_representative_marker_try_fast_pct(self):
        block = (
            "from gama_try_fast_pct import try_fast_pct as try_fast_pct_core\n"
            "def try_fast_pct(text):\n"
            "    return try_fast_pct_core(sys.modules[__name__], text)\n"
        )
        self.assertIn(block, SRC)
        self.assertIn("def try_fast_pct(text):", SRC)
        self.assertIn("    return try_fast_pct_core(sys.modules[__name__], text)", SRC)
        self.assertIn("try_fast_pct", [nd.name for nd, m, i in WRAPPERS])


if __name__ == "__main__":
    unittest.main()
