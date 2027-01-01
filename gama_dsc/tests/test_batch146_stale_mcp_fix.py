"""Batch 146: regression tests for stale MCP snapshot bugs.

Each function must read h.MCP_NAMES / h.MCP_TOOLS live, after a callee
(load_mcp_tools()/all_tools()) has reassigned the harness attribute.
Fakes only; no network/DB/server startup.
"""
import ast
import json
import os
import sys
import threading
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_core.tools.external_defs import _external_defs
from gama_core.tools.known_tool_names import _known_tool_names
from gama_core.tools.ext_defs_refresh import _ext_defs_refresh


def _ns(**kw):
    return types.SimpleNamespace(**kw)


# ---------- external_defs ----------
class _MM:
    servers = {"x": 1}

    def defs(self):
        return [{"function": {"name": "stale_tool"}}, {"function": {"name": "fresh_tool"}}]


def _ext_h(tmp_path, names):
    h = _ns(MCP_NAMES=names, TOOLS=[], WORKDIR=str(tmp_path), _EXT_DEFS_CACHE=None,
            json=json, os=os, threading=threading, time=time)
    h._ext_defs_refresh = lambda: None
    h._external_profile = lambda: False
    h._mcp_mgr = lambda: _MM()
    return h


def test_external_defs_sees_reassigned_mcp_names(tmp_path):
    h = _ext_h(tmp_path, {"stale_tool"})
    h.load_mcp_tools = lambda: setattr(h, "MCP_NAMES", {"stale_tool", "fresh_tool"})
    assert _external_defs(h) == []  # both names are in the *updated* set


def test_external_defs_excludes_only_updated_names(tmp_path):
    h = _ext_h(tmp_path, set())
    h.load_mcp_tools = lambda: setattr(h, "MCP_NAMES", {"stale_tool"})
    out = _external_defs(h)
    assert [d["function"]["name"] for d in out] == ["fresh_tool"]


# ---------- ext_defs_refresh ----------
def test_ext_defs_refresh_sees_mcp_names_reassigned_during_wait(tmp_path):
    names = {"tool%d" % i for i in range(51)}
    defs = [{"function": {"name": n}} for n in sorted(names)]
    class MM:
        def defs(self):
            h.MCP_NAMES = set(names)
            return defs
    h = _ns(MCP_NAMES=set(), TOOLS=[], WORKDIR=str(tmp_path), _EXT_DEFS_CACHE=None,
            json=json, os=os, time=time, _mcp_mgr=lambda: MM())
    _ext_defs_refresh(h)
    assert h._EXT_DEFS_CACHE is None
    assert not (tmp_path / "_ext_defs_cache.json").exists()


# ---------- known_tool_names ----------
def test_known_tool_names_sees_tools_reassigned_by_all_tools():
    h = _ns(MCP_TOOLS=[{"name": "old"}], _HANDLER_NAMES=set(),
            _KNOWN_TOOLS={"ts": 0, "names": None}, time=time)
    h._ext_names = lambda: set()

    def all_tools():
        h.MCP_TOOLS = [{"name": "new_mcp"}]
        return []
    h.all_tools = all_tools
    names = _known_tool_names(h)
    assert "new_mcp" in names and "old" not in names


# ---------- main._warm (nested) ----------
def _load_warm(h_ns, logs):
    src = (ROOT / "gama_core/runtime/main.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    main_fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")
    warm = next(n for n in ast.walk(main_fn) if isinstance(n, ast.FunctionDef) and n.name == "_warm")
    mod = ast.Module(body=[warm], type_ignores=[])
    noop_thread = _ns(Thread=lambda **k: _ns(start=lambda: None))
    g = {
        "h": h_ns, "os": os, "log": lambda m, lvl="info": logs.append(m),
        "_threading": noop_thread, "threading": noop_thread,
        "_lsp_warm": lambda: None,
        "_external_defs": lambda: [],
        "_external_profile": lambda: False,
        "all_tools": lambda: [1, 2, 3],
        "load_mcp_tools": h_ns.load_mcp_tools,
        "_REGISTRY": None, "SM": None,
    }
    exec(compile(ast.fix_missing_locations(mod), "main_warm", "exec"), g)
    return g["_warm"]


def test_main_warm_logs_live_mcp_tools_after_load():
    h = _ns(MCP_TOOLS=[])
    h.load_mcp_tools = lambda: setattr(h, "MCP_TOOLS", [{"name": "a"}, {"name": "b"}])
    logs = []
    _load_warm(h, logs)()
    assert any("nasih=2" in m for m in logs), logs


# ---------- run_agent_core / lg_dispatch (huge; AST-level) ----------
def _mcp_refs(path):
    tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    parents = {}
    for p in ast.walk(tree):
        for c in ast.iter_child_nodes(p):
            parents[c] = p
    bare, attr_ok, snap = [], 0, []
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and n.id == "MCP_NAMES":
            bare.append(n.lineno)
        if isinstance(n, ast.Attribute) and n.attr == "MCP_NAMES":
            if isinstance(n.value, ast.Name) and n.value.id == "_h_ctx":
                attr_ok += 1
            p = parents.get(n)
            if isinstance(p, ast.Assign) and p.value is n:
                snap.append(n.lineno)
    return bare, attr_ok, snap


def test_run_agent_core_reads_mcp_names_live():
    bare, ok, snap = _mcp_refs("gama_core/agent/run_agent_core.py")
    assert bare == [] and snap == [] and ok >= 1


def test_lg_dispatch_reads_mcp_names_live():
    bare, ok, snap = _mcp_refs("gama_core/llm/lg_dispatch.py")
    assert bare == [] and snap == [] and ok >= 4
