"""Batch 157: static checks for harness_paths.py / startup_wiring.py extraction (no harness import)."""
import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_PATH = ROOT / "gama_harness.py"
PATHS_PATH = ROOT / "gama_core" / "runtime" / "harness_paths.py"
WIRING_PATH = ROOT / "gama_core" / "runtime" / "startup_wiring.py"

PATH_NAMES = ["LOG_PATH", "STOP_PATH", "EYES_CTX", "_VERSION_FILE", "_RG2_PATCH_DIR", "_MCP_CACHE_F", "CHECK_DIR", "CK_PATHS", "CHANGES_DIR", "CHANGES_INDEX", "_JR_DIR", "_RM2_MOD", "_BENCH_SIDS_FILE", "_MFE_EXTRA_ROOTS", "_MFE_ROOTS", "_TODO_FILE", "_NT3_ASKS", "_NT3_SCHED", "_NT3_BOARD", "_NT4_INBOX", "_NT4_VAULT", "_NT4_MCP_DIS", "_LSP_PROJ", "_DEV_ROOTS", "_CTX_DIR", "_LSP_RN_ROOTS", "_HERE_DIR", "_SHELL_ALLOW_ROOTS", "_EV_LOG_DIR", "_CK_DIR", "SESSION_FILE", "SESS_META_FILE", "SESS_OWNERS_FILE", "_SHARES_FILE", "_CK_ARCH", "_REWIND_DIR", "_TODOS_DIR", "FEEDBACK_PATH", "PLANS_DIR", "PLAN_MODES_FILE", "PV_DIR", "_IDEM_DIR", "_CONV_MEM_FILE", "JOBS_FILE", "HOOKS_FILE", "POLICY_FILE", "APPROVALS_FILE", "_BG_SUBS_FILE", "_SUBAGENT_HIST_FILE", "_SLASH_DIR", "RULES_TEAM_FILE"]
WIRING_FUNCS = ["load_pubmem", "load_hooks", "load_skillmem", "load_ssh", "load_resources", "load_hands", "init_data_dir", "ensure_agents_dir", "load_costguard", "register_atexit", "init_plugin_paths", "start_lsp_warmup", "load_telemetry", "register_calc_tool"]
ANCHORS = ["_shared_path", "_probe_local_cdp", "_cdp_script", "main", "HarnessHandler"]

SRC = HARNESS_PATH.read_text(encoding="utf-8")
LINES = SRC.split("\n")
if LINES and LINES[-1] == "":
    LINES.pop()
TREE = ast.parse(SRC)


def _load(p):
    if not p.exists():
        return "", None
    s = p.read_text(encoding="utf-8")
    return s, ast.parse(s)


PATHS_SRC, PATHS_TREE = _load(PATHS_PATH)
WIRING_SRC, WIRING_TREE = _load(WIRING_PATH)
need_paths = pytest.mark.skipif(not PATHS_PATH.exists(), reason="harness_paths.py not yet created")
need_wiring = pytest.mark.skipif(not WIRING_PATH.exists(), reason="startup_wiring.py not yet created")


def _fn(tree, name):
    c = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name]
    return c[-1] if c else None


