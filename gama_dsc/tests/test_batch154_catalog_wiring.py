"""Batch 154: catalog / fs policy / optional modules / sandbox masks extraction checks."""
import ast
import json
import os
import py_compile
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS = ROOT / "gama_harness.py"
NEW = {
    "catalog": ROOT / "gama_core" / "tools" / "tool_catalog_late.py",
    "fs": ROOT / "gama_core" / "security" / "fs_policy_defaults.py",
    "opt": ROOT / "gama_core" / "runtime" / "optional_modules.py",
    "sandbox": ROOT / "gama_core" / "security" / "sandbox_masks.py",
}
FUNCS = {
    "catalog": ("apply_tool_defaults", "apply_handler_and_native_first", "apply_late_tool_definitions"),
    "fs": ("init_fs_policy",),
    "opt": ("load_optional_modules",),
    "sandbox": ("init_sandbox_masks",),
}
CATALOG_TOOLS = ["action_tier", "cascade_pick", "decision_assess_risk", "decision_status",
                 "opencode_cli", "changes", "debug_run", "safe_calc", "csv_aggregate",
                 "hooks_admin", "self_admin"]
OPT_ATTRS = ["_CTX", "_CRITIC", "_AUTOCAP", "_TRAG", "_REGISTRY", "_GMEM", "_GVERIFY", "_GOV",
             "_GPERC", "_GSUB", "_SELFHEAL", "_GI", "_GHCF", "_GCONS"]


@pytest.mark.parametrize("key", list(NEW))
def test_new_module_exists_and_compiles(key):
    assert NEW[key].is_file()
    py_compile.compile(str(NEW[key]), doraise=True)


def test_harness_compiles():
    py_compile.compile(str(HARNESS), doraise=True)


@pytest.mark.parametrize("key", list(NEW))
def test_new_module_defines_functions(key):
    tree = ast.parse(NEW[key].read_text(encoding="utf-8"))
    names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    for f in FUNCS[key]:
        assert f in names, f


@pytest.mark.parametrize("key", list(NEW))
def test_no_toplevel_import_of_harness(key):
    tree = ast.parse(NEW[key].read_text(encoding="utf-8"))
    for n in tree.body:
        if isinstance(n, ast.Import):
            assert all(a.name.split(".")[0] != "gama_harness" for a in n.names)
        elif isinstance(n, ast.ImportFrom):
            assert (n.module or "").split(".")[0] != "gama_harness"


@pytest.mark.parametrize("key", list(NEW))
def test_function_signatures_take_harness(key):
    tree = ast.parse(NEW[key].read_text(encoding="utf-8"))
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name in FUNCS[key]:
            assert n.args.args and n.args.args[0].arg == "harness"


def test_harness_calls_new_functions():
    src = HARNESS.read_text(encoding="utf-8")
    for fs in FUNCS.values():
        for f in fs:
            assert f in src, f


def test_optional_modules_names_referenced():
    src = NEW["opt"].read_text(encoding="utf-8")
    for m in ("gama_ctx", "gama_critic", "gama_autocapture", "gama_tool_rag", "gama_registry",
              "gama_memory", "gama_verify", "gama_governor", "gama_perception", "gama_subagent",
              "gama_selfheal", "gama_introspect", "gama_hcflow", "gama_consensus"):
        assert m in src, m


_PROBE = """
import json, os, sys
sys.path.insert(0, ROOT_PLACEHOLDER)
import gama_harness as h
tools = [(t.get("function") or {}).get("name") for t in h.TOOLS]
out = dict(
  tools=tools,
  alias=dict((k, h._ALIAS_TOOLS.get(k)) for k in ("super_sh", "read")),
  handler=sorted(h._HANDLER_NAMES),
  native=sorted(h._NATIVE_FIRST),
  tools_have=sorted(x for x in h._TOOLS_HAVE if x),
  tmo=dict((k, h._TOOL_TMO.get(k)) for k in ("process", "debug_run", "farm", "mcp_oauth")),
  ttl=h._TOOL_TTL.get("rss_news"),
  fs_extra=list(h._FS_EXTRA_ROOTS),
  fs_roots=list(h._FS_ROOTS),
  deny=list(h._FS_DENY_ABS),
  deny_exp=list(h._FS_DENY_ABS_EXP),
  sb_cwd=list(h._SANDBOX_CWD_ROOTS),
  sb_files=[str(x) for x in h._SANDBOX_MASK_FILES],
  sb_dirs=[str(x) for x in h._SANDBOX_MASK_DIRS],
  keys_file=h._gamacode_keys_FILE,
  opt=dict((a, hasattr(h, a)) for a in ATTRS_PLACEHOLDER),
  has_log=hasattr(h, "log"),
)
print("PROBE" + json.dumps(out, default=str))
"""


