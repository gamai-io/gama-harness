"""Batch 131 group A: wrapper forwarding (static AST) and package behavior with fakes.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import inspect
import json
import os
import re
import sys
import threading
import types
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_TREE = ast.parse((ROOT / "gama_harness.py").read_text(encoding="utf-8"))
NODEF = inspect.Parameter.empty

SPEC = {
    "_pr_review": ("gama_core.validation.pr_review", [("args", NODEF)]),
    "_code_search_hybrid": ("gama_core.tools.code_search_hybrid", [("args", NODEF)]),
    "_subagent_hist_load": ("gama_core.sessions.subagent_hist_load", []),
    "_say_align_ok": ("gama_core.validation.say_align_ok", [("say", NODEF), ("ok", NODEF), ("note", "")]),
    "_code_paths_from": ("gama_core.tools.code_paths_from", [("text", NODEF), ("traj", None)]),
    "_taint_mark": ("gama_core.security.taint_mark", [("sid", NODEF), ("tool", NODEF), ("text", NODEF)]),
    "_plan_n_wanted": ("gama_core.agent.plan_n_wanted", [("txt", NODEF)]),
    "_ref_session_value": ("gama_core.memory.ref_session_value", [("hist", NODEF)]),
    "_codegen_should": ("gama_core.agent.codegen_should", [("text", NODEF)]),
    "try_fast_repomap": ("gama_core.fastpath.try_fast_repomap", [("text", NODEF)]),
    "_localize_mcp_result": ("gama_core.mcp.localize_mcp_result", [("r", NODEF)]),
    "_describe_node_windows": ("gama_core.tools.describe_node_windows", [("node", NODEF)]),
    "_ponuda_ctx_items": ("gama_core.business.ponuda_ctx_items", [("sid", NODEF), ("qty_override", None)]),
    "_has_dsml": ("gama_core.text.has_dsml", [("s", NODEF)]),
    "_parse_args": ("gama_core.text.parse_args", [("raw", NODEF)]),
}


def _core(name):
    return getattr(import_module(SPEC[name][0]), name)


def _wrapper(name):
    for n in HARNESS_TREE.body:
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return n
    raise AssertionError("wrapper missing: " + name)


def _ns(**kw):
    return types.SimpleNamespace(**kw)


# ---------- wrappers / signatures ----------

@pytest.mark.parametrize("name", list(SPEC))
def test_wrapper_signature_defaults_and_forwarding(name):
    fn = _wrapper(name)
    params = SPEC[name][1]
    a = fn.args
    names = [x.arg for x in a.args]
    assert names == [p for p, _ in params]
    defaults = [None] * (len(names) - len(a.defaults)) + list(a.defaults)
    for (pn, pd), d in zip(params, defaults):
        if pd is NODEF:
            assert d is None
        else:
            assert ast.literal_eval(d) == pd
    rets = [x for x in ast.walk(fn) if isinstance(x, ast.Return)]
    assert len(rets) == 1 and isinstance(rets[0].value, ast.Call)
    call = rets[0].value
    assert ast.unparse(call.func) == name + "_core"
    assert ast.unparse(call.args[0]) == "sys.modules[__name__]"


@pytest.mark.parametrize("name", list(SPEC))
def test_core_signature_harness_first(name):
    sig = inspect.signature(_core(name))
    ps = list(sig.parameters.values())
    assert ps[0].name == "harness"
    assert [(p.name, p.default) for p in ps[1:]] == SPEC[name][1]


@pytest.mark.parametrize("name", list(SPEC))
def test_wrapper_imports_core_module(name):
    mod = SPEC[name][0]
    assert any(isinstance(n, ast.ImportFrom) and n.module == mod
               and any(a.name == name for a in n.names) for n in ast.walk(HARNESS_TREE))


EAGER = {
    "_code_search_hybrid": ({"query": "x"},),
    "_subagent_hist_load": (),
    "_say_align_ok": ("s", True),
    "_code_paths_from": ("/a",),
    "_taint_mark": ("s", "web", "t"),
    "_plan_n_wanted": ("x",),
    "_ref_session_value": ([],),
    "_codegen_should": ("x",),
    "try_fast_repomap": ("x",),
    "_localize_mcp_result": ({},),
    "_describe_node_windows": ("n",),
    "_ponuda_ctx_items": ("s",),
    "_has_dsml": ("x",),
    "_parse_args": ("{}",),
}


@pytest.mark.parametrize("name", list(EAGER))
def test_bad_harness_raises_attribute_error(name):
    with pytest.raises(AttributeError):
        _core(name)(_ns(), *EAGER[name])


# ---------- _pr_review (harness unused; gama_pr faked) ----------

@pytest.fixture
def fake_pr(monkeypatch):
    calls = []
    m = types.ModuleType("gama_pr")
    m.collect = lambda repo, pr=None, base=None: calls.append(("collect", repo, pr, base)) or {"ok": True, "k": "c"}
    m.review = lambda repo, pr=None, base=None, run_tests=False: calls.append(("review", repo, pr, base, run_tests)) or {"ok": True, "k": "r"}
    m.post = lambda repo, pr, body, confirm=False: calls.append(("post", repo, pr, body, confirm)) or {"ok": True, "k": "p"}
    monkeypatch.setitem(sys.modules, "gama_pr", m)
    return calls


def test_pr_review_default_action_is_review(fake_pr):
    r = _core("_pr_review")(_ns(), None)
    assert r["k"] == "r"
    assert fake_pr == [("review", ".", None, None, False)]


def test_pr_review_collect_and_post(fake_pr):
    f = _core("_pr_review")
    assert f(_ns(), {"action": "COLLECT", "repo": "/r", "pr": 3, "base": "main"})["k"] == "c"
    assert f(_ns(), {"action": "post", "pr": 3, "body": "hi", "confirm": 1})["k"] == "p"
    assert fake_pr[0] == ("collect", "/r", 3, "main")
    assert fake_pr[1] == ("post", ".", 3, "hi", True)


def test_pr_review_run_tests_flag(fake_pr):
    _core("_pr_review")(_ns(), {"run_tests": "yes"})
    assert fake_pr[0][-1] is True


def test_pr_review_unknown_action(fake_pr):
    r = _core("_pr_review")(_ns(), {"action": "zzz"})
    assert r == {"ok": False, "err": "unknown action: zzz"}


def test_pr_review_exception_truncated(monkeypatch):
    m = types.ModuleType("gama_pr")

    def boom(*a, **k):
        raise RuntimeError("x" * 500)
    m.review = boom
    monkeypatch.setitem(sys.modules, "gama_pr", m)
    r = _core("_pr_review")(_ns(), {})
    assert r["ok"] is False and r["err"].startswith("pr_review: ")
    assert len(r["err"]) == len("pr_review: ") + 200


# ---------- _code_search_hybrid ----------

def _csh_harness(ext=False, env=None):
    return _ns(WORKDIR="/wd", _cwd_effective=lambda: "/cwd", _external_profile=lambda: ext,
               os=_ns(environ=env or {}))


@pytest.fixture
def fake_rh(monkeypatch):
    calls = []
    m = types.ModuleType("gama_rag_hybrid")
    m.search = lambda q, k=10, path=None: calls.append((q, k, path)) or {"ok": True, "hits": []}
    monkeypatch.setitem(sys.modules, "gama_rag_hybrid", m)
    return calls


def test_csh_empty_query(fake_rh):
    r = _core("_code_search_hybrid")(_csh_harness(), {"query": "  "})
    assert r["ok"] is False and "query" in r["err"]
    assert fake_rh == []


def test_csh_none_args(fake_rh):
    assert _core("_code_search_hybrid")(_csh_harness(), None)["ok"] is False


def test_csh_defaults_workdir_and_k(fake_rh):
    _core("_code_search_hybrid")(_csh_harness(), {"q": "foo"})
    assert fake_rh == [("foo", 10, "/wd")]


def test_csh_env_workdir_and_bad_k(fake_rh):
    _core("_code_search_hybrid")(_csh_harness(env={"GAMA_WORKDIR": "/e"}), {"query": "f", "k": "abc"})
    assert fake_rh == [("f", 10, "/e")]


def test_csh_external_profile_uses_cwd(fake_rh):
    _core("_code_search_hybrid")(_csh_harness(ext=True), {"query": "f", "k": "3"})
    assert fake_rh == [("f", 3, "/cwd")]


def test_csh_explicit_path(fake_rh):
    _core("_code_search_hybrid")(_csh_harness(), {"query": "f", "path": "/p"})
    assert fake_rh[0][2] == "/p"


def test_csh_search_error(monkeypatch):
    m = types.ModuleType("gama_rag_hybrid")

    def boom(*a, **k):
        raise ValueError("bad")
    m.search = boom
    monkeypatch.setitem(sys.modules, "gama_rag_hybrid", m)
    r = _core("_code_search_hybrid")(_csh_harness(), {"query": "f"})
    assert r == {"ok": False, "err": "code_search_hybrid: bad"}


# ---------- _subagent_hist_load ----------

def _sh(tmp_path, content=None, loaded=False):
    f = tmp_path / "hist.json"
    if content is not None:
        f.write_text(content, encoding="utf-8")
    return _ns(_SUBAGENT_HIST={}, _SUBAGENT_HIST_FILE=str(f), _SUBAGENT_HIST_LOADED=[loaded],
               _SUBAGENT_HIST_LOCK=threading.Lock(), json=json, os=os)


def test_hist_load_reads_file(tmp_path):
    h = _sh(tmp_path, '{"a": 1}')
    r = _core("_subagent_hist_load")(h)
    assert r is h._SUBAGENT_HIST and r == {"a": 1}
    assert h._SUBAGENT_HIST_LOADED == [True]


def test_hist_load_already_loaded_skips(tmp_path):
    h = _sh(tmp_path, '{"a": 1}', loaded=True)
    assert _core("_subagent_hist_load")(h) == {}


def test_hist_load_missing_file(tmp_path):
    h = _sh(tmp_path)
    assert _core("_subagent_hist_load")(h) == {}
    assert h._SUBAGENT_HIST_LOADED == [True]


def test_hist_load_bad_json_and_non_dict(tmp_path):
    h = _sh(tmp_path, "{nope")
    assert _core("_subagent_hist_load")(h) == {}
    assert h._SUBAGENT_HIST_LOADED == [True]
    h2 = _sh(tmp_path, "[1,2]")
    assert _core("_subagent_hist_load")(h2) == {}


def test_hist_load_once(tmp_path):
    h = _sh(tmp_path, '{"a": 1}')
    _core("_subagent_hist_load")(h)
    (tmp_path / "hist.json").write_text('{"b": 2}', encoding="utf-8")
    assert _core("_subagent_hist_load")(h) == {"a": 1}


# ---------- _say_align_ok ----------

def _re_h():
    return _ns(re=re)


def test_say_align_prefixes_correction():
    r = _core("_say_align_ok")(_re_h(), "Nisam zavrsio posao", True)
    assert r.startswith("**Ispravka poslije provjere:**")
    assert r.endswith("Nisam zavrsio posao")
    assert "prosla" in r


def test_say_align_custom_note_and_variants():
    f = _core("_say_align_ok")
    assert "MOJ" in f(_re_h(), "Nije gotovo", True, note="MOJ")
    assert f(_re_h(), "Ne mogu da zavrsim", True).startswith("**Ispravka")


def test_say_align_unchanged_cases():
    f = _core("_say_align_ok")
    assert f(_re_h(), "Nisam zavrsio", False) == "Nisam zavrsio"
    assert f(_re_h(), "Sve gotovo", True) == "Sve gotovo"
    assert f(_re_h(), "", True) == ""
    assert f(_re_h(), None, True) is None


def test_say_align_only_head_checked_and_cap():
    f = _core("_say_align_ok")
    assert f(_re_h(), "x" * 300 + "nisam zavrsio", True) == "x" * 300 + "nisam zavrsio"
    assert len(f(_re_h(), "nisam zavrsio " + "y" * 9000, True)) == 6000


# ---------- _code_paths_from ----------

def _re2():
    return _ns(_re=re)


def test_code_paths_from_text():
    r = _core("_code_paths_from")(_re2(), "see /a/b.py, and /c/d; also /a/b.py")
    assert r == ["/a/b.py", "/c/d"]


def test_code_paths_from_ignores_urls_and_empty():
    f = _core("_code_paths_from")
    assert f(_re2(), "http://x.com/a") == []
    assert f(_re2(), None) == []
    assert f(_re2(), "") == []


def test_code_paths_from_traj():
    traj = [{"args": {"path": "/p1", "file": "rel", "cwd": "/p2"}}, {"args": None}, {"args": {"src": 5, "dst": "/p1"}}]
    assert _core("_code_paths_from")(_re2(), "", traj) == ["/p1", "/p2"]


def test_code_paths_from_cap_20():
    txt = " ".join("/p%d" % i for i in range(30))
    assert len(_core("_code_paths_from")(_re2(), txt)) == 20


def test_code_paths_from_bad_traj_swallowed():
    assert _core("_code_paths_from")(_re2(), "/a", [object()]) == []


# ---------- _taint_mark ----------

def _th():
    return _ns(_TAINT={}, _TAINT_LOCK=threading.Lock(), time=_ns(time=lambda: 42.0))


def test_taint_mark_records():
    h = _th()
    _core("_taint_mark")(h, "s1", "web", "t")
    assert h._TAINT == {"s1": {"ts": 42.0, "src": ["web"]}}


def test_taint_mark_dedup_and_cap_six():
    h = _th()
    f = _core("_taint_mark")
    f(h, "s", "a", "")
    f(h, "s", "a", "")
    assert h._TAINT["s"]["src"] == ["a"]
    for t in "bcdefgh":
        f(h, "s", t, "")
    assert h._TAINT["s"]["src"] == list("cdefgh")


def test_taint_mark_empty_sid_noop():
    h = _th()
    _core("_taint_mark")(h, "", "web", "")
    _core("_taint_mark")(h, None, "web", "")
    assert h._TAINT == {}


def test_taint_mark_prunes_over_500():
    h = _th()
    for i in range(501):
        h._TAINT["k%d" % i] = {"ts": 0, "src": []}
    _core("_taint_mark")(h, "new", "x", "")
    assert len(h._TAINT) == 501 + 1 - 200
    assert "new" in h._TAINT and "k0" not in h._TAINT


# ---------- _plan_n_wanted ----------

def _ph():
    return _ns(_folda=lambda s: s, _re=re)


@pytest.mark.parametrize("txt,exp", [
    ("napravi plan u 5 koraka", 5),
    ("exactly 7 steps please", 7),
    ("tacno 3 numerisana koraka", 3),
    ("10 numbered steps", 10),
    ("in 2 steps", 2),
    ("u 1 koraka", None),
    ("u 21 koraka", None),
    ("u 20 koraka", 20),
    ("nema brojeva", None),
    ("", None),
    (None, None),
])
def test_plan_n_wanted(txt, exp):
    assert _core("_plan_n_wanted")(_ph(), txt) == exp


def test_plan_n_wanted_folda_error_returns_none():
    def boom(s):
        raise RuntimeError
    assert _core("_plan_n_wanted")(_ns(_folda=boom, _re=re), "u 5 koraka") is None


# ---------- _ref_session_value ----------

def test_ref_session_value_last_user_with_value():
    h = _ns(_ref_value_from=lambda c: c[4:] if c.startswith("ref=") else None)
    hist = [{"role": "user", "content": "ref=A"}, {"role": "assistant", "content": "ref=X"},
            {"role": "user", "content": "hello"}, {"role": "user", "content": "ref=B"},
            {"role": "user", "content": "nothing"}]
    assert _core("_ref_session_value")(h, hist) == "B"


def test_ref_session_value_none_cases():
    h = _ns(_ref_value_from=lambda c: None)
    f = _core("_ref_session_value")
    assert f(h, None) is None
    assert f(h, []) is None
    assert f(h, [{"role": "user", "content": "x"}]) is None
    assert f(h, 5) is None  # list(5) fails -> []


def test_ref_session_value_skips_non_dict_and_empty_content():
    seen = []
    h = _ns(_ref_value_from=lambda c: seen.append(c) or None)
    _core("_ref_session_value")(h, ["str", {"role": "user", "content": None}])
    assert seen == [""]


# ---------- _codegen_should ----------

def _cg(multi=False, complex_=False):
    return _ns(_CODEGEN_RE=re.compile(r"(?i)napi[sš]i"), _is_multistep=lambda t: multi,
               _plan_is_complex=lambda t: complex_, _re=re)


def test_codegen_plain_true():
    assert _core("_codegen_should")(_cg(), "napisi funkciju za sabiranje") is True


def test_codegen_no_match_and_too_long():
    f = _core("_codegen_should")
    assert f(_cg(), "zdravo") is False
    assert f(_cg(), "napisi " + "x" * 200) is False
    assert f(_cg(), None) is False


def test_codegen_run_keywords_force_true():
    assert _core("_codegen_should")(_cg(complex_=True), "napisi funkciju i pokreni je") is True


def test_codegen_existing_project_false():
    assert _core("_codegen_should")(_cg(), "napisi nesto u projekat") is False


def test_codegen_complex_and_multistep():
    f = _core("_codegen_should")
    assert f(_cg(complex_=True), "napisi klasu") is False
    assert f(_cg(multi=True), "napisi klasu") is False
    assert f(_cg(multi=True), "napisi klasu i primjer") is True


def test_codegen_exception_false():
    def boom(t):
        raise RuntimeError
    h = _cg()
    h._plan_is_complex = boom
    assert _core("_codegen_should")(h, "napisi klasu") is False


# ---------- try_fast_repomap ----------

def _rm(result=None, exc=None):
    calls = []

    def repomap(path, q, n):
        calls.append((path, q, n))
        if exc:
            raise exc
        return result
    return _ns(WORKDIR="/wd", _folda=lambda s: s, _re=re, repomap=repomap), calls


def test_repomap_success_with_path():
    h, calls = _rm({"ok": True, "root": "/r", "files": 3, "map": "MAP"})
    r = _core("try_fast_repomap")(h, "mapa koda foldera /srv/app.")
    assert calls == [("/srv/app", "", 20)]
    assert r["fastpath"] == "repomap" and r["engine"] == "code" and r["steps"] == 1 and r["ok"] is True
    assert "**Code map: /r** (3 files)" in r["say"] and "MAP" in r["say"]


def test_repomap_default_workdir_and_truncation():
    h, calls = _rm({"ok": True, "root": "/r", "files": 1, "map": "m" * 9000})
    r = _core("try_fast_repomap")(h, "repomap projekt")
    assert calls[0][0] == "/wd"
    assert len(r["say"]) < 6200


@pytest.mark.parametrize("txt", ["", None, "zdravo svijete", "mapa nesto drugo"])
def test_repomap_not_matching(txt):
    h, calls = _rm({"ok": True})
    assert _core("try_fast_repomap")(h, txt) is None
    assert calls == []


def test_repomap_failure_modes():
    f = _core("try_fast_repomap")
    assert f(_rm({"ok": False})[0], "mapa koda") is None
    assert f(_rm("notdict")[0], "mapa koda") is None
    assert f(_rm(exc=RuntimeError("x"))[0], "mapa koda") is None


# ---------- _localize_mcp_result ----------

def _lh(pull=None, exists=False):
    calls = []

    def pr(node, v):
        calls.append((node, v))
        return pull(node) if pull else None
    return _ns(_pull_remote=pr, os=_ns(path=_ns(exists=lambda p: exists))), calls


def test_localize_non_dict_passthrough():
    h, _ = _lh()
    assert _core("_localize_mcp_result")(h, "x") == "x"
    assert _core("_localize_mcp_result")(h, None) is None


def test_localize_pulls_remote():
    h, calls = _lh(pull=lambda n: "/out/a.mp3" if n == "vast" else None)
    r = _core("_localize_mcp_result")(h, {"path": "/remote/a.mp3"})
    assert [c[0] for c in calls] == ["remote1", "vast", "remote1", "vast"]  # path sets download, then download key localized again
    assert r["file"] == "/out/a.mp3"
    assert r["file_marker"] == "[FILE: /out/a.mp3]"
    assert r["download"] == "/download?path=/out/a.mp3"


def test_localize_no_pull_when_exists_or_wrong_ext_or_relative():
    f = _core("_localize_mcp_result")
    h, calls = _lh(pull=lambda n: "/x", exists=True)
    f(h, {"file": "/a.png"})
    h2, calls2 = _lh(pull=lambda n: "/x")
    f(h2, {"file": "/a.txt", "path": "rel.png", "download": 5})
    assert calls == [] and calls2 == []


def test_localize_all_nodes_fail_leaves_dict():
    h, calls = _lh(pull=lambda n: None)
    r = _core("_localize_mcp_result")(h, {"file": "/a.pdf"})
    assert len(calls) == 3 and r == {"file": "/a.pdf"}


# ---------- _describe_node_windows ----------

def _dn(ret=None, exc=None):
    calls = []

    def hc(node, cmd, timeout=None):
        calls.append((node, cmd, timeout))
        if exc:
            raise exc
        return ret
    return _ns(fleet_hc=hc), calls


def test_describe_windows_list():
    h, calls = _dn({"out": {"windows": ["A", " ", "", None, " B "]}})
    assert _core("_describe_node_windows")(h, "n1") == "A; B"
    assert calls == [("n1", "windows", 10)]


def test_describe_windows_string_and_cap_8():
    h, _ = _dn({"out": {"windows": "\n".join("w%d" % i for i in range(12))}})
    assert _core("_describe_node_windows")(h, "n") == "; ".join("w%d" % i for i in range(8))


@pytest.mark.parametrize("ret", [None, {}, {"out": "x"}, {"out": {"windows": []}}, {"out": {"windows": 5}}])
def test_describe_windows_empty(ret):
    assert _core("_describe_node_windows")(_dn(ret)[0], "n") == ""


def test_describe_windows_exception():
    assert _core("_describe_node_windows")(_dn(exc=RuntimeError())[0], "n") == ""


# ---------- _ponuda_ctx_items ----------

def _pc(rec, exc=None):
    def g(sid):
        if exc:
            raise exc
        return rec
    return _ns(_ponuda_last_get=g)


REC = {"kupac": {"naziv": " ACME "}, "items": [{"code": "A1", "qty": 2}, {"name": "nocode"}]}


def test_ponuda_ctx_basic():
    cust, stav, rec = _core("_ponuda_ctx_items")(_pc(REC), "s")
    assert cust == "ACME" and stav == "A1:2" and rec is REC


def test_ponuda_ctx_default_qty_1_and_multi():
    rec = {"kupac": {"naziv": "K"}, "items": [{"code": "A"}, {"code": "B", "qty": 3}]}
    assert _core("_ponuda_ctx_items")(_pc(rec), "s")[1] == "A:1|B:3"


def test_ponuda_ctx_qty_override_single_only():
    f = _core("_ponuda_ctx_items")
    assert f(_pc(REC), "s", qty_override=5)[1] == "A1:5"
    assert f(_pc(REC), "s", 0)[1] == "A1:2"
    assert f(_pc(REC), "s", qty_override=-3)[1] == "A1:1"
    rec = {"kupac": {"naziv": "K"}, "items": [{"code": "A"}, {"code": "B"}]}
    assert f(_pc(rec), "s", qty_override=9)[1] == "A:1|B:1"
    assert REC["items"][0]["qty"] == 2  # original not mutated


@pytest.mark.parametrize("rec", [None, {}, {"kupac": {"naziv": ""}, "items": [{"code": "A"}]},
                                 {"kupac": {"naziv": "K"}, "items": []},
                                 {"kupac": {"naziv": "K"}, "items": [{"x": 1}]}])
def test_ponuda_ctx_none(rec):
    assert _core("_ponuda_ctx_items")(_pc(rec), "s") is None


def test_ponuda_ctx_errors_swallowed():
    assert _core("_ponuda_ctx_items")(_pc(None, exc=RuntimeError()), "s") is None
    assert _core("_ponuda_ctx_items")(_pc(REC), "s", qty_override="abc") is None


# ---------- _has_dsml ----------

@pytest.mark.parametrize("s,exp", [
    ("<DSML invoke>", True),
    ("dsml only", False),
    ("invoke only", False),
    ("x <tool_use> y", True),
    ("<TOOL_CALL>", True),
    ("<fs_write path='a'>", True),
    ("< write_file", True),
    ("<multi_file_edit", True),
    ('{"name": "run_cmd", "arguments": {}}', True),
    ('{"name": "ab", "arguments": {}}', False),
    ("normal text", False),
    ("", False),
    (None, False),
])
def test_has_dsml(s, exp):
    assert _core("_has_dsml")(_ns(_re=re), s) is exp


# ---------- _parse_args ----------

def test_parse_args_dict_passthrough_identity():
    d = {"a": 1}
    assert _core("_parse_args")(_ns(json=json), d) is d


def test_parse_args_empty():
    f = _core("_parse_args")
    assert f(_ns(json=json), "") == {}
    assert f(_ns(json=json), None) == {}


def test_parse_args_json_and_embedded():
    f = _core("_parse_args")
    assert f(_ns(json=json), '{"a": 1}') == {"a": 1}
    assert f(_ns(json=json), 'prefix {"a": 2} suffix') == {"a": 2}
    assert f(_ns(json=json), "[1,2]") == [1, 2]


def test_parse_args_invalid():
    f = _core("_parse_args")
    assert f(_ns(json=json), "not json") == {}
    assert f(_ns(json=json), "{broken") == {}
    assert f(_ns(json=json), "} {") == {}
    assert f(_ns(json=json), 123) == {}
