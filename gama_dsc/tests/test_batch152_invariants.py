"""Batch 152 static invariants for gama_harness.py (no import of the monolith)."""
import ast
import io
import re
import tokenize
from pathlib import Path

SRC_PATH = Path(__file__).resolve().parents[2] / "gama_harness.py"
SRC = SRC_PATH.read_text(encoding="utf-8")
TREE = ast.parse(SRC)
TOP = {n.name: n for n in TREE.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}


def test_compiles():
    compile(SRC, str(SRC_PATH), "exec")


def test_top_level_anchors():
    for name in ("HarnessHandler", "main", "_shared_path", "_probe_local_cdp", "_cdp_script"):
        assert name in TOP, name


def test_handler_methods_and_wrappers():
    cls = TOP["HarnessHandler"]
    assert isinstance(cls, ast.ClassDef)
    methods = {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}
    for m in ("handle", "_auth_ok", "_read_body", "do_GET", "do_POST"):
        assert m in methods, m
        seg = ast.get_source_segment(SRC, methods[m])
        assert f"{m}_core(sys.modules[__name__]" in seg, m
        assert re.search(
            rf"^from gama_core\.web\.handler_methods import {m} as {m}_core$", SRC, re.M), m


def test_import_blocks():
    assert "from gama_core.tools.tool_catalog import TOOLS" in SRC
    assert re.search(r"^from gama_core\.runtime\.static_data import \(", SRC, re.M)
    assert re.search(r"^from gama_core\.runtime\.static_patterns import \(", SRC, re.M)


def test_source_markers():
    assert "def try_fast_pct(text): return try_fast_pct_core(sys.modules[__name__], text)" in SRC
    assert re.search(r"return \w+_core\(sys\.modules\[__name__\], text\)", SRC)
    assert len(re.findall(r"^def \w+\(text\): return \w+_core\(sys\.modules\[__name__\], text\)$",
                          SRC, re.M)) > 100


def _string_lines():
    inside = set()
    for tok in tokenize.generate_tokens(io.StringIO(SRC).readline):
        if tok.type == tokenize.STRING and tok.end[0] > tok.start[0]:
            inside.update(range(tok.start[0], tok.end[0] + 1))
    return inside


def test_no_blank_line_runs_outside_strings():
    inside = _string_lines()
    run = 0
    bad = []
    for i, ln in enumerate(SRC.split("\n"), 1):
        if not ln.strip() and i not in inside:
            run += 1
            if run >= 2:
                bad.append(i)
        else:
            run = 0
    assert not bad, bad[:10]
