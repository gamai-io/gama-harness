"""Batch 155 contracts for MCP bridge and public-profile runtime wiring."""

import ast
import json
import os
import subprocess
import sys
import types
from importlib import import_module
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
MCP_MODULE = "gama_core.runtime.mcp_bridge_wiring"
PUBLIC_MODULE = "gama_core.runtime.public_profile_overrides"


def _h(**values):
    return types.SimpleNamespace(**values)


def _module_or_skip(name):
    try:
        return import_module(name)
    except ModuleNotFoundError as exc:
        if exc.name == name:
            pytest.skip(f"extracted Batch 155 module is not present: {name}")
        raise


def test_mcp_init_success_binds_live_harness_callbacks(monkeypatch):
    module = _module_or_skip(MCP_MODULE)
    seen = {}

    def configure(**kwargs):
        seen.update(kwargs)

    monkeypatch.setitem(sys.modules, "gama_mcp_bridge", types.SimpleNamespace(configure=configure))
    logs = []
    h = _h(
        exec_tool=lambda *args, **kwargs: ("old-exec", args, kwargs),
        mcp_call=lambda *args, **kwargs: ("old-call", args, kwargs),
        MCP_NAMES={"old-mcp"},
        TOOLS=[{"function": {"name": "old-native"}}],
        _NATIVE_FIRST={"old-first"},
        _mcp_mgr=lambda: "old-manager",
        MCP_URL="old-url",
        log=lambda *args, **kwargs: logs.append((args, kwargs)),
    )

    module.init_mcp_bridge(h)

    assert h._mcp_bridge is sys.modules["gama_mcp_bridge"]
    assert seen["mcp_call"] is h.mcp_call
    assert seen["mcp_url"] == "old-url"
    assert seen["exec_tool"]("x")[0] == "old-exec"
    assert seen["mcp_names"]() == {"old-mcp"}
    assert seen["native_names"]() == {"old-native"}
    assert seen["native_first"]() == {"old-first"}
    assert seen["mcp_mgr"]() == "old-manager"

    h.exec_tool = lambda *args, **kwargs: ("new-exec", args, kwargs)
    h.mcp_call = lambda *args, **kwargs: ("new-call", args, kwargs)
    h.MCP_NAMES.add("new-mcp")
    h.TOOLS.append({"function": {"name": "new-native"}})
    h._NATIVE_FIRST.add("new-first")
    h._mcp_mgr = lambda: "new-manager"
    assert seen["exec_tool"]("x")[0] == "new-exec"
    assert seen["mcp_names"]() == {"old-mcp", "new-mcp"}
    assert seen["native_names"]() == {"old-native", "new-native"}
    assert seen["native_first"]() == {"old-first", "new-first"}
    assert seen["mcp_mgr"]() == "new-manager"
    assert any("aktivan" in str(args) for args, _ in logs)


def test_mcp_init_failure_sets_bridge_none_and_logs(monkeypatch):
    module = _module_or_skip(MCP_MODULE)
    logs = []
    h = _h(log=lambda *args, **kwargs: logs.append((args, kwargs)))
    monkeypatch.setitem(sys.modules, "gama_mcp_bridge", types.SimpleNamespace(
        configure=lambda **kwargs: (_ for _ in ()).throw(RuntimeError("boom")),
    ))

    module.init_mcp_bridge(h)

    assert h._mcp_bridge is None
    assert any("mcp_bridge_V1 greska" in str(args) for args, _ in logs)


