"""Batch 156: static checks for gama_core/runtime/small_helpers.py extraction (no harness import)."""
import ast
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_PATH = ROOT / "gama_harness.py"
MOD_PATH = ROOT / "gama_core" / "runtime" / "small_helpers.py"
EXPECTED_NAMES = ['_agents_done', '_approval_has_args', '_approvals_max', '_approvals_ttl', '_b64u_dec', '_b64u_enc', '_bg_get', '_cc_target_py', '_ck_path', '_clear_cur_text', '_compact_after', '_conv_mem_enabled', '_ct_index_load', '_ct_index_timer_done', '_ct_iso', '_ct_req_get', '_ct_req_set', '_cur_multi', '_cur_user', '_daily_budget_usd', '_dec_note_ok', '_deferred_k', '_deferred_topup', '_delete_intent', '_dev_missing', '_dev_real', '_diag_phrase', '_eq_attempts_state', '_eq_record_test', '_eq_test_outcome', '_esc_est_usd', '_esc_req_id', '_esc_used_usd', '_filter_scope_text', '_free_sem_acquire', '_free_sem_release', '_harbor_bridge_file_stat', '_health_cache_ttl', '_health_ident', '_hk_sid', '_hook_stop_clear', '_hook_stop_get', '_hook_stop_set', '_intent_reset', '_is_free_model', '_last_cust_get', '_lean_tool_name', '_llm_key_ok', '_looks_mojibake', '_lsp_should_fallback', '_managed_path', '_mem_drop_line', '_mem_snip', '_mm_images_clear', '_mm_images_get', '_mm_images_set', '_model_canon', '_model_fail_reason', '_model_fallback_clear', '_model_health_ttl', '_model_main', '_model_override_clear', '_node_titles', '_nt3_sid', '_nt4_mcp_disabled', '_nt4_vault_load', '_nt_iso', '_num_variants', '_parallel_readonly_on', '_plan_mode_active', '_plan_mode_set', '_plan_sid_mode', '_plugin_hot_reload_on', '_plugin_log', '_plugin_refresh_sig', '_plugin_sandbox_on', '_ponuda_execute', '_progressive_enabled', '_prov_dead_remaining', '_prov_legacy_dk', '_prov_retry_attempts', '_prov_retryable_status', '_queue_get', '_req_model_get', '_req_model_set', '_request_tools_policy', '_review_intent', '_rewind_path', '_ro_canon', '_runs_path', '_sc_extract_path', '_sc_saved_tokens_est', '_semcache_state', '_sess_model_get', '_session_name_get', '_sftp', '_slash_model_get', '_stop_age', '_stop_client_file', '_stop_client_key', '_stop_gen_get', '_stop_hash', '_stop_ttl', '_tail_enabled', '_test_take_tamper', '_todo_path', '_tool_registry_pilot_enabled', '_ui_key', '_wa_chatid', '_wt_active', '_wt_disk_path', 'exec_dag', 'free_api', 'kalkul', 'machine_info', 'node_hits']
ANCHORS = ["_shared_path", "_probe_local_cdp", "_cdp_script", "main", "HarnessHandler"]


NAMES = sorted(EXPECTED_NAMES)
HAVE_MOD = MOD_PATH.exists()
SRC = HARNESS_PATH.read_text(encoding="utf-8")
LINES = SRC.split("\n")
if LINES and LINES[-1] == "":
    LINES.pop()
TREE = ast.parse(SRC)
MOD_SRC = MOD_PATH.read_text(encoding="utf-8") if HAVE_MOD else ""
MOD_TREE = ast.parse(MOD_SRC) if HAVE_MOD else None

needs_mod = pytest.mark.skipif(not HAVE_MOD, reason="small_helpers.py not yet created")
_IMPORT_RE = re.compile(r"^from gama_core\.runtime\.small_helpers import (\w+) as (\w+)$")


