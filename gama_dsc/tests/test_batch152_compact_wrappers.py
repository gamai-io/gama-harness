"""Batch 152: static checks for compacted gama_harness.py (no import of the module)."""
import ast
import re
from collections import Counter
from pathlib import Path

SRC_PATH = Path(__file__).resolve().parents[2] / "gama_harness.py"
SRC = SRC_PATH.read_text(encoding="utf-8")
LINES = SRC.split("\n")
if LINES and LINES[-1] == "":
    LINES.pop()
TREE = ast.parse(SRC)

_IMPORT_CORE = re.compile(r"^from\s+(\S+)\s+import\s+(\w+)\s+as\s+(\w+_core)\s*$")
_DEF_ONE = re.compile(r"^def\s+(\w+)\(([^)]*)\):\s*return\s+(\w+_core)\((.*)\)\s*$")


def _string_interior_lines():
    """1-based line numbers inside multiline string constants (after first line)."""
    inner = set()
    for node in ast.walk(TREE):
        if isinstance(node, (ast.Constant, ast.JoinedStr)) and node.end_lineno > node.lineno:
            if isinstance(node, ast.Constant) and not isinstance(node.value, (str, bytes)):
                continue
            inner.update(range(node.lineno + 1, node.end_lineno + 1))
    return inner


def _pairs():
    out = []
    for i in range(len(LINES) - 1):
        m1 = _IMPORT_CORE.match(LINES[i])
        m2 = _DEF_ONE.match(LINES[i + 1])
        if m1 and m2 and m1.group(3) == m2.group(3):
            out.append((i + 1, m1, m2))
    return out


def test_compiles():
    compile(SRC, str(SRC_PATH), "exec")


def test_line_count():
    assert len(LINES) <= 7300


def test_no_blank_lines_outside_multiline_strings():
    inner = _string_interior_lines()
    bad = [n for n, line in enumerate(LINES, 1) if not line.strip() and n not in inner]
    assert not bad, "blank lines outside strings: %s" % bad[:20]


def test_compact_wrapper_pair_count():
    assert len(_pairs()) >= 1900


def test_gama_core_wrappers_exist():
    assert any(m1.group(1).startswith("gama_core") for _, m1, _m in _pairs())


def test_wrapper_forwarding_valid():
    bad = []
    for ln, m1, m2 in _pairs():
        mod = m1.group(1)
        params = [p.strip().split("=")[0].split(":")[0].strip().lstrip("*")
                  for p in m2.group(2).split(",") if p.strip()]
        args = [a.strip() for a in m2.group(4).split(",") if a.strip()]
        if mod.startswith("gama_core"):
            if not args or args[0] != "sys.modules[__name__]":
                bad.append((ln, "first-arg", mod))
                continue
            args = args[1:]
        for a in args:
            base = a.split("=")[-1].strip().lstrip("*")
            if base.isidentifier() and base not in params:
                bad.append((ln, "undeclared-arg", a))
    assert not bad, bad[:20]


def test_no_duplicate_toplevel_defs_beyond_llm_chat():
    cnt = Counter(n.name for n in TREE.body
                  if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)))
    dups = {k for k, v in cnt.items() if v > 1}
    assert dups <= {"llm_chat"}, dups
