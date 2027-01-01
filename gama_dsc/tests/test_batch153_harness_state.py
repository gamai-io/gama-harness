"""Batch 153: harness_state extraction checks (static + one subprocess)."""
import ast, copy, json, os, py_compile, subprocess, sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS = ROOT / "gama_harness.py"
STATE = ROOT / "gama_core" / "runtime" / "harness_state.py"
MOD = "gama_core.runtime.harness_state"
EXPECTED = 805


def _assigns(tree):
    out = {}
    for n in tree.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            out.setdefault(n.targets[0].id, []).append(n)
    return out


def _dump(n):
    return ast.dump(n, annotate_fields=True, include_attributes=False)


@pytest.fixture(scope="module")
def htree():
    return ast.parse(HARNESS.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def stree():
    return ast.parse(STATE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def state_all(stree):
    for n in stree.body:
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in n.targets):
            return list(ast.literal_eval(n.value))
    pytest.fail("no __all__")


def _original_source():
    """Harness source from before batch 153 (last commit lacking the star import)."""
    def show(rev):
        r = subprocess.run(["git", "show", rev + ":gama_harness.py"], cwd=ROOT, capture_output=True, text=True)
        return r.stdout if r.returncode == 0 else None
    src = show("HEAD")
    if src is not None and "harness_state import" not in src:
        return src
    r = subprocess.run(["git", "log", "--format=%H", "-S", "from gama_core.runtime.harness_state import", "--", "gama_harness.py"],
                       cwd=ROOT, capture_output=True, text=True)
    shas = r.stdout.split()
    if r.returncode == 0 and shas:
        return show(shas[-1] + "~1")
    return None


@pytest.fixture(scope="module")
def orig_tree():
    src = _original_source()
    if not src:
        pytest.skip("original harness not available from git")
    return ast.parse(src)


def test_compile_harness():
    compile(HARNESS.read_text(encoding="utf-8"), str(HARNESS), "exec")


def test_compile_state():
    compile(STATE.read_text(encoding="utf-8"), str(STATE), "exec")


def test_all_has_805_unique_names(state_all):
    assert len(state_all) == EXPECTED
    assert len(set(state_all)) == EXPECTED
    assert "re" not in state_all and "__all__" not in state_all


def test_all_names_assigned_once_in_state(stree, state_all):
    a = _assigns(stree)
    for name in state_all:
        assert len(a.get(name, [])) == 1, name


def test_single_star_import_after_bootstrap(htree):
    idx_star = [i for i, n in enumerate(htree.body)
                if isinstance(n, ast.ImportFrom) and n.module == MOD and any(x.name == "*" for x in n.names)]
    assert len(idx_star) == 1
    idx_boot = [i for i, n in enumerate(htree.body)
                if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "_GAMACODE_EARLY_BASE" for t in n.targets)]
    assert len(idx_boot) == 1
    assert idx_star[0] == idx_boot[0] + 1
    others = [n for n in ast.walk(htree) if isinstance(n, ast.ImportFrom) and n.module == MOD]
    assert len(others) == 1


def test_no_duplicate_assignments_in_harness(htree, state_all):
    a = _assigns(htree)
    dup = [n for n in state_all if n in a]
    assert not dup, dup[:10]


def test_harness_keeps_re_alias(htree):
    assert "re" in _assigns(htree)


# Later wiring batches moved these top-level assignments into dedicated gama_core modules.
BATCH154_WIRING_ASSIGNED = {
    "APPROVALS_FILE",
    "CHANGES_DIR",
    "CHANGES_INDEX",
    "CHECK_DIR",
    "CK_PATHS",
    "CODE_PROFILE_PROMPT",
    "EXTERNAL",
    "EYES_CTX",
    "FEEDBACK_PATH",
    "GENERAL_PROFILE_PROMPT",
    "HOOKS_FILE",
    "JOBS_FILE",
    "LOG_PATH",
    "PLANS_DIR",
    "PLAN_MODES_FILE",
    "POLICY_FILE",
    "PV_DIR",
    "RULES_TEAM_FILE",
    "SESSION_FILE",
    "SESS_META_FILE",
    "SESS_OWNERS_FILE",
    "STOP_PATH",
    "SYSTEM_PROMPT",
    "_BENCH_SIDS_FILE",
    "_BG_SUBS_FILE",
    "_CK_ARCH",
    "_CK_DIR",
    "_CONV_MEM_FILE",
    "_CTX_DIR",
    "_DEV_ROOTS",
    "_EV_LOG_DIR",
    "_FS_DENY_ABS",
    "_FS_EXTRA_ROOTS",
    "_FS_ROOTS",
    "_GCONS",
    "_GHCF",
    "_HANDLER_NAMES",
    "_HERE_DIR",
    "_IDEM_DIR",
    "_JR_DIR",
    "_LSP_PROJ",
    "_LSP_RN_ROOTS",
    "_MCP_CACHE_F",
    "_MFE_EXTRA_ROOTS",
    "_MFE_ROOTS",
    "_NT3_ASKS",
    "_NT3_BOARD",
    "_NT3_SCHED",
    "_NT4_INBOX",
    "_NT4_MCP_DIS",
    "_NT4_VAULT",
    "_REWIND_DIR",
    "_RG2_PATCH_DIR",
    "_RM2_MOD",
    "_SANDBOX_CWD_ROOTS",
    "_SANDBOX_MASK_DIRS",
    "_SANDBOX_MASK_FILES",
    "_SHARES_FILE",
    "_SHELL_ALLOW_ROOTS",
    "_SLASH_DIR",
    "_SUBAGENT_HIST_FILE",
    "_TODOS_DIR",
    "_TODO_FILE",
    "_VERSION_FILE",
}