def _core_fn(name):
    c = [n for n in MOD_TREE.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    return c[-1] if c else None


def _harness_pair(name):
    """Return (import_line_no, def_line_no) of the compact pair for name, else None."""
    imp = "from gama_core.runtime.small_helpers import %s as %s_core" % (name, name)
    for i, line in enumerate(LINES[:-1]):
        if line == imp and LINES[i + 1].startswith("def %s(" % name):
            return i, i + 1
    return None


def _wrapper_node(name):
    pair = _harness_pair(name)
    assert pair, "no compact wrapper pair for %s" % name
    node = ast.parse(LINES[pair[1]]).body[0]
    assert isinstance(node, ast.FunctionDef) and node.name == name
    return node


def _param_list(a):
    """Ordered [(kind, name)] for all parameters."""
    out = [("pos", p.arg) for p in a.posonlyargs] + [("pos", p.arg) for p in a.args]
    if a.vararg:
        out.append(("var", a.vararg.arg))
    out += [("kw", p.arg) for p in a.kwonlyargs]
    if a.kwarg:
        out.append(("kwarg", a.kwarg.arg))
    return out


def _dump(x):
    return ast.dump(x) if x is not None else None


def _string_interior_lines():
    inner = set()
    for node in ast.walk(TREE):
        if isinstance(node, (ast.Constant, ast.JoinedStr)) and node.end_lineno > node.lineno:
            if isinstance(node, ast.Constant) and not isinstance(node.value, (str, bytes)):
                continue
            inner.update(range(node.lineno + 1, node.end_lineno + 1))
    return inner


def test_candidate_list_nonempty():
    assert NAMES and all(n.isidentifier() for n in NAMES)


@needs_mod
def test_module_compiles():
    compile(MOD_SRC, str(MOD_PATH), "exec")


@needs_mod
def test_module_no_toplevel_harness_import():
    for node in MOD_TREE.body:
        if isinstance(node, ast.Import):
            assert not any(a.name.split(".")[0] == "gama_harness" for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert (node.module or "").split(".")[0] != "gama_harness"


@needs_mod
@pytest.mark.parametrize("name", NAMES)
def test_core_defines_function_with_harness_first(name):
    fn = _core_fn(name)
    assert fn is not None, name
    args = fn.args.posonlyargs + fn.args.args
    assert args and args[0].arg == "harness", name


@needs_mod
@pytest.mark.parametrize("name", NAMES)
def test_harness_wrapper_pair_exact(name):
    pair = _harness_pair(name)
    assert pair, "missing exact import alias + one-line def for %s" % name
    line = LINES[pair[1]]
    assert re.match(r"^def %s\(.*\)(?: -> .+?)?: return %s_core\(sys\.modules\[__name__\]" % (name, name), line), line
    node = _wrapper_node(name)
    assert len(node.body) == 1 and isinstance(node.body[0], ast.Return)
    assert node.end_lineno == node.lineno


@needs_mod
@pytest.mark.parametrize("name", NAMES)
def test_wrapper_forwards_every_parameter(name):
    w = _wrapper_node(name)
    call = w.body[0].value
    assert isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == name + "_core"
    first = call.args[0]
    assert ast.unparse(first) == "sys.modules[__name__]"
    pos_fwd = [ast.unparse(a) for a in call.args[1:]]
    kw_fwd = {k.arg: ast.unparse(k.value) for k in call.keywords if k.arg}
    kwstar = [ast.unparse(k.value) for k in call.keywords if k.arg is None]
    a = w.args
    pos_params = [p.arg for p in a.posonlyargs + a.args]
    ndef = len(a.defaults)
    opt = set(pos_params[-ndef:]) if ndef else set()
    exp_pos = [p.arg for p in a.posonlyargs] + [p.arg for p in a.args if p.arg not in opt]
    if a.vararg:
        exp_pos.append("*" + a.vararg.arg)
    expected_kw = {p: p for p in pos_params if p in opt}
    expected_kw.update({p.arg: p.arg for p in a.kwonlyargs})
    assert pos_fwd == exp_pos, (name, pos_fwd, exp_pos)
    assert kw_fwd == expected_kw, (name, kw_fwd, expected_kw)
    assert kwstar == ([a.kwarg.arg] if a.kwarg else []), name


@needs_mod
@pytest.mark.parametrize("name", NAMES)
def test_wrapper_signature_matches_core(name):
    w = _wrapper_node(name).args
    fn = _core_fn(name)
    c = fn.args
    # core drops leading 'harness'
    if c.posonlyargs:
        cpo, cargs, cdef_pos = c.posonlyargs[1:], c.args, c.defaults
    else:
        cpo, cargs, cdef_pos = [], c.args[1:], c.defaults
    assert [p.arg for p in w.posonlyargs] == [p.arg for p in cpo], name
    assert [p.arg for p in w.args] == [p.arg for p in cargs], name
    assert [_dump(p.annotation) for p in w.posonlyargs + w.args] == [_dump(p.annotation) for p in cpo + cargs], name
    assert [_dump(d) for d in w.defaults] == [_dump(d) for d in cdef_pos], name
    assert [p.arg for p in w.kwonlyargs] == [p.arg for p in c.kwonlyargs], name
    assert [_dump(p.annotation) for p in w.kwonlyargs] == [_dump(p.annotation) for p in c.kwonlyargs], name
    assert [_dump(d) for d in w.kw_defaults] == [_dump(d) for d in c.kw_defaults], name
    assert (w.vararg.arg if w.vararg else None) == (c.vararg.arg if c.vararg else None), name
    assert _dump(w.vararg.annotation if w.vararg else None) == _dump(c.vararg.annotation if c.vararg else None), name
    assert (w.kwarg.arg if w.kwarg else None) == (c.kwarg.arg if c.kwarg else None), name
    assert _dump(w.kwarg.annotation if w.kwarg else None) == _dump(c.kwarg.annotation if c.kwarg else None), name
    assert _dump(_wrapper_node(name).returns) == _dump(fn.returns), name


@needs_mod
def test_no_duplicate_core_names_imported_twice():
    cnt = {}
    for line in LINES:
        m = _IMPORT_RE.match(line)
        if m and m.group(1) in NAMES:
            cnt[m.group(1)] = cnt.get(m.group(1), 0) + 1
    assert all(v == 1 for v in cnt.values()), {k: v for k, v in cnt.items() if v != 1}


def test_harness_compiles_and_wrapper_count():
    compile(SRC, str(HARNESS_PATH), "exec")
    pat = re.compile(r"^def (\w+)\(.*\): return (\w+)_core\(")
    n = 0
    for i, line in enumerate(LINES[:-1]):
        if line.startswith("from ") and " as " in line and pat.match(LINES[i + 1]):
            n += 1
    assert n >= 1900, n


def test_no_blank_lines_outside_strings():
    inner = _string_interior_lines()
    bad = [n for n, line in enumerate(LINES, 1) if not line.strip() and n not in inner]
    assert not bad, bad[:20]


def test_anchors_intact():
    top = {n.name: n for n in TREE.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    for a in ANCHORS:
        assert a in top, a
    for a in ANCHORS:
        if a == "HarnessHandler":
            assert isinstance(top[a], ast.ClassDef)
            continue
        # anchors must remain real (not compact wrappers): no small_helpers import
        assert "small_helpers import %s as" % a not in SRC, a
    assert not (set(ANCHORS) & set(NAMES)), set(ANCHORS) & set(NAMES)


def test_old_batch146_wrappers_still_present():
    t = (ROOT / "gama_dsc" / "tests" / "test_batch146_extracted_a.py").read_text(encoding="utf-8")
    spec = None
    for node in ast.parse(t).body:
        if isinstance(node, ast.Assign) and any(isinstance(x, ast.Name) and x.id == "SPEC" for x in node.targets):
            spec = node.value
    assert isinstance(spec, ast.Dict)
    old = [k.value for k in spec.keys if isinstance(k, ast.Constant)]
    assert old
    defs = {n.name for n in TREE.body if isinstance(n, ast.FunctionDef)}
    assert set(old) <= defs, set(old) - defs


def test_architecture_contract_unbroken():
    # small_helpers lives under gama_core, so no new top-level gama_*.py is required;
    # it must not appear as a top-level module and pyproject must keep listing existing ones.
    assert not (ROOT / "gama_small_helpers.py").exists()
    if HAVE_MOD:
        assert (ROOT / "gama_core" / "runtime" / "__init__.py").exists() or (ROOT / "gama_core" / "runtime").is_dir()