def _no_harness_import(tree):
    for node in tree.body:
        if isinstance(node, ast.Import):
            assert not any(a.name.split(".")[0] == "gama_harness" for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert (node.module or "").split(".")[0] != "gama_harness"


def _string_interior_lines():
    inner = set()
    for node in ast.walk(TREE):
        if isinstance(node, (ast.Constant, ast.JoinedStr)) and node.end_lineno > node.lineno:
            if isinstance(node, ast.Constant) and not isinstance(node.value, (str, bytes)):
                continue
            inner.update(range(node.lineno + 1, node.end_lineno + 1))
    return inner


def _toplevel_assigned():
    out = {}
    for n in TREE.body:
        targets = []
        if isinstance(n, ast.Assign):
            targets = n.targets
        elif isinstance(n, (ast.AnnAssign, ast.AugAssign)):
            targets = [n.target]
        for t in targets:
            for x in ast.walk(t):
                if isinstance(x, ast.Name):
                    out.setdefault(x.id, n.lineno)
    return out


def _is_call_of(c, name):
    f = c.func
    return (isinstance(f, ast.Attribute) and f.attr == name) or (isinstance(f, ast.Name) and f.id == name)


def _toplevel_calls_of(name):
    """Calls inside top-level non-def statements: (lineno, unparsed first arg)."""
    res = []
    for n in TREE.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        for c in ast.walk(n):
            if isinstance(c, ast.Call) and _is_call_of(c, name):
                res.append((c.lineno, ast.unparse(c.args[0]) if c.args else None))
    return sorted(res)


def _all_calls_of(name):
    return [c for c in ast.walk(TREE) if isinstance(c, ast.Call) and _is_call_of(c, name)]


def test_name_lists_sane():
    assert len(PATH_NAMES) == len(set(PATH_NAMES)) == 51
    assert len(WIRING_FUNCS) == len(set(WIRING_FUNCS)) == 14


@need_paths
def test_paths_module_compiles_no_harness_import():
    compile(PATHS_SRC, str(PATHS_PATH), "exec")
    _no_harness_import(PATHS_TREE)


@need_wiring
def test_wiring_module_compiles_no_harness_import():
    compile(WIRING_SRC, str(WIRING_PATH), "exec")
    _no_harness_import(WIRING_TREE)


@need_paths
def test_init_paths_takes_harness():
    fn = _fn(PATHS_TREE, "init_paths")
    assert fn is not None
    args = fn.args.posonlyargs + fn.args.args
    assert args and args[0].arg == "harness"


@need_paths
@pytest.mark.parametrize("name", PATH_NAMES)
def test_init_paths_sets_attr(name):
    body = ast.unparse(_fn(PATHS_TREE, "init_paths"))
    n = re.escape(name)
    pat = re.compile(r"harness\.%s\s*=(?!=)|setattr\(\s*harness\s*,\s*['\"]%s['\"]|['\"]%s['\"]" % (n, n, n))
    assert pat.search(body), name


@need_wiring
@pytest.mark.parametrize("name", WIRING_FUNCS)
def test_wiring_function_takes_harness(name):
    fn = _fn(WIRING_TREE, name)
    assert fn is not None, name
    args = fn.args.posonlyargs + fn.args.args
    assert args and args[0].arg == "harness", name


def test_harness_compiles():
    compile(SRC, str(HARNESS_PATH), "exec")


@need_wiring
def test_harness_shared_startup_wiring_import():
    pat = re.compile(r"^from gama_core\.runtime import startup_wiring( as \w+)?$")
    hits = [l for l in LINES if pat.match(l)]
    assert len(hits) == 1, hits


@need_paths
def test_harness_imports_harness_paths():
    assert re.search(r"^from gama_core\.runtime(\.harness_paths)? import .*(harness_paths|init_paths)", SRC, re.M)


@need_wiring
@pytest.mark.parametrize("name", WIRING_FUNCS)
def test_harness_calls_wiring_function(name):
    calls = [c for c in _all_calls_of(name) if isinstance(c.func, ast.Attribute)]
    assert calls, name
    assert any(c.args and ast.unparse(c.args[0]) == "sys.modules[__name__]" for c in calls), name


@need_paths
@pytest.mark.parametrize("name", PATH_NAMES)
def test_path_target_not_toplevel_assign(name):
    assert name not in _toplevel_assigned(), name


@need_paths
def test_init_paths_called_after_gamacode_keys_file():
    assigned = _toplevel_assigned()
    assert "_gamacode_keys_FILE" in assigned
    calls = _toplevel_calls_of("init_paths")
    assert calls, "init_paths not called at harness top level"
    assert calls[0][1] == "sys.modules[__name__]", calls
    assert calls[0][0] > assigned["_gamacode_keys_FILE"]


def test_anchors_intact():
    top = {n.name: n for n in TREE.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    for a in ANCHORS:
        assert a in top, a
    assert isinstance(top["HarnessHandler"], ast.ClassDef)
    for a in ANCHORS:
        assert not re.search(r"^import %s as" % re.escape(a), SRC, re.M), a


def test_wrapper_pairs_at_least_1900():
    pat = re.compile(r"^def (\w+)\(.*\): return (\w+)_core\(")
    n = sum(1 for i, l in enumerate(LINES[:-1]) if l.startswith("from ") and " as " in l and pat.match(LINES[i + 1]))
    assert n >= 1900, n


def test_no_blank_lines_outside_strings():
    inner = _string_interior_lines()
    bad = [n for n, l in enumerate(LINES, 1) if not l.strip() and n not in inner]
    assert not bad, bad[:20]
