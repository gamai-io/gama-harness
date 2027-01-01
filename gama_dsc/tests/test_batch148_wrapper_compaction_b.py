"""Batch 148: static invariants for compacted wrapper blocks in gama_harness.py."""
import ast
import importlib.util
import os
import py_compile
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, "gama_harness.py")
with open(SRC, encoding="utf-8") as _f:
    TEXT = _f.read()
TREE = ast.parse(TEXT)
BODY = TREE.body


def _is_sysmod(node):
    return (
        isinstance(node, ast.Subscript)
        and isinstance(node.value, ast.Attribute)
        and node.value.attr == "modules"
        and isinstance(node.value.value, ast.Name)
        and node.value.value.id == "sys"
        and isinstance(node.slice, ast.Name)
        and node.slice.id == "__name__"
    )


def _compacted():
    out = []
    for i, fn in enumerate(BODY):
        if not (isinstance(fn, ast.FunctionDef) and i):
            continue
        imp = BODY[i - 1]
        if not (isinstance(imp, ast.ImportFrom) and imp.level == 0 and len(imp.names) == 1):
            continue
        if not imp.names[0].asname:
            continue
        if imp.lineno != fn.lineno - 1 or imp.end_lineno != imp.lineno:
            continue
        if fn.end_lineno not in (fn.lineno, fn.lineno + 1) or len(fn.body) != 1:
            continue
        ret = fn.body[0]
        if not isinstance(ret, ast.Return) or not isinstance(ret.value, ast.Call):
            continue
        call = ret.value
        if isinstance(call.func, ast.Name) and call.func.id == imp.names[0].asname:
            out.append((imp, fn, call))
    return out


WRAPPERS = _compacted()


class WrapperCompactionB(unittest.TestCase):
    def test_compiles(self):
        compile(TEXT, SRC, "exec")

    def test_single_return_functions_enumerated(self):
        single = [
            f for f in BODY
            if isinstance(f, ast.FunctionDef)
            and sum(isinstance(n, ast.Return) for n in ast.walk(f)) == 1
        ]
        self.assertGreaterEqual(len(single), len(WRAPPERS))

    def test_wrapper_count(self):
        self.assertGreaterEqual(len(WRAPPERS), 1900)

    def test_three_consecutive_lines(self):
        lines = TEXT.split("\n")
        for imp, fn, _ in WRAPPERS:
            blk = lines[imp.lineno - 1: fn.end_lineno]
            self.assertEqual(len(blk), 2, fn.name)
            self.assertTrue(blk[0].startswith("from "), fn.name)
            self.assertTrue(blk[1].startswith("def %s(" % fn.name), fn.name)
            self.assertIn(" return ", blk[1], fn.name)

    def test_no_decorators_and_call_shape(self):
        for imp, fn, call in WRAPPERS:
            self.assertEqual(fn.decorator_list, [], fn.name)
            if imp.module.startswith("gama_core"):
                self.assertTrue(call.args and _is_sysmod(call.args[0]), fn.name)
            else:
                self.assertTrue(call.args, fn.name)

    def test_signature_forwarding(self):
        """Every parameter of the wrapper is forwarded to the call."""
        for imp, fn, call in WRAPPERS:
            a = fn.args
            names = [p.arg for p in a.posonlyargs + a.args]
            has_harness = bool(call.args) and _is_sysmod(call.args[0])
            call_params = call.args[1:] if has_harness else call.args
            passed = [x.id for x in call_params if isinstance(x, ast.Name)]
            passed += [x.value.id for x in call_params
                       if isinstance(x, ast.Starred) and isinstance(x.value, ast.Name)]
            passed += [k.value.id for k in call.keywords if isinstance(k.value, ast.Name)]
            for n in names + [p.arg for p in a.kwonlyargs]:
                self.assertIn(n, passed, "%s: %s not forwarded" % (fn.name, n))
            if a.vararg:
                self.assertIn(a.vararg.arg, passed, fn.name)
            if a.kwarg:
                self.assertTrue(any(k.arg is None for k in call.keywords), fn.name)
            self.assertLessEqual(len(a.defaults), len(a.posonlyargs + a.args), fn.name)

    def test_modules_resolve(self):
        cache = {}
        for imp, fn, _ in WRAPPERS:
            mod = imp.module
            if mod not in cache:
                base = os.path.join(ROOT, *mod.split("."))
                ok = os.path.isfile(base + ".py") or os.path.isfile(os.path.join(base, "__init__.py"))
                if not ok and not mod.startswith("gama_core"):
                    ok = importlib.util.find_spec(mod.split(".")[0]) is not None
                cache[mod] = ok
            self.assertTrue(cache[mod], "%s: unresolved module %s" % (fn.name, mod))
        self.assertTrue(any(m.startswith("gama_core") for m in cache))

    def test_one_alias_per_wrapper(self):
        aliases = {}
        for imp, fn, call in WRAPPERS:
            alias = imp.names[0].asname
            aliases.setdefault(alias, []).append(fn.name)
            self.assertEqual(call.func.id, alias, fn.name)
            self.assertTrue(
                alias.endswith("_wrapped") or alias.startswith("_") or alias.startswith(fn.name[:3]),
                alias,
            )
        for alias, fns in aliases.items():
            # each alias import serves exactly one wrapper in its block
            self.assertEqual(len(fns), 1, (alias, fns))
        self.assertIn("_apply_fastpath_core_gate_wrapped", aliases)

    def test_known_overrides_present(self):
        self.assertIn("_apply_fastpath_core_gate_wrapped", TEXT)
        self.assertIn("_prometheus_text_wrapped", TEXT)

    def test_key_toplevel_preserved(self):
        names = {}
        for n in BODY:
            if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
                names[n.name] = n
        for k in ("main", "HarnessHandler", "_shared_path", "_probe_local_cdp", "_cdp_script"):
            if k not in names:
                # may be a module-level assignment
                assigned = any(
                    isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == k for t in n.targets)
                    for n in BODY
                )
                self.assertTrue(assigned, "missing top-level %s" % k)
        self.assertIsInstance(names["HarnessHandler"], ast.ClassDef)
        self.assertIsInstance(names["main"], ast.FunctionDef)
        self.assertIsInstance(names["_shared_path"], ast.FunctionDef)


if __name__ == "__main__":
    unittest.main()
