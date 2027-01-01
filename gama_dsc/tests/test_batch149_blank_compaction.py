"""Batch 149: static/AST checks for blank-line compaction of gama_harness.py."""
import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARNESS = ROOT / "gama_harness.py"
STATIC = ROOT / "gama_core" / "runtime" / "static_data.py"

_SRC = HARNESS.read_text(encoding="utf-8")
_LINES = _SRC.split("\n")


def _multiline_str_spans(tree):
    spans = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.end_lineno > n.lineno:
            spans.append((n.lineno, n.end_lineno))
    return spans


def test_no_blank_runs_outside_multiline_strings():
    tree = ast.parse(_SRC)
    inside = set()
    for a, b in _multiline_str_spans(tree):
        inside.update(range(a, b + 1))
    run, bad = 0, []
    for i, line in enumerate(_LINES, 1):
        if not line.strip() and i not in inside:
            run += 1
            if run >= 2:
                bad.append(i)
        else:
            run = 0
    assert not bad, "blank runs of 2+ at lines %s" % bad[:10]


def test_multiline_string_constants_preserved():
    tree = ast.parse(STATIC.read_text(encoding="utf-8"))
    consts = {}
    for n in tree.body:
        if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    consts[t.id] = n.value.value
    assert "_NT3_CODE_HEADER" in consts
    h = consts["_NT3_CODE_HEADER"]
    assert h.startswith("# NATIVE_TOOLS_3_V1 code_mode runner")
    assert "def call_tool(name, args=None):" in h and "def gama_api(" in h
    # blank lines inside the string must not have been stripped
    assert "\n\n\ndef call_tool" in h
    assert "\n\n\ndef gama_api" in h
    assert "    " in h and h.count("\n") > 20
    assert [k for k, v in consts.items() if "\n" in v]


def test_static_data_constants_moved():
    tree = ast.parse(STATIC.read_text(encoding="utf-8"))
    names = set()
    for n in tree.body:
        if isinstance(n, ast.Assign):
            names.update(t.id for t in n.targets if isinstance(t, ast.Name))
    assert len(names) >= 81
    hs = ast.parse(_SRC)
    local = {t.id for n in hs.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
    assert "_NT3_CODE_HEADER" not in local


def test_anchors_exist():
    tree = ast.parse(_SRC)
    funcs = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    classes = {n.name for n in tree.body if isinstance(n, ast.ClassDef)}
    for f in ("_shared_path", "_probe_local_cdp", "_cdp_script", "main"):
        assert f in funcs, f
    assert "HarnessHandler" in classes


def test_wrapper_blocks_compact():
    imp = re.compile(r"^from gama_core\.\S+ import (\w+) as (\w+)_core\s*$")
    found = 0
    for i, line in enumerate(_LINES[:-2]):
        if not imp.match(line):
            continue
        if _LINES[i + 1].startswith("def ") and _LINES[i + 2].startswith("    return "):
            found += 1
            assert "_core" in _LINES[i + 2]
    assert found > 100, found


def test_compiles_and_line_count():
    compile(_SRC, str(HARNESS), "exec")
    assert len(_LINES) - (1 if _SRC.endswith("\n") else 0) <= 12800