def test_normalized_equivalence_with_original(orig_tree, htree, stree, state_all):
    oa, ha, sa = _assigns(orig_tree), _assigns(htree), _assigns(stree)
    removed = {k for k in oa if k not in ha}
    assert removed - {"re"} == set(state_all) | BATCH154_WIRING_ASSIGNED
    for name in state_all:
        assert len(sa[name]) == 1
        assert _dump(copy.deepcopy(oa[name][-1])) == _dump(sa[name][0]), name
    for name, nodes in ha.items():
        if name in oa and name not in ("re", "_LAST_FILE"):
            assert [_dump(x) for x in nodes] == [_dump(x) for x in oa[name]], name


def test_critical_anchors_in_harness(htree):
    cls = [n for n in htree.body if isinstance(n, ast.ClassDef) and n.name == "HarnessHandler"]
    assert cls
    assert any(isinstance(m, ast.FunctionDef) and m.name == "handle" for m in cls[0].body)
    fns = {n.name for n in htree.body if isinstance(n, ast.FunctionDef)}
    assert {"_cdp_script", "main"} <= fns


CODE = """
import sys, json, threading
sys.path.insert(0, %r)
import gama_harness as h
from gama_core.runtime import harness_state as s
out = dict((n, getattr(h, n)) for n in ("FASTPATH_OFF", "_PERM_FILE", "_OC_BASE", "_OC_PARALLEL", "EYES_TTL", "_JOB_TTL"))
out["all_exposed"] = all(hasattr(h, n) for n in s.__all__)
out["same_usage"] = h._USAGE is s._USAGE and h._USAGE_LOCK is s._USAGE_LOCK
out["types"] = [isinstance(s._USAGE, dict), type(s._USAGE_LOCK) is type(threading.Lock())]
print("RESULT" + json.dumps(out))
""" % str(ROOT)


def test_runtime_config_env_values_after_bootstrap(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    perm = tmp_path / "perm.json"
    cfg = tmp_path / "custom.env"
    cfg.write_text("\n".join([
        "GAMA_FASTPATH=1", "GAMA_PERMISSIONS_FILE=" + str(perm),
        "GAMA_OPENCODE_URL=http://oc.example.invalid:9/", "GAMA_OC_PARALLEL=7",
        "GAMA_EYES_TTL=42", "GAMA_JOB_TTL=123", ""]), encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GAMA_", "HARNESS_"))}
    env.update({"GAMA_DATA_DIR": str(data), "GAMACODE_ENV": str(cfg), "GAMA_LSP_WARMUP": "0"})
    r = subprocess.run([sys.executable, "-c", CODE], cwd=str(tmp_path), env=env,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    line = [l for l in r.stdout.splitlines() if l.startswith("RESULT")][-1]
    o = json.loads(line[6:])
    assert o["FASTPATH_OFF"] is False
    assert o["_PERM_FILE"] == str(perm)
    assert o["_OC_BASE"] == "http://oc.example.invalid:9"
    assert o["_OC_PARALLEL"] == 7
    assert o["EYES_TTL"] == 42.0
    assert o["_JOB_TTL"] == 123
    assert o["all_exposed"] is True
    assert o["same_usage"] is True
    assert o["types"] == [True, True]


def test_state_exports_mutable_objects(stree, state_all):
    a = _assigns(stree)
    for name in ("_USAGE", "_USAGE_LOCK", "_HK_LOCK", "_USAGE_FILE"):
        assert name in state_all
    assert isinstance(a["_USAGE"][0].value, ast.Dict)
    assert isinstance(a["_USAGE_LOCK"][0].value, ast.Call)