@pytest.fixture(scope="module")
def probe():
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as extra, \
            tempfile.TemporaryDirectory() as sbx:
        env = dict(os.environ)
        env.update({"GAMA_DATA_DIR": d, "GAMA_LSP_WARMUP": "0",
                    "GAMA_FS_EXTRA_ROOTS": extra, "GAMA_SANDBOX_CWD_ROOTS": sbx})
        code = _PROBE.replace("ROOT_PLACEHOLDER", repr(str(ROOT))).replace("ATTRS_PLACEHOLDER", repr(OPT_ATTRS))
        r = subprocess.run([sys.executable, "-c", code], env=env, cwd=d,
                           capture_output=True, text=True, timeout=240)
        line = next((ln for ln in r.stdout.splitlines() if ln.startswith("PROBE")), None)
        assert line, (r.stdout[-1500:], r.stderr[-1500:])
        data = json.loads(line[5:])
        data["_extra_raw"] = extra
        data["_sbx"] = sbx
        return data


@pytest.mark.parametrize("name", CATALOG_TOOLS)
def test_catalog_entry_present(probe, name):
    assert name in probe["tools"] or name in probe["handler"], name


@pytest.mark.parametrize("name", ["action_tier", "cascade_pick", "decision_assess_risk",
                                  "decision_status", "safe_calc", "csv_aggregate"])
def test_late_tool_definitions_in_tools(probe, name):
    assert name in probe["tools"]


def test_tools_have_computed(probe):
    assert isinstance(probe["tools_have"], list) and probe["tools_have"]


def test_no_duplicate_tool_definitions_for_late(probe):
    for n in ("action_tier", "cascade_pick", "safe_calc", "csv_aggregate"):
        assert probe["tools"].count(n) == 1, n


def test_aliases(probe):
    assert probe["alias"]["super_sh"] == "shell"
    assert probe["alias"]["read"] == "fs_read"


def test_handler_names(probe):
    for n in ("sql", "hc", "git", "fs_read", "fs_write", "autofix", "farm", "skill_load",
              "lsp_symbols", "action_tier", "cascade_pick", "decision_assess_risk",
              "decision_status", "safe_calc", "csv_aggregate", "review_run", "usage_stats"):
        assert n in probe["handler"], n


def test_native_first_members(probe):
    for n in ("process", "todo_write", "ask_user", "farm", "subagent_batch", "skill_load",
              "autofix", "mcp_oauth", "cache_stats", "action_tier", "cascade_pick",
              "decision_classify", "decision_assess_risk", "decision_route", "decision_status"):
        assert n in probe["native"], n


def test_timeouts_and_ttl(probe):
    assert probe["tmo"]["process"] == 130
    assert probe["tmo"]["debug_run"] == 120
    assert probe["tmo"]["farm"] == 600
    assert probe["tmo"]["mcp_oauth"] == 60
    assert probe["ttl"] == 300


def test_fs_policy(probe):
    assert probe["_extra_raw"] in probe["fs_extra"]
    roots = probe["fs_roots"]
    assert probe["_extra_raw"] in roots
    assert len(roots) == len(set(roots))
    assert "/tmp" in roots
    assert any(p.endswith("gama-harness.env") for p in probe["deny"])
    assert probe["deny_exp"]
    for p in probe["deny_exp"]:
        assert p in probe["deny"]


def test_sandbox_masks(probe):
    assert probe["_sbx"] in probe["sb_cwd"]
    assert len(probe["sb_cwd"]) == len(set(probe["sb_cwd"]))
    joined = " ".join(probe["sb_files"])
    assert probe["keys_file"] in probe["sb_files"] or os.path.basename(probe["keys_file"]) in joined


def test_optional_modules_attrs_set(probe):
    assert all(probe["opt"].values()), probe["opt"]
    assert probe["has_log"]
