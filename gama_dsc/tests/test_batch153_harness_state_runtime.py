"""Batch 153 checks for the extracted harness runtime state module."""

import ast
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]
HARNESS = ROOT / "gama_harness.py"
STATE = ROOT / "gama_core" / "runtime" / "harness_state.py"
H_SRC = HARNESS.read_text(encoding="utf-8")
S_SRC = STATE.read_text(encoding="utf-8")
H_TREE = ast.parse(H_SRC, filename=str(HARNESS))
S_TREE = ast.parse(S_SRC, filename=str(STATE))


def _all_names():
    node = next(
        n for n in S_TREE.body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "__all__" for t in n.targets)
    )
    return [elt.value for elt in node.value.elts]


@pytest.fixture(scope="session")
def runtime_snapshot(tmp_path_factory):
    data_dir = tmp_path_factory.mktemp("gama-data")
    code = """
import json
import gama_harness as h
import gama_core.runtime.harness_state as s

names = list(s.__all__)
print(json.dumps({
    "all_count": len(names),
    "missing": [n for n in names if not hasattr(h, n)],
    "not_identical": [n for n in names if getattr(h, n) is not getattr(s, n)],
    "mutable_equal": all(
        getattr(h, n) == getattr(s, n)
        for n in names
        if isinstance(getattr(s, n), (dict, list, set))
    ),
    "re_is": h.re is s.re,
    "handler_callable": callable(h.HarnessHandler.handle),
    "cdp_script": callable(h._cdp_script),
    "usage_dict": isinstance(h._USAGE, dict),
    "usage_lock": all(hasattr(h._USAGE_LOCK, x) for x in ("acquire", "release")),
    "tools_nonempty": len(h.TOOLS) > 0,
    "super_sh": h._ALIAS_TOOLS.get("super_sh"),
}))
"""
    env = os.environ.copy()
    env.update({"GAMA_DATA_DIR": str(data_dir), "GAMA_LSP_WARMUP": "0"})
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=True,
    )
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    assert lines, result.stderr
    return json.loads(lines[-1])


def test_harness_and_state_compile():
    compile(H_SRC, str(HARNESS), "exec")
    compile(S_SRC, str(STATE), "exec")


def test_runtime_exports_and_smoke(runtime_snapshot):
    assert runtime_snapshot["all_count"] == 805
    assert runtime_snapshot["missing"] == []
    assert runtime_snapshot["not_identical"] == []
    assert runtime_snapshot["mutable_equal"] is True
    assert runtime_snapshot["re_is"] is True
    assert runtime_snapshot["handler_callable"] is True
    assert runtime_snapshot["cdp_script"] is True
    assert runtime_snapshot["usage_dict"] is True
    assert runtime_snapshot["usage_lock"] is True
    assert runtime_snapshot["tools_nonempty"] is True
    assert runtime_snapshot["super_sh"] == "shell"


def test_state_names_are_not_overwritten_after_star_import():
    state_line = next(
        n.lineno for n in H_TREE.body
        if isinstance(n, ast.ImportFrom)
        and n.module == "gama_core.runtime.harness_state"
    )
    state_names = set(_all_names())
    overwritten = []
    for node in H_TREE.body:
        if node.lineno <= state_line:
            continue
        targets = []
        if isinstance(node, ast.Assign):
            targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            targets = [node.target.id]
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            targets = [node.name]
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                targets.append(alias.asname or alias.name.split(".")[0])
        overwritten.extend(name for name in targets if name in state_names and name != "re")
    assert overwritten == []


def test_bootstrap_order_and_no_early_environment_access():
    early = H_SRC.index("_GAMACODE_EARLY_BASE =")
    state_import = H_SRC.index("from gama_core.runtime.harness_state import *")
    assert state_import > early

    early_line = next(
        n.lineno for n in H_TREE.body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "_GAMACODE_EARLY_BASE" for t in n.targets)
    )
    for node in ast.walk(H_TREE):
        if not isinstance(node, ast.Call) or node.lineno >= early_line:
            continue
        text = ast.get_source_segment(H_SRC, node) or ""
        assert "os.environ" not in text and "environ[" not in text

    assert "__file__" not in S_SRC


def test_state_assignments_are_unique_and_static():
    assignments = [n for n in S_TREE.body if isinstance(n, ast.Assign)]
    names = []
    for node in assignments:
        targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
        assert len(targets) == 1, ast.dump(node)
        names.append(targets[0])
    assert len(names) == len(set(names))
    assert set(names) - {"__all__", "re"} == set(_all_names()) - {"re"}
    assert not any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) for n in S_TREE.body)
    assert not any(isinstance(n, ast.Lambda) for n in ast.walk(S_TREE))

    allowed_stdlib = {"json", "os", "threading", "time", "re"}
    for node in S_TREE.body:
        if isinstance(node, ast.Import):
            assert all(alias.name in allowed_stdlib for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.module in {
                "gama_core.runtime.static_data",
                "gama_core.runtime.static_patterns",
            }