def test_mcp_rebind_is_live_and_schemas_are_idempotent(monkeypatch):
    module = _module_or_skip(MCP_MODULE)
    calls = []
    bridge = types.SimpleNamespace(configure=lambda **kwargs: calls.append(kwargs))
    hooks = {"type": "function", "function": {"name": "hooks_admin"}}
    h = _h(
        _mcp_bridge=bridge,
        exec_tool=lambda *a, **k: "exec-1",
        mcp_call=lambda *a, **k: "call-1",
        MCP_NAMES={"mcp-1"},
        TOOLS=[hooks],
        _NATIVE_FIRST={"native-1"},
        _mcp_mgr=lambda: "mgr-1",
        MCP_URL="url-1",
        log=lambda *a, **k: None,
        _obj=lambda value, required=None, **kwargs: {"type": "object", "value": value, "required": required, **kwargs},
        _s=lambda value: {"type": "string", "description": value},
        _HANDLER_NAMES=set(),
    )

    module.rebind_mcp_bridge_and_admin_schemas(h)
    module.rebind_mcp_bridge_and_admin_schemas(h)

    assert len(calls) == 2
    assert calls[-1]["exec_tool"]() == "exec-1"
    assert calls[-1]["mcp_call"]() == "call-1"
    names = [item["function"]["name"] for item in h.TOOLS]
    assert names.count("hooks_admin") == 1
    assert names.count("self_admin") == 1
    assert "self_admin" in h._HANDLER_NAMES

    h.exec_tool = lambda *a, **k: "exec-2"
    h.MCP_NAMES.add("mcp-2")
    module.rebind_mcp_bridge_and_admin_schemas(h)
    assert calls[-1]["exec_tool"]() == "exec-2"


def test_public_overrides_are_opt_in_and_preserve_pub_none_identity():
    module = _module_or_skip(PUBLIC_MODULE)
    names_none = (
        "self_answer", "_ms_recall_answer", "_global_fact_match", "_plan_guard_answer",
        "_fast_winop", "_unknown_host_guard", "eval_intent_guard", "fastpath_unified",
        "_route_v2", "_structured_shortcircuit", "try_eval_guard_v2", "_hc_news_answer",
        "_ref_session_value", "_ref_global_newest", "_logic_verify", "_logic_solve",
        "math_answer", "try_fast_context_calc", "try_fast_prose", "try_fast_multi_agent",
        "_sid_fact_add", "_global_fact_add", "remember_scoped",
    )
    names_false = ("_logic_need_check", "_contract_guard")
    names_list = ("_sid_fact_get",)
    names_empty = ("_brain_recall", "_fresh_mem_grep")
    names = names_none + names_false + names_list + names_empty
    original = {name: (lambda *a, **k: "original") for name in names}
    original["not_callable"] = 42
    h = _h(**original, _external_profile=lambda: True)

    module.apply_public_overrides(h)

    assert h._pub_none.__name__ == "_pub_none"
    assert h.self_answer is h._pub_none
    assert h._sid_fact_add is h._pub_none
    assert all(getattr(h, name)() is None for name in names_none)
    assert all(getattr(h, name)() is False for name in names_false)
    assert h._sid_fact_get() == []
    assert all(getattr(h, name)() == "" for name in names_empty)
    assert h.not_callable == 42


def test_public_overrides_do_not_happen_until_called():
    module = _module_or_skip(PUBLIC_MODULE)
    original = lambda: "original"
    h = _h(self_answer=original, _external_profile=lambda: True)
    assert h.self_answer is original
    module.apply_public_overrides(h)
    assert h.self_answer is h._pub_none


def test_batch155_modules_have_no_top_level_gama_harness_import():
    checked = 0
    for name in (MCP_MODULE, PUBLIC_MODULE):
        path = ROOT.joinpath(*name.split(".")).with_suffix(".py")
        if not path.exists():
            continue
        checked += 1
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in tree.body:
            if isinstance(node, ast.Import):
                assert all(alias.name != "gama_harness" for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                assert node.module != "gama_harness"
    if checked != 2:
        pytest.skip("extracted Batch 155 modules are not present")


def test_real_harness_subprocess_wires_batch155(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    code = """
import json
import gama_harness as h
names = [t.get("function", {}).get("name") for t in h.TOOLS]
print(json.dumps({
    "hooks_admin": names.count("hooks_admin") == 1,
    "self_admin": names.count("self_admin") == 1 and "self_admin" in h._HANDLER_NAMES,
    "system_prompt": bool(h.SYSTEM_PROMPT),
    "code_prompt": bool(h.CODE_PROFILE_PROMPT),
    "general_prompt": bool(h.GENERAL_PROFILE_PROMPT),
}))
"""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GAMA_")}
    env.update({"GAMA_DATA_DIR": str(data_dir), "GAMA_LSP_WARMUP": "0"})
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=env,
        capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr[-3000:]
    lines = [line for line in result.stdout.splitlines() if line.strip().startswith("{")]
    assert lines, result.stdout[-3000:]
    assert all(json.loads(lines[-1]).values())
