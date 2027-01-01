"""Batch 154 contracts for the four wiring-block modules.

These tests deliberately use tiny harness namespaces so the extracted wiring
functions can be exercised without importing the daemon or touching services.
"""

import ast
import builtins
import json
import os
import subprocess
import sys
import types
from importlib import import_module
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
MODULES = (
    "gama_core.tools.tool_catalog_late",
    "gama_core.security.fs_policy_defaults",
    "gama_core.runtime.optional_modules",
    "gama_core.security.sandbox_masks",
)


def _module(name):
    return import_module(name)


def _h(**values):
    return types.SimpleNamespace(**values)


def _tool(name):
    return {"type": "function", "function": {"name": name}}


def test_wiring_modules_export_the_six_batch_functions():
    expected = {
        MODULES[0]: ("apply_tool_defaults", "apply_handler_and_native_first", "apply_late_tool_definitions"),
        MODULES[1]: ("init_fs_policy",),
        MODULES[2]: ("load_optional_modules",),
        MODULES[3]: ("init_sandbox_masks",),
    }
    for module_name, names in expected.items():
        module = _module(module_name)
        assert all(callable(getattr(module, name, None)) for name in names)


def test_tool_defaults_mutate_timeout_ttl_and_alias_maps():
    module = _module(MODULES[0])
    h = _h(_TOOL_TMO={}, _TOOL_TTL={}, _ALIAS_TOOLS={})

    module.apply_tool_defaults(h)

    assert h._TOOL_TMO["process"] == 130
    assert h._TOOL_TMO["sandbox_shell"] == 600
    assert h._TOOL_TTL["rss_news"] == 300
    assert h._TOOL_TTL["sql_schema"] == 120
    assert h._ALIAS_TOOLS["super_sh"] == "shell"
    assert h._ALIAS_TOOLS["read_file"] == "fs_read"
    assert h._ALIAS_TOOLS["execute_command"] == "run"


def test_handler_native_first_adds_ids_and_opencode_tool():
    module = _module(MODULES[0])
    h = _h(_HANDLER_NAMES=set(), _NATIVE_FIRST=set(), TOOLS=[])

    module.apply_handler_and_native_first(h)

    assert {"process", "review_run", "usage_stats", "opencode_cli"} <= h._HANDLER_NAMES
    assert {"process", "review_run", "usage_stats", "decision_status"} <= h._NATIVE_FIRST
    assert [item["function"]["name"] for item in h.TOOLS].count("opencode_cli") == 1


def test_late_definitions_append_tools_but_do_not_duplicate_decisions():
    module = _module(MODULES[0])
    h = _h(
        TOOLS=[_tool("existing"), _tool("decision_route")],
        _HANDLER_NAMES=set(),
        _NATIVE_FIRST=set(),
        _obj=lambda value: value,
        _s=lambda value: {"type": "string", "description": value},
        _arr=lambda value: {"type": "array", "items": value},
    )

    module.apply_late_tool_definitions(h)

    names = [item["function"]["name"] for item in h.TOOLS]
    assert {"action_tier", "cascade_pick", "decision_assess_risk", "decision_status"} <= set(names)
    assert {"changes", "read_range"} <= set(names)
    assert names.count("decision_route") == 1
    assert names.count("action_tier") <= 1
    assert names.count("cascade_pick") <= 1
    assert names.count("decision_assess_risk") <= 1
    assert names.count("decision_status") <= 1


def test_fs_policy_defaults_uses_env_and_resolves_denials(tmp_path, monkeypatch):
    module = _module(MODULES[1])
    workdir = tmp_path / "work"
    data_dir = tmp_path / "data"
    extra = tmp_path / "extra"
    workdir.mkdir()
    data_dir.mkdir()
    extra.mkdir()
    monkeypatch.setenv("GAMA_FS_EXTRA_ROOTS", str(extra) + os.pathsep + str(extra))
    h = _h(
        os=os,
        WORKDIR=str(workdir),
        DATA_DIR=str(data_dir),
        _NT_ROOTS=(str(tmp_path / "native"),),
        _BENCH_BASE=str(tmp_path / "bench"),
        _GAMA_AGENTS_DIR=str(tmp_path / "agents"),
        _state_dir=lambda: str(tmp_path / "state"),
    )

    module.init_fs_policy(h)

    assert str(workdir) in h._FS_ROOTS
    assert str(data_dir) in h._FS_ROOTS
    assert str(extra) in h._FS_ROOTS
    assert any("harness.json" in item for item in h._FS_DENY_ABS)
    assert any(".ssh" in item for item in h._FS_DENY_ABS)
    assert h._FS_DENY_ABS_EXP
    assert all(os.path.isabs(item) for item in h._FS_DENY_ABS_EXP)
    assert os.path.realpath(str(workdir / "harness.json")) in h._FS_DENY_ABS_EXP


