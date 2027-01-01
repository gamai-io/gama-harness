"""Batch 150: static checks for gama_core.runtime.static_patterns extraction."""
import ast
import re
from pathlib import Path

import pytest

import gama_core.runtime.static_patterns as sp

ROOT = Path(__file__).resolve().parents[2]
SP_PATH = ROOT / "gama_core" / "runtime" / "static_patterns.py"
HARNESS_PATH = ROOT / "gama_harness.py"
EXPECTED = 91

_sp_tree = ast.parse(SP_PATH.read_text(encoding="utf-8"))
_harness_tree = ast.parse(HARNESS_PATH.read_text(encoding="utf-8"))


def _assign_names(tree):
    names = []
    for n in tree.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            names.append(n.targets[0].id)
    return names


def _harness_imported():
    names = []
    for n in _harness_tree.body:
        if isinstance(n, ast.ImportFrom) and n.module == "gama_core.runtime.static_patterns":
            names.extend(a.name for a in n.names)
    return names


def test_top_level_structure():
    body = _sp_tree.body
    assert isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
    assert isinstance(body[0].value.value, str)
    imp = body[1]
    assert isinstance(imp, ast.Import)
    assert [(a.name, a.asname) for a in imp.names] == [("re", "_re")]
    rest = body[2:]
    assert len(rest) == EXPECTED
    assert all(isinstance(n, ast.Assign) for n in rest)
    assert all(len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) for n in rest)


def test_unique_names():
    names = _assign_names(_sp_tree)
    assert len(names) == EXPECTED
    assert len(set(names)) == EXPECTED


def test_rhs_only_re_and_literals():
    for n in _sp_tree.body[2:]:
        for sub in ast.walk(n.value):
            if isinstance(sub, ast.Name):
                assert sub.id == "_re", (n.targets[0].id, sub.id)


def test_values_are_patterns_or_literals():
    for name in _assign_names(_sp_tree):
        v = getattr(sp, name)
        if isinstance(v, re.Pattern):
            continue
        assert isinstance(v, (str, bytes, int, float, bool, tuple, list, set, frozenset, dict)), name
        if isinstance(v, dict):
            items = list(v.keys()) + list(v.values())
        elif isinstance(v, (tuple, list, set, frozenset)):
            items = list(v)
        else:
            items = []
        for i in items:
            assert isinstance(i, (re.Pattern, str, bytes, int, float, bool, tuple, list, set, frozenset, dict, type(None))), name


def test_has_compiled_patterns():
    pats = [n for n in _assign_names(_sp_tree) if isinstance(getattr(sp, n), re.Pattern)]
    assert len(pats) >= 40


@pytest.mark.parametrize("name", ["_ENV_LEAK_RE", "_SESS_DENY_RE"])
def test_representative_patterns(name):
    assert isinstance(getattr(sp, name), re.Pattern)


def test_sister_kind_re_shape():
    v = sp._SISTER_KIND_RE
    assert isinstance(v, (list, tuple)) and v
    assert all(isinstance(x, tuple) and len(x) == 2 and isinstance(x[0], str)
               and isinstance(x[1], re.Pattern) for x in v)


def test_env_leak_behaviour():
    assert sp._ENV_LEAK_RE.search("printenv")
    assert sp._ENV_LEAK_RE.search("ls; whoami")
    assert not sp._ENV_LEAK_RE.search("echo hello")


def test_redact_patterns_shape():
    rp = sp._REDACT_PATTERNS
    assert isinstance(rp, (list, tuple)) and len(rp) >= 3
    assert all(isinstance(p, re.Pattern) for p in rp)
    assert any(p.search("Bearer abcdefghijklmnop1234") for p in rp)
    assert any(p.search("sk-" + "a" * 20) for p in rp)


def test_harness_imports_all_names():
    sp_names = set(_assign_names(_sp_tree))
    imported = _harness_imported()
    assert len(imported) == len(set(imported)), "duplicate imports"
    assert set(imported) == sp_names
    assert len(imported) == EXPECTED


def test_no_assignments_remain_in_harness():
    local = set(_assign_names(_harness_tree))
    for n in _harness_tree.body:
        if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
            local.add(n.target.id)
    assert not (local & set(_assign_names(_sp_tree)))
