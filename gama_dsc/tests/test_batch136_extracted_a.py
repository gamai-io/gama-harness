"""Batch 136 group A: wrapper forwarding (static AST) and package behavior with fakes.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import inspect
import os
import re
import sys
import threading
import time
import types
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_TREE = ast.parse((ROOT / "gama_harness.py").read_text(encoding="utf-8"))
NODEF = inspect.Parameter.empty

SPEC = {
    "tool_gama_script": ("gama_core.tools.tool_gama_script", [("script", NODEF), ("args", ""), ("node", "workstation")]),
    "_find_local_file": ("gama_core.tools.find_local_file", [("name_or_path", NODEF)]),
    "_strip_greeting": ("gama_core.text.strip_greeting", [("say", NODEF)]),
    "_models_map_target": ("gama_core.llm.models_map_target", [("mid", NODEF)]),
    "_provider_clear_cooldown": ("gama_core.llm.provider_clear_cooldown", [("name", ""), ("base", "")]),
    "_model_same": ("gama_core.llm.model_same", [("a", NODEF), ("b", NODEF)]),
    "_tenant_fs_roots": ("gama_core.security.tenant_fs_roots", []),
    "_exec_plan_fresh": ("gama_core.agent.exec_plan_fresh", [("sid", None)]),
    "_p2_did_work": ("gama_core.runtime.p2_did_work", [("r2", NODEF)]),
    "_skills_import": ("gama_core.agent.skills_import", [("args", NODEF)]),
    "_testgen_exec": ("gama_core.validation.testgen_exec", [("rp", NODEF), ("outp", NODEF), ("timeout", NODEF)]),
    "_code_steps_limit": ("gama_core.agent.code_steps_limit", [("max_steps", NODEF), ("cap_now", 40)]),
    "_is_data_question": ("gama_core.text.is_data_question", [("text", NODEF)]),
    "_deliverable_candidates": ("gama_core.validation.deliverable_candidates", [("text", NODEF)]),
    "_eg_hc_text": ("gama_core.integrations.eg_hc_text", [("node", NODEF), ("cmd", NODEF), ("timeout", 25)]),
    "_is_mail_draft_req": ("gama_core.integrations.is_mail_draft_req", [("text", NODEF)]),
    "_fmt_uptime": ("gama_core.text.fmt_uptime", [("seconds", NODEF)]),
    "_read_limited_text": ("gama_core.tools.read_limited_text", [("r", NODEF), ("max_bytes", 600 * 1024)]),
    "_fastpath_blocked": ("gama_core.fastpath.fastpath_blocked", [("text", NODEF), ("internal", True)]),
    "_sess_export_html": ("gama_core.sessions.sess_export_html", [("sid", NODEF), ("title", None)]),
    "_model_health_cache_get": ("gama_core.llm.model_health_cache_get", [("mid", NODEF)]),
    "_chat_deadline_fire": ("gama_core.runtime.chat_deadline_fire", [("sid", NODEF), ("nonce", NODEF), ("secs", NODEF)]),
    "_ans_key": ("gama_core.runtime.ans_key", [("t", NODEF), ("sid", None)]),
    "_cmd_target": ("gama_core.sessions.cmd_target", [("cmd", NODEF)]),
}
NAMES = list(SPEC)


def _core(name):
    return getattr(import_module(SPEC[name][0]), name)


def _wrapper(name):
    for node in HARNESS_TREE.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError("wrapper not found: " + name)


def _H(**kw):
    return types.SimpleNamespace(**kw)


# ---------------------------------------------------------------- wrappers / signatures
@pytest.mark.parametrize("name", NAMES)
def test_wrapper_forwards_harness_module(name):
    fn = _wrapper(name)
    rets = [n for n in ast.walk(fn) if isinstance(n, ast.Return)]
    assert len(rets) == 1
    call = rets[0].value
    assert isinstance(call, ast.Call)
    assert call.func.id == name + "_core"
    assert ast.unparse(call.args[0]) == "sys.modules[__name__]"
    assert [a.arg for a in fn.args.args] == [p for p, _ in SPEC[name][1]]


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_preserves_defaults(name):
    fn = _wrapper(name)
    def _ev(d):
        try:
            return ast.literal_eval(d)
        except Exception:
            return eval(compile(ast.Expression(d), "<default>", "eval"), {"__builtins__": {}})
    defaults = [_ev(d) for d in fn.args.defaults]
    assert defaults == [d for _, d in SPEC[name][1] if d is not NODEF]


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_imports_core_from_package(name):
    mod = SPEC[name][0]
    found = any(isinstance(n, ast.ImportFrom) and n.module == mod
                and any(a.name == name and a.asname == name + "_core" for a in n.names)
                for n in ast.walk(HARNESS_TREE))
    assert found, mod


@pytest.mark.parametrize("name", NAMES)
def test_package_signature_and_defaults(name):
    params = list(inspect.signature(_core(name)).parameters.values())
    assert params[0].name == "harness"
    rest = params[1:]
    expected = SPEC[name][1]
    assert [p.name for p in rest] == [p for p, _ in expected]
    for p, (_, d) in zip(rest, expected):
        assert p.default == d


# ---------------------------------------------------------------- tool_gama_script
def _script_h(calls, ok=lambda s: "&" not in str(s)):
    return _H(_shell_arg_ok=ok, fleet_shell=lambda node, cmd: calls.append((node, cmd)) or {"ok": True})


def test_gama_script_builds_command_and_appends_py():
    calls = []
    f = _core("tool_gama_script")
    assert f(_script_h(calls), " ponuda ", "a b") == {"ok": True}
    assert calls == [("workstation", "python ~/scripts/ponuda.py a b")]


def test_gama_script_keeps_py_suffix_case_insensitive():
    calls = []
    _core("tool_gama_script")(_script_h(calls), "X.PY", None, "n1")
    assert calls == [("n1", "python ~/scripts/X.PY ")]


@pytest.mark.parametrize("node", ["local", "LOCAL", "127.0.0.1", "", "kuca", "kuća"])
def test_gama_script_local_nodes_map_to_kuca(node):
    calls = []
    _core("tool_gama_script")(_script_h(calls), "s", "", node)
    assert calls[0][0] == "kuca"


def test_gama_script_empty_and_injection():
    calls = []
    f = _core("tool_gama_script")
    assert f(_script_h(calls), "  ") == {"ok": False, "err": "no script"}
    assert f(_script_h(calls), None)["err"] == "no script"
    r = f(_script_h(calls), "a&b")
    assert r["ok"] is False and r["err"].startswith("ARG_INJECTION_BLOCK")
    r = f(_script_h(calls), "a", "x&y")
    assert r["ok"] is False and r["err"].startswith("ARG_INJECTION_BLOCK")
    assert calls == []


def test_gama_script_bad_harness_attribute_error():
    with pytest.raises(AttributeError):
        _core("tool_gama_script")(_H(_shell_arg_ok=lambda s: True), "a")


# ---------------------------------------------------------------- _find_local_file
def test_find_local_file_existing_path_and_empty(tmp_path):
    f = _core("_find_local_file")
    p = tmp_path / "a.txt"
    p.write_text("x")
    assert f(_H(os=os), str(p)) == str(p)
    assert f(_H(os=os), "") is None
    assert f(_H(os=os), None) is None


def test_find_local_file_fallback_dirs_by_basename(tmp_path, monkeypatch):
    f = _core("_find_local_file")
    wd = tmp_path / "workspace" / "out"
    wd.mkdir(parents=True)
    (wd / "zz_b136.bin").write_text("x")
    monkeypatch.chdir(tmp_path)
    r = f(_H(os=os), "/nonexistent_dir_b136/zz_b136.bin")
    assert r == os.path.join("workspace/out", "zz_b136.bin")


def test_find_local_file_not_found_and_bad_harness():
    f = _core("_find_local_file")
    assert f(_H(os=os), "/nonexistent_dir_b136/definitely_missing_b136.xyz") is None
    with pytest.raises(AttributeError):
        f(_H(), "x")


# ---------------------------------------------------------------- _strip_greeting
@pytest.mark.parametrize("inp,exp", [
    ("Tu sam. Evo rezultata", "Evo rezultata"),
    ("Zdravo! Zdravo! kako si", "Kako si"),
    ("Tu sam.", "Tu sam."),
    ("bez pozdrava", "Bez pozdrava"),
    ("", ""),
    (None, ""),
    ("  Hej! ok  ", "Ok"),
])
def test_strip_greeting(inp, exp):
    assert _core("_strip_greeting")(_H(_re=re), inp) == exp


def test_strip_greeting_bad_harness():
    with pytest.raises(AttributeError):
        _core("_strip_greeting")(_H(), "x")


# ---------------------------------------------------------------- _models_map_target
def test_models_map_target_success():
    f = _core("_models_map_target")
    h = _H(resolve_model=lambda m: ("http://b/", "k", "real"))
    assert f(h, " prov/model-x ") == {"base": "http://b/", "key": "k", "model": "real",
                                       "provider": "prov", "requested": "prov/model-x"}


def test_models_map_target_negative():
    f = _core("_models_map_target")
    h = _H(resolve_model=lambda m: None)
    assert f(h, "prov/x") is None
    assert f(h, "noslash") is None
    assert f(h, "") is None
    assert f(h, None) is None


def test_models_map_target_resolver_error_swallowed_and_bad_harness():
    f = _core("_models_map_target")

    def boom(m):
        raise RuntimeError("x")
    assert f(_H(resolve_model=boom), "a/b") is None
    with pytest.raises(AttributeError):
        f(_H(), "a/b")


# ---------------------------------------------------------------- _provider_clear_cooldown
def test_provider_clear_cooldown_by_name_and_base():
    f = _core("_provider_clear_cooldown")
    d = {"p1|http://x": 1, "p10|y": 2, "other|http://host:1/v1": 3, "keep|z": 4}
    err = {"ts": 5.0, "msg": "boom"}
    h = _H(DEAD_UNTIL=d, _LAST_LLM_ERR=err)
    f(h, name="p1", base="http://host:1/")
    assert set(d) == {"p10|y", "keep|z"}
    assert err == {"ts": 0.0, "msg": ""}


def test_provider_clear_cooldown_no_args_keeps_entries_but_resets_err():
    f = _core("_provider_clear_cooldown")
    d = {"a|b": 1}
    err = {"ts": 9, "msg": "m"}
    f(_H(DEAD_UNTIL=d, _LAST_LLM_ERR=err))
    assert d == {"a|b": 1}
    assert err["ts"] == 0.0 and err["msg"] == ""


def test_provider_clear_cooldown_bad_err_object_and_harness():
    f = _core("_provider_clear_cooldown")
    d = {"a|b": 1}
    f(_H(DEAD_UNTIL=d, _LAST_LLM_ERR=None), name="a")
    assert d == {}
    with pytest.raises(AttributeError):
        f(_H(DEAD_UNTIL={}))


# ---------------------------------------------------------------- _model_same
ALIASES = {"sonnet": "claude-sonnet-5-5", "fast": "haiku"}


@pytest.mark.parametrize("a,b,exp", [
    ("sonnet", "claude-sonnet-5-5", True),
    ("A", "a", True),
    ("prov/claude-sonnet-5-5", "sonnet", True),
    ("haiku", "fast", True),
    ("gpt-4", "claude", False),
    ("", "a", False),
    ("a", None, False),
    (None, None, False),
])
def test_model_same(a, b, exp):
    assert _core("_model_same")(_H(MODEL_ALIASES=ALIASES), a, b) is exp


def test_model_same_bad_aliases_swallowed_and_missing_attr():
    f = _core("_model_same")
    assert f(_H(MODEL_ALIASES=None), "a", "b") is False
    with pytest.raises(AttributeError):
        f(_H(), "a", "b")


# ---------------------------------------------------------------- _tenant_fs_roots
def test_tenant_fs_roots(monkeypatch, tmp_path):
    f = _core("_tenant_fs_roots")
    extra1, extra2 = tmp_path / "e1", tmp_path / "e2"
    monkeypatch.setenv("GAMA_FS_EXTRA_ROOTS", os.pathsep.join([str(extra1), " ", str(extra2)]))
    monkeypatch.setenv("GAMA_WORKDIR", str(tmp_path))
    monkeypatch.delenv("GAMA_PROJECT_DIR", raising=False)
    r = f(_H(WORKDIR=str(tmp_path), os=os))
    assert isinstance(r, tuple)
    assert len(r) == len(set(r))
    assert os.path.realpath(str(tmp_path)) in r
    assert os.path.realpath("/tmp") in r
    assert os.path.realpath(str(extra1)) in r and os.path.realpath(str(extra2)) in r
    assert os.path.realpath(os.getcwd()) in r


def test_tenant_fs_roots_empty_workdir_skipped_and_bad_harness(monkeypatch):
    f = _core("_tenant_fs_roots")
    monkeypatch.delenv("GAMA_FS_EXTRA_ROOTS", raising=False)
    monkeypatch.delenv("GAMA_WORKDIR", raising=False)
    monkeypatch.delenv("GAMA_PROJECT_DIR", raising=False)
    r = f(_H(WORKDIR="", os=os))
    assert all(x for x in r)
    with pytest.raises(AttributeError):
        f(_H(os=os))


# ---------------------------------------------------------------- _exec_plan_fresh
class _Var:
    def __init__(self, v):
        self.v = v

    def get(self):
        return self.v


def test_exec_plan_fresh_cases():
    f = _core("_exec_plan_fresh")
    now = time.time()
    h = _H(_CUR_SID_V=_Var("s1"), _EXEC_PLAN={"s1": now - 10}, time=time)
    assert f(h) is True
    assert f(h, "s1") is True
    h2 = _H(_CUR_SID_V=_Var("s1"), _EXEC_PLAN={"s1": now - 1000, "s2": now - 5}, time=time)
    assert f(h2) is True          # any fresh session counts
    h3 = _H(_CUR_SID_V=_Var("s1"), _EXEC_PLAN={"s1": now - 1000}, time=time)
    assert f(h3) is False
    assert f(_H(_CUR_SID_V=_Var(None), _EXEC_PLAN={}, time=time)) is False


def test_exec_plan_fresh_boundary_and_errors():
    f = _core("_exec_plan_fresh")
    clock = types.SimpleNamespace(time=lambda: 1000.0)
    assert f(_H(_CUR_SID_V=_Var("a"), _EXEC_PLAN={"a": 700.0}, time=clock)) is False  # exactly 300s
    assert f(_H(_CUR_SID_V=_Var("a"), _EXEC_PLAN={"a": 701.0}, time=clock)) is True
    assert f(_H(_CUR_SID_V=_Var("a"), _EXEC_PLAN={"a": "bad"}, time=clock)) is False
    with pytest.raises(AttributeError):
        f(_H(_CUR_SID_V=_Var("a")))


# ---------------------------------------------------------------- _p2_did_work
def test_p2_did_work():
    f = _core("_p2_did_work")
    h = _H(_P2_WRITE_NAMES=("write_file", "edit"))
    assert f(h, {"trajectory": [{"tool": "write_file", "ok": True}]}) is True
    assert f(h, {"trajectory": [{"tool": "shell", "ok": 1}]}) is True
    assert f(h, {"trajectory": [{"tool": "test_run", "ok": True}]}) is True
    assert f(h, {"trajectory": [{"tool": "write_file", "ok": False}]}) is False
    assert f(h, {"trajectory": [{"tool": "read", "ok": True}, "junk", None]}) is False
    assert f(h, {}) is False
    assert f(h, None) is False
    assert f(h, {"trajectory": 5}) is False
    with pytest.raises(AttributeError):
        f(_H(), {})


# ---------------------------------------------------------------- _skills_import
def _fake_si(monkeypatch):
    calls = []
    m = types.ModuleType("gama_skills_import")
    m.scan = lambda: calls.append("scan") or {"ok": True, "found": 1}
    m.import_skills = lambda **kw: calls.append(kw) or {"ok": True, "kw": kw}
    monkeypatch.setitem(sys.modules, "gama_skills_import", m)
    return calls


def test_skills_import_scan_default(monkeypatch):
    calls = _fake_si(monkeypatch)
    f = _core("_skills_import")
    assert f(_H(_GAMA_AGENTS_DIR="/ag"), None) == {"ok": True, "found": 1}
    assert f(_H(_GAMA_AGENTS_DIR="/ag"), {"action": "SCAN"})["ok"] is True
    assert calls == ["scan", "scan"]


def test_skills_import_import_dry_run_and_apply(monkeypatch):
    calls = _fake_si(monkeypatch)
    f = _core("_skills_import")
    h = _H(_GAMA_AGENTS_DIR="/ag")
    f(h, {"action": "import"})
    f(h, {"action": "import", "apply": 1, "dest": "/d", "roots": ["/r"]})
    assert calls[0] == {"dest": "/ag/skills", "dry_run": True, "roots": None}
    assert calls[1] == {"dest": "/d", "dry_run": False, "roots": ["/r"]}


def test_skills_import_unknown_action_and_module_error(monkeypatch):
    _fake_si(monkeypatch)
    f = _core("_skills_import")
    r = f(_H(_GAMA_AGENTS_DIR="/ag"), {"action": "zzz"})
    assert r == {"ok": False, "err": "unknown action: zzz"}
    m = sys.modules["gama_skills_import"]

    def bad():
        raise RuntimeError("bad")
    m.scan = bad
    r = f(_H(_GAMA_AGENTS_DIR="/ag"), {})
    assert r["ok"] is False and r["err"] == "skills_import: bad"
    with pytest.raises(AttributeError):
        f(_H(), {})


# ---------------------------------------------------------------- _testgen_exec
def _tg_h(sandbox_ret, calls):
    return _H(_nt_run=lambda cmd, cwd, to, env_clean=False: calls.append(("nt", cmd, cwd, to, env_clean)) or "NT",
              _testgen_sandbox_run=lambda rp, outp, t: calls.append(("sb", rp, outp, t)) or sandbox_ret,
              os=os, sys=sys)


def test_testgen_exec_sandbox_success(monkeypatch):
    monkeypatch.delenv("GAMA_TESTGEN_SANDBOX", raising=False)
    calls = []
    r = _core("_testgen_exec")(_tg_h({"run": "RUN"}, calls), "rp", "/t/o.py", 30)
    assert r == ("RUN", True, None)
    assert calls == [("sb", "rp", "/t/o.py", 30)]


def test_testgen_exec_sandbox_fallback(monkeypatch):
    monkeypatch.delenv("GAMA_TESTGEN_SANDBOX", raising=False)
    calls = []
    r = _core("_testgen_exec")(_tg_h({"run": None, "fallback_reason": "no docker"}, calls), "rp", "/t/o.py", 500)
    assert r == ("NT", False, "no docker")
    nt = calls[1]
    assert nt[1][:3] == [sys.executable, "-m", "pytest"] and nt[1][-1] == "o.py"
    assert nt[2] == "/t" and nt[3] == 120 and nt[4] is True


def test_testgen_exec_default_reason_and_sandbox_disabled(monkeypatch):
    f = _core("_testgen_exec")
    monkeypatch.delenv("GAMA_TESTGEN_SANDBOX", raising=False)
    calls = []
    assert f(_tg_h({}, calls), "rp", "o.py", 5)[1:] == (False, "sandbox nedostupan")
    assert calls[1][2] is None and calls[1][3] == 20   # no dirname, min timeout 20
    monkeypatch.setenv("GAMA_TESTGEN_SANDBOX", "off")
    calls = []
    r = f(_tg_h({"run": "X"}, calls), "rp", "/t/o.py", 0)
    assert r == ("NT", False, "GAMA_TESTGEN_SANDBOX=0")
    assert all(c[0] != "sb" for c in calls) and calls[0][3] == 120


def test_testgen_exec_bad_harness():
    with pytest.raises(AttributeError):
        _core("_testgen_exec")(_H(os=os, sys=sys), "a", "b", 1)


# ---------------------------------------------------------------- _code_steps_limit
@pytest.mark.parametrize("ms,cap,exp", [
    (5, 40, 5), (15, 40, 15), (16, 40, 40), (0, 40, 40), (None, 40, 40),
    (100, 40, 40), (100, 200, 100), (30, 200, 40), ("abc", 40, 40),
    (0, None, 40), (0, "x", 40), (0, 20, 20),
])
def test_code_steps_limit(ms, cap, exp):
    assert _core("_code_steps_limit")(_H(), ms, cap) == exp


def test_code_steps_limit_default_cap():
    assert _core("_code_steps_limit")(_H(), 70) == 40


# ---------------------------------------------------------------- _is_data_question
@pytest.mark.parametrize("t,exp", [
    ("Koliko kupaca imamo u bazi?", True),
    ("prikaži fakture za januar", True),
    ("top 5 dug po kupcu", True),
    ("koliko kupaca ima na workstation", False),
    ("klikni na fakture", False),
    ("koliko je sati", False),
    ("kupci i fakture", False),
    ("", False),
    (None, False),
])
def test_is_data_question(t, exp):
    assert _core("_is_data_question")(_H(_re=re), t) is exp


def test_is_data_question_bad_harness():
    with pytest.raises(AttributeError):
        _core("_is_data_question")(_H(), "x")


# ---------------------------------------------------------------- _deliverable_candidates
def test_deliverable_candidates_extract_dedupe():
    f = _core("_deliverable_candidates")
    t = "napravi out/a.csv i /tmp/x/b.json, opet out/a.csv, docs/README.md i src/m.py."
    assert f(_H(_re=re), t) == ["out/a.csv", "/tmp/x/b.json", "src/m.py"]


def test_deliverable_candidates_none_and_no_dir_and_cap():
    f = _core("_deliverable_candidates")
    assert f(_H(_re=re), "") == []
    assert f(_H(_re=re), None) == []
    assert f(_H(_re=re), "file.csv bez direktorija") == []
    many = " ".join("d/f%d.txt" % i for i in range(12))
    assert f(_H(_re=re), many) == ["d/f%d.txt" % i for i in range(8)]


def test_deliverable_candidates_bad_harness():
    with pytest.raises(AttributeError):
        _core("_deliverable_candidates")(_H(), "a/b.py")


# ---------------------------------------------------------------- _eg_hc_text
def test_eg_hc_text_nested_out():
    f = _core("_eg_hc_text")
    seen = {}

    def hc(node, cmd, timeout=None):
        seen["a"] = (node, cmd, timeout)
        return {"out": {"out": {"out": "deep"}}, "err": None}
    assert f(_H(fleet_hc=hc), "n", "c") == ("deep", "")
    assert seen["a"] == ("n", "c", 25)
    assert f(_H(fleet_hc=hc), "n", "c", 7)[0] == "deep" and seen["a"][2] == 7


def test_eg_hc_text_variants_and_errors():
    f = _core("_eg_hc_text")
    assert f(_H(fleet_hc=lambda n, c, timeout=0: {"out": "t", "err": "e"}), "n", "c") == ("t", "e")
    assert f(_H(fleet_hc=lambda n, c, timeout=0: None), "n", "c") == ("", "")
    assert f(_H(fleet_hc=lambda n, c, timeout=0: {"out": None}), "n", "c") == ("", "")

    def boom(n, c, timeout=0):
        raise RuntimeError
    assert f(_H(fleet_hc=boom), "n", "c") == ("", "hc greska")
    with pytest.raises(AttributeError):
        f(_H(), "n", "c")


# ---------------------------------------------------------------- _is_mail_draft_req
def _mail_h():
    return _H(_DRAFT_NOSEND_RE=re.compile(r"\bne\s+salj\w*|\bsamo\s+draft"),
              _DRAFT_NOUN_RE=re.compile(r"\b(mail|mejl|email)\b"),
              _DRAFT_VERB_RE=re.compile(r"\b(napisi|pripremi|draft)\b"),
              _folda=lambda s: s, _re=re)


@pytest.mark.parametrize("t,exp", [
    ("napisi mail za kupca", True),
    ("pripremi follow up", True),
    ("napisi mail i posalji", False),
    ("napisi mail i pošalji, samo draft", True),
    ("mail za kupca", False),
    ("napisi nesto", False),
    ("", False),
    (None, False),
])
def test_is_mail_draft_req(t, exp):
    assert _core("_is_mail_draft_req")(_mail_h(), t) is exp


def test_is_mail_draft_req_bad_harness():
    with pytest.raises(AttributeError):
        _core("_is_mail_draft_req")(_H(), "x")


# ---------------------------------------------------------------- _fmt_uptime
@pytest.mark.parametrize("s,exp", [
    (0, "0m 0s"), (59, "0m 59s"), (61, "1m 1s"), (3600, "1h 0m"), (3725, "1h 2m"),
    (86400, "1d 0h 0m"), (90061, "1d 1h 1m"), (-5, "0m 0s"), ("120", "2m 0s"), (12.9, "0m 12s"),
    (None, "?"), ("x", "?"),
])
def test_fmt_uptime(s, exp):
    assert _core("_fmt_uptime")(None, s) == exp


# ---------------------------------------------------------------- _read_limited_text
def test_read_limited_text_decodes_raw():
    f = _core("_read_limited_text")
    seen = {}

    def rlb(r, mb):
        seen["mb"] = mb
        return b"abc", True

    def dec(raw, ct, truncated=False):
        seen["d"] = (raw, ct, truncated)
        return "DECODED"
    r = types.SimpleNamespace(headers={"content-type": "text/html"}, text="t")
    h = _H(_decode_body=dec, _read_limited_bytes=rlb)
    assert f(h, r) == "DECODED"
    assert seen["d"] == (b"abc", "text/html", True) and seen["mb"] == 600 * 1024
    f(h, r, max_bytes=10)
    assert seen["mb"] == 10


def test_read_limited_text_no_headers_and_fallback_text():
    f = _core("_read_limited_text")
    seen = {}

    def dec(raw, ct, truncated=False):
        seen["ct"] = ct
        return "D"
    h = _H(_decode_body=dec, _read_limited_bytes=lambda r, m: (b"x", False))
    assert f(h, object()) == "D"
    assert seen["ct"] == ""
    h2 = _H(_decode_body=None, _read_limited_bytes=lambda r, m: (b"", False))
    assert f(h2, types.SimpleNamespace(text="abcdefgh"), max_bytes=3) == "abc"
    assert f(h2, object()) == ""
    with pytest.raises(AttributeError):
        f(_H(_decode_body=None), object())


# ---------------------------------------------------------------- _fastpath_blocked
def _fp_h():
    return _H(_FASTPATH_ACTION_RE=re.compile(r"\b(obrisi|posalji)\b"),
              _FASTPATH_COMPOUND_RE=re.compile(r"\bgoogle i\b"),
              _FASTPATH_CONJ_RE=re.compile(r"\bi zatim\b"),
              _FASTPATH_INTERNAL_RE=re.compile(r"\bnasa baza\b"),
              _folda=lambda s: s)


@pytest.mark.parametrize("t,internal,exp", [
    ("", True, True),
    (None, False, True),
    ("kakvo je vrijeme", True, False),
    ("nasa baza kupaca", True, True),
    ("nasa baza kupaca", False, False),
    ("trazi google i uporedi", False, True),
    ("nadji i zatim obrisi", False, True),
    ("nadji i zatim citaj", False, False),
    ("obrisi samo", False, False),
])
def test_fastpath_blocked(t, internal, exp):
    assert _core("_fastpath_blocked")(_fp_h(), t, internal) is exp


def test_fastpath_blocked_default_internal_and_bad_harness():
    assert _core("_fastpath_blocked")(_fp_h(), "nasa baza") is True
    with pytest.raises(AttributeError):
        _core("_fastpath_blocked")(_H(), "x")


# ---------------------------------------------------------------- _sess_export_html
def test_sess_export_html_failed_export_passthrough():
    f = _core("_sess_export_html")
    bad = {"ok": False, "err": "nosess"}
    h = _H(_export_scrub_deep=lambda x: x, _sess_export=lambda sid: bad)
    assert f(h, "s") is bad


def test_sess_export_html_uses_exporter(monkeypatch):
    f = _core("_sess_export_html")
    got = {}
    m = types.ModuleType("gama_export_html")

    def exp(ex, title=None):
        got.update(ex=ex, title=title)
        return {"ok": True, "html": "<p>"}
    m.export_html = exp
    monkeypatch.setitem(sys.modules, "gama_export_html", m)
    h = _H(_export_scrub_deep=lambda x: ["scrubbed"] + list(x),
           _sess_export=lambda sid: {"ok": True, "session": ["m1"], "sid": sid})
    assert f(h, "s1", title="T") == {"ok": True, "html": "<p>"}
    assert got["title"] == "T"
    assert got["ex"]["messages"] == ["scrubbed", "m1"] and got["ex"]["sid"] == "s1"
    h2 = _H(_export_scrub_deep=lambda x: x, _sess_export=lambda sid: {"ok": True, "messages": ["z"]})
    f(h2, "s")
    assert got["ex"]["messages"] == ["z"] and got["title"] is None


def test_sess_export_html_exporter_error_and_bad_harness(monkeypatch):
    f = _core("_sess_export_html")
    m = types.ModuleType("gama_export_html")

    def boom(ex, title=None):
        raise ValueError("kaput")
    m.export_html = boom
    monkeypatch.setitem(sys.modules, "gama_export_html", m)
    h = _H(_export_scrub_deep=lambda x: x, _sess_export=lambda sid: {"ok": True, "session": []})
    assert f(h, "s") == {"ok": False, "err": "html export: kaput"}
    with pytest.raises(AttributeError):
        f(_H(_export_scrub_deep=lambda x: x), "s")


# ---------------------------------------------------------------- _model_health_cache_get
def _mh(cache, ttl, now=1000.0):
    return _H(_MODEL_HEALTH_CACHE=cache, _MODEL_HEALTH_LOCK=threading.Lock(),
              _model_health_ttl=lambda: ttl, time=types.SimpleNamespace(time=lambda: now))


def test_model_health_cache_get_hit_returns_copy():
    f = _core("_model_health_cache_get")
    e = {"t": 990.0, "status": "ok"}
    r = f(_mh({"m": e}, 60), "m")
    assert r == e and r is not e


def test_model_health_cache_get_expiry_and_ttl_zero():
    f = _core("_model_health_cache_get")
    assert f(_mh({"m": {"t": 900.0}}, 60), "m") is None
    assert f(_mh({"m": {"t": 940.0}}, 60), "m") is None        # boundary: >= ttl expires
    assert f(_mh({"m": {"t": 1.0}}, 0), "m") == {"t": 1.0}      # ttl 0 -> never expires


def test_model_health_cache_get_missing_nondict_errors():
    f = _core("_model_health_cache_get")
    assert f(_mh({}, 60), "m") is None
    assert f(_mh({"m": "str"}, 60), "m") is None
    assert f(_mh({"m": {"t": 1}}, None), "m") is None    # TypeError swallowed
    assert f(_mh({"5": {"t": 999.0}}, 60), 5) == {"t": 999.0}   # mid stringified
    with pytest.raises(AttributeError):
        f(_H(_MODEL_HEALTH_CACHE={}), "m")


# ---------------------------------------------------------------- _chat_deadline_fire
def _cd_h(dl, logs, stops=None):
    return _H(_CHAT_DL=dl, _CHAT_DL_LOCK=threading.Lock(), _STOP_FLAGS=stops if stops is not None else {},
              _STOP_FLAGS_LOCK=threading.Lock(), log=lambda *a: logs.append(a),
              time=types.SimpleNamespace(time=lambda: 42.0))


def test_chat_deadline_fire_sets_stop_flag():
    f = _core("_chat_deadline_fire")
    dl, logs, stops = {"sid1": ["n1", object(), False]}, [], {}
    f(_cd_h(dl, logs, stops), "sid1", "n1", 12.4)
    assert dl["sid1"][2] is True
    assert stops == {"sid1": 42.0}
    assert logs and "CHAT_DEADLINE_V1" in logs[0][0] and logs[0][1] == "warn"


def test_chat_deadline_fire_stale_nonce_or_missing():
    f = _core("_chat_deadline_fire")
    dl, logs, stops = {"s": ["new", None, False]}, [], {}
    f(_cd_h(dl, logs, stops), "s", "old", 1)
    f(_cd_h(dl, logs, stops), "other", "x", 1)
    assert stops == {} and logs == [] and dl["s"][2] is False


def test_chat_deadline_fire_errors_swallowed_and_bad_harness():
    f = _core("_chat_deadline_fire")
    f(_cd_h({"s": ["n", None, False]}, [], {}), "s", "n", "notnum")   # %.0f on str -> swallowed
    with pytest.raises(AttributeError):
        f(_H(_CHAT_DL={}), "s", "n", 1)


# ---------------------------------------------------------------- _ans_key
def _ak_h(profile="code", wf="W"):
    import hashlib

    def prof():
        if isinstance(profile, Exception):
            raise profile
        return profile
    return _H(_profile=prof, _re=re, _workdir_fp=lambda t: wf, hashlib=hashlib)


def test_ans_key_format_with_and_without_sid():
    import hashlib
    f = _core("_ans_key")
    t = "  Hello   World \n"
    md = hashlib.md5(t.encode()).hexdigest()[:12]
    assert f(_ak_h(), t) == "p:code|h:%s|w:W|hello world" % md
    assert f(_ak_h("p2"), t, sid="S1") == "S1|p:p2|h:%s|w:W|hello world" % md


def test_ans_key_profile_error_default_and_truncate():
    f = _core("_ans_key")
    assert f(_ak_h(RuntimeError()), "x").startswith("p:code|")
    k = f(_ak_h(), "a" * 500)
    assert k.endswith("|" + "a" * 200)
    assert f(_ak_h(), None).endswith("|")
    assert f(_ak_h(), "Q") != f(_ak_h(), "q")   # hash differs on case, normalized tail same
    assert f(_ak_h(), "Q").split("|")[-1] == f(_ak_h(), "q").split("|")[-1]


def test_ans_key_bad_harness():
    with pytest.raises(AttributeError):
        _core("_ans_key")(_H(_profile=lambda: "c", _re=re), "x")


# ---------------------------------------------------------------- _cmd_target
@pytest.mark.parametrize("cmd,exp", [
    ("echo hi > out.txt", "out.txt"),
    ("echo hi >> 'log.txt'; ls", "log.txt"),
    ("cat a | tee -a /tmp/x.log", "/tmp/x.log"),
    ("cat a | tee b.txt", "b.txt"),
    ("sed -i s/a/b/ file.py", "file.py"),
    ("cp src.txt dst.txt", "dst.txt"),
    ("mv a.txt \"b.txt\"", "b.txt"),
    ("ls -la", ""),
    ("", ""),
    (None, ""),
])
def test_cmd_target(cmd, exp):
    assert _core("_cmd_target")(_H(_re=re), cmd) == exp


def test_cmd_target_bad_harness():
    with pytest.raises(AttributeError):
        _core("_cmd_target")(_H(), "x")