def test_optional_modules_swallow_import_failures_and_set_context_attrs(monkeypatch):
    module = _module(MODULES[2])
    logs = []
    h = _h(_external_profile=lambda: False, log=lambda *args, **kwargs: logs.append(args))
    original_import = builtins.__import__

    def unavailable_optional(name, *args, **kwargs):
        if name.startswith("gama_"):
            raise ImportError("blocked optional module")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", unavailable_optional)
    module.load_optional_modules(h)

    for name in ("_CTX", "_CRITIC", "_AUTOCAP", "_TRAG", "_REGISTRY", "_GMEM", "_GVERIFY", "_GOV", "_GPERC", "_GSUB", "_SELFHEAL", "_GI", "_GHCF", "_GCONS"):
        assert hasattr(h, name)
        assert getattr(h, name) is None
    assert any("MODULES_V1" in str(arg) for call in logs for arg in call)


def test_sandbox_masks_respect_env_and_include_key_file(tmp_path, monkeypatch):
    module = _module(MODULES[3])
    monkeypatch.setenv("GAMA_SANDBOX_CWD_ROOTS", str(tmp_path / "cwd") + ":workspace/out")
    key_file = str(tmp_path / "keys.env")
    h = _h(os=os, _gamacode_keys_FILE=key_file)

    module.init_sandbox_masks(h)

    assert h._SANDBOX_CWD_ROOTS == (str(tmp_path / "cwd"), "workspace/out")
    assert key_file in h._SANDBOX_MASK_FILES
    assert "workspace/.ssh" not in h._SANDBOX_MASK_FILES
    assert "~/.ssh" in h._SANDBOX_MASK_DIRS
    assert "workspace/_changes" in h._SANDBOX_MASK_DIRS


def test_wiring_modules_do_not_top_level_import_gama_harness():
    for module_name in MODULES:
        source_path = ROOT.joinpath(*module_name.split(".")).with_suffix(".py")
        tree = ast.parse(source_path.read_text(encoding="utf-8"), filename=str(source_path))
        for node in tree.body:
            if isinstance(node, ast.Import):
                assert all(alias.name != "gama_harness" for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                assert node.module != "gama_harness"


def test_real_harness_subprocess_wires_batch154(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    code = """
import json
import gama_harness as h
print(json.dumps({
    "tool_defaults": all(x in h._TOOL_TMO for x in ("process", "sandbox_shell")),
    "aliases": h._ALIAS_TOOLS.get("read_file") == "fs_read",
    "handler": "opencode_cli" in h._HANDLER_NAMES,
    "native_first": "process" in h._NATIVE_FIRST,
    "late_tools": any(t.get("function", {}).get("name") == "opencode_cli" for t in h.TOOLS),
    "fs_roots": all(x in h._FS_ROOTS for x in (h.WORKDIR, h.DATA_DIR)),
    "fs_denials": bool(h._FS_DENY_ABS_EXP) and all(__import__("os").path.isabs(x) for x in h._FS_DENY_ABS_EXP),
    "optional_ctx_attr": hasattr(h, "_CTX"),
    "sandbox_key": h._gamacode_keys_FILE in h._SANDBOX_MASK_FILES,
}))
"""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GAMA_")}
    env.update({"GAMA_DATA_DIR": str(data_dir), "GAMA_LSP_WARMUP": "0"})
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=env,
        capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr[-3000:]
    lines = [line for line in result.stdout.splitlines() if line.strip().startswith("{")]
    assert lines, result.stdout[-3000:]
    assert all(json.loads(lines[-1]).values())
