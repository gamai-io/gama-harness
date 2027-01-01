"""Batch 150: static tests for gama_core.tools.tool_catalog (no gama_harness import)."""
import ast
import importlib
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CAT_PATH = os.path.join(ROOT, "gama_core", "tools", "tool_catalog.py")
HARNESS_PATH = os.path.join(ROOT, "gama_harness.py")


def _read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


CAT_SRC = _read(CAT_PATH)
CAT_TREE = ast.parse(CAT_SRC)
tc = importlib.import_module("gama_core.tools.tool_catalog")


def test_module_structure():
    assert ast.get_docstring(CAT_TREE)
    funcs = [n.name for n in CAT_TREE.body if isinstance(n, ast.FunctionDef)]
    assert funcs == ["_obj", "_s", "_arr"]
    targets = [t.id for n in CAT_TREE.body if isinstance(n, ast.Assign)
               for t in n.targets if isinstance(t, ast.Name)]
    assert "TOOLS" in targets


def test_helpers():
    assert tc._obj({"a": 1}) == {"type": "object", "properties": {"a": 1}, "required": []}
    assert tc._obj({}, ["a"])["required"] == ["a"]
    assert tc._s("x") == {"type": "string", "description": "x"}
    assert tc._arr("d") == {"type": "array", "description": "d", "items": {"type": "integer"}}
    assert tc._arr("d", "string")["items"] == {"type": "string"}


def test_tools_list_shape():
    assert isinstance(tc.TOOLS, list)
    assert len(tc.TOOLS) == 218
    for t in tc.TOOLS:
        assert t["type"] == "function"
        fn = t["function"]
        assert isinstance(fn["name"], str) and fn["name"]
        assert isinstance(fn["description"], str)
        assert fn["parameters"]["type"] == "object"
        assert isinstance(fn["parameters"]["properties"], dict)
        assert isinstance(fn["parameters"]["required"], list)


def test_representative_names():
    names = [t["function"]["name"] for t in tc.TOOLS]
    for n in ("memory_search", "pypi_stats", "shell", "fs_read"):
        assert n in names
    assert names[0] == "memory_search"
    assert names[1] == "pypi_stats"


def test_harness_import_block():
    src = _read(HARNESS_PATH)
    m = re.search(r"^from gama_core\.tools\.tool_catalog import (.+)$", src, re.M)
    assert m
    imported = {x.strip() for x in m.group(1).split(",")}
    assert {"TOOLS", "_obj", "_s", "_arr"} <= imported


def test_no_duplicate_definitions_in_harness():
    src = _read(HARNESS_PATH)
    for name in ("_obj", "_s", "_arr"):
        assert not re.search(r"^def %s\(" % name, src, re.M)
    assert not re.search(r"^TOOLS\s*=", src, re.M)
