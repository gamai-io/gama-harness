"""Batch 149: static literal constants extracted to gama_core.runtime.static_data."""
import ast
import importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "gama_core" / "runtime" / "static_data.py"
HARNESS = ROOT / "gama_harness.py"
MODULE = "gama_core.runtime.static_data"
EXPECTED_COUNT = 81


def _tree(path):
    return ast.parse(path.read_text(encoding="utf-8"))


def _assigns():
    return [n for n in _tree(STATIC).body if isinstance(n, ast.Assign)]


def _names():
    out = []
    for n in _assigns():
        assert len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
        out.append(n.targets[0].id)
    return out


def test_top_level_only_docstring_and_assigns():
    body = _tree(STATIC).body
    for i, n in enumerate(body):
        if i == 0 and isinstance(n, ast.Expr) and isinstance(getattr(n, "value", None), ast.Constant) \
                and isinstance(n.value.value, str):
            continue
        assert isinstance(n, ast.Assign), f"unexpected top-level node {type(n).__name__} at line {n.lineno}"


def test_values_are_pure_literals():
    for n in _assigns():
        for sub in ast.walk(n.value):
            assert not isinstance(sub, (ast.Call, ast.Name, ast.Attribute, ast.Lambda,
                                        ast.JoinedStr, ast.Subscript)), \
                f"non-literal in {n.targets[0].id} line {sub.lineno}"
        eval(compile(ast.Expression(n.value), "<literal>", "eval"), {"__builtins__": {}})


def test_export_count_and_no_duplicates():
    names = _names()
    assert len(names) == EXPECTED_COUNT
    assert len(set(names)) == len(names)


def test_harness_imports_all_names():
    names = set(_names())
    imported = []
    for n in _tree(HARNESS).body:
        if isinstance(n, ast.ImportFrom) and n.module == MODULE:
            imported.extend(a.name for a in n.names)
    assert len(imported) == len(set(imported))
    assert set(imported) == names


def test_harness_does_not_reassign_names():
    names = set(_names())
    for n in _tree(HARNESS).body:
        if isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    assert t.id not in names, f"{t.id} still assigned in harness line {n.lineno}"


def test_representative_values():
    m = importlib.import_module(MODULE)
    assert isinstance(m._NT3_CODE_HEADER, str) and m._NT3_CODE_HEADER.strip()
    assert isinstance(m._PROVIDER_PRESETS, list) and m._PROVIDER_PRESETS
    assert isinstance(m.PRODUCT_SYSTEM_PROMPT, str) and m.PRODUCT_SYSTEM_PROMPT.strip()
    assert isinstance(m._FASTPATH_CORE, set) and m._FASTPATH_CORE
    assert isinstance(m._CAPITALS, dict) and m._CAPITALS
    assert isinstance(m.CONTEXT_LIMITS, dict) and m.CONTEXT_LIMITS


def test_all_names_accessible_on_module():
    m = importlib.import_module(MODULE)
    for name in _names():
        assert hasattr(m, name)
