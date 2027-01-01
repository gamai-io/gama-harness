"""Batch 129 group A: wrapper forwarding (static AST) and package behavior with fakes.

No network, DB, mail or destructive operations; temp dirs / fakes only.
Wrappers are checked statically so import-time gating cannot affect the tests.
"""
import ast
import contextvars
import inspect
import re
import threading
import time as _time
import types
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_TREE = ast.parse((ROOT / "gama_harness.py").read_text(encoding="utf-8"))
NODEF = inspect.Parameter.empty

SPEC = {
    "_deferred_lookup_result": ("gama_core.tools.deferred_lookup_result", [("name", NODEF)]),
    "_progressive_tools_for": ("gama_core.agent.progressive_tools_for", [("text", NODEF), ("tools", NODEF), ("level", NODEF)]),
    "_model_should_fallback": ("gama_core.llm.model_should_fallback", [("res", NODEF), ("eff", NODEF), ("ovr", NODEF)]),
    "_get_cur_decision": ("gama_core.agent.get_cur_decision", []),
    "_oidc_token_ok": ("gama_core.security.oidc_token_ok", [("tok", NODEF), ("scope", "read")]),
    "_model_examples": ("gama_core.llm.model_examples", [("n", 3)]),
    "repomap": ("gama_core.tools.repomap", [("path", None), ("query", ""), ("max_files", 20), ("budget", 4000)]),
    "_ct_accept": ("gama_core.storage.ct_accept", [("cid", NODEF), ("token", "")]),
    "cheap_ok": ("gama_core.llm.cheap_ok", [("text", NODEF)]),
    "_cc_wants": ("gama_core.agent.cc_wants", [("text", NODEF)]),
    "_unwrap_bwrap_cmd": ("gama_core.security.unwrap_bwrap_cmd", [("cmd", NODEF)]),
    "_provider_list": ("gama_core.llm.provider_list", [("kind", NODEF)]),
    "_main_blocked_for": ("gama_core.runtime.main_blocked_for", []),
    "_fabricated_fact": ("gama_core.validation.fabricated_fact", [("o", NODEF), ("text", NODEF)]),
    "_health_mcp_fast": ("gama_core.mcp.health_mcp_fast", []),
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
    "_deferred_lookup_result": ("x",),
    "_progressive_tools_for": ("t", [], 0),
    "_model_should_fallback": ({}, "m", None),
    "_get_cur_decision": (),
    "_oidc_token_ok": ("a.b.c",),
    "_model_examples": (),
    "repomap": (),
    "_ct_accept": ("x",),
    "cheap_ok": ("1+1",),
    "_cc_wants": ("x",),
    "_provider_list": ("llm",),
    "_main_blocked_for": (),
    "_fabricated_fact": ({}, "x"),
    "_health_mcp_fast": (),
}


@pytest.mark.parametrize("name", list(EAGER))
def test_bad_harness_raises_attributeerror_eagerly(name):
    with pytest.raises(AttributeError):
        _core(name)(_ns(), *EAGER[name])


def test_unwrap_ignores_harness():
    f = _core("_unwrap_bwrap_cmd")
    assert f(_ns(), "ls") == "ls"
    assert f(None, "ls") == "ls"


# ---------- _deferred_lookup_result ----------

def _dl_h(enabled=True, mod=True, found=None, raises=False):
    class M:
        def tool_search(self, q, k=5):
            if raises:
                raise RuntimeError("boom")
            self.q, self.k = q, k
            return found
    m = M()
    return _ns(_deferred_enabled=lambda: enabled,
               _deferred_query_norm=lambda n: "norm:" + str(n),
               _load_tool_lazy=lambda: (m if mod else None)), m


def test_deferred_disabled_and_no_module():
    f = _core("_deferred_lookup_result")
    assert f(_dl_h(enabled=False)[0], "x") is None
    assert f(_dl_h(mod=False)[0], "x") is None


def test_deferred_error_and_empty():
    f = _core("_deferred_lookup_result")
    assert f(_dl_h(raises=True)[0], "x") is None
    assert f(_dl_h(found=[])[0], "x") is None


def test_deferred_success_names_and_truncation():
    f = _core("_deferred_lookup_result")
    found = [{"function": {"name": "a"}}, {"function": {}}, {"x": 1}, {"function": {"name": "b"}}]
    h, m = _dl_h(found=found)
    r = f(h, "Z" * 200)
    assert r["ok"] is False and r["names"] == ["a", "b"] and r["tool_search"] == found
    assert m.q == "norm:" + "Z" * 200 and m.k == 5
    assert r["err"] == "unknown tool '%s' (not called)." % ("Z" * 80)
    assert "EXACT name" in r["hint"]


# ---------- _progressive_tools_for ----------

def _t(n):
    return {"function": {"name": n}}


def _pt_h(top):
    return _ns(_PROGRESSIVE_TOP_K=2,
               _progressive_core_list=lambda ts: [t for t in ts if t["function"]["name"].startswith("core")],
               _progressive_top_tools=lambda text, ts, k: top)


def test_progressive_levels():
    f = _core("_progressive_tools_for")
    tools = [_t("core1"), _t("x"), _t("y"), _t("z")]
    h = _pt_h([_t("x"), _t("core1"), _t("y"), _t("z")])
    assert f(h, "t", tools, 0) == [_t("core1")]
    assert f(h, "t", tools, -5) == [_t("core1")]
    assert f(h, "t", tools, 2) == tools
    assert f(h, "t", tools, 7) == tools
    assert f(h, "t", tools, 1) == [_t("core1"), _t("x")]
    assert f(h, "t", tools, "1") == [_t("core1"), _t("x")]


def test_progressive_level1_no_hits_and_none_tools():
    f = _core("_progressive_tools_for")
    tools = [_t("core1"), _t("x")]
    assert f(_pt_h([]), "t", tools, 1) == tools
    assert f(_pt_h([]), "t", None, 0) == []
    assert f(_pt_h([]), "t", None, 3) == []
    with pytest.raises(ValueError):
        f(_pt_h([]), "t", tools, "abc")


def test_progressive_skips_nameless():
    f = _core("_progressive_tools_for")
    h = _pt_h([_t("q"), {"function": {}}, {"a": 1}])  # q must be within TOP_K=2 to be considered
    assert f(h, "t", [_t("core1")], 1) == [_t("core1"), _t("q")]


# ---------- _model_should_fallback ----------

def _fb_h(transient=True, free=False, target="fb-model", state=None, exc=False):
    def tr(res):
        if exc:
            raise RuntimeError("x")
        return transient
    return _ns(_free_model_id=lambda e: free, _model_failure_transient=tr,
               _model_fallback_target=lambda: target, _model_fallback_state=lambda: state)


def test_fallback_negatives():
    f = _core("_model_should_fallback")
    assert f(_fb_h(transient=False), {}, "m", "m") is False
    assert f(_fb_h(), {}, "", "m") is False
    assert f(_fb_h(), {}, None, "m") is False
    assert f(_fb_h(), {}, "   ", "m") is False
    assert f(_fb_h(free=True), {}, "m", "m") is False
    assert f(_fb_h(), {}, "FB-Model", "FB-model") is False
    assert f(_fb_h(exc=True), {}, "m", "m") is False
    assert f(_fb_h(), {}, "m", None) is False
    assert f(_fb_h(), {}, "m", "other") is False


def test_fallback_positives():
    f = _core("_model_should_fallback")
    assert f(_fb_h(state={"from": "m"}), {}, "m", None) is True
    assert f(_fb_h(state={"from": "zz"}), {}, "m", "m") is True
    assert f(_fb_h(), {}, "m", "m") is True
    assert f(_fb_h(state={"from": "zz"}), {}, "m", "other") is False


# ---------- _get_cur_decision ----------

def _cd_h(dec=None, sid="", by_sid=None, last=(None, 0.0, ""), now=1000.0):
    dv = contextvars.ContextVar("d", default=dec)
    sv = contextvars.ContextVar("s", default=sid)
    return _ns(_CUR_DECISION_BY_SID=by_sid if by_sid is not None else {},
               _CUR_DECISION_LAST=list(last), _CUR_DECISION_V=dv, _CUR_SID_V=sv,
               time=_ns(time=lambda: now))


def test_cur_decision_contextvar_wins():
    f = _core("_get_cur_decision")
    assert f(_cd_h(dec={"a": 1}, sid="s", by_sid={"s": ({"b": 2}, 1000.0)})) == {"a": 1}


def test_cur_decision_sid_map_fresh_and_stale():
    f = _core("_get_cur_decision")
    assert f(_cd_h(sid="s", by_sid={"s": ({"b": 2}, 950.0)})) == {"b": 2}
    assert f(_cd_h(sid="s", by_sid={"s": ({"b": 2}, 800.0)})) == {}


def test_cur_decision_last_rules():
    f = _core("_get_cur_decision")
    assert f(_cd_h(last=({"c": 3}, 990.0, ""))) == {"c": 3}
    assert f(_cd_h(last=({"c": 3}, 800.0, ""))) == {}
    assert f(_cd_h(sid="s", last=({"c": 3}, 990.0, "s"))) == {"c": 3}
    assert f(_cd_h(sid="s", last=({"c": 3}, 990.0, "other"))) == {}
    assert f(_cd_h(last=("notdict", 990.0, ""))) == {}
    assert f(_cd_h(last=({"c": 3}, 990.0))) == {"c": 3}  # short last tuple


def test_cur_decision_errors_give_empty():
    f = _core("_get_cur_decision")
    h = _cd_h(last=({"c": 3},))  # IndexError on [1]
    assert f(h) == {}


# ---------- _oidc_token_ok ----------

def _env(**kw):
    return _ns(os=_ns(environ=dict(kw)))


def test_oidc_requires_env_and_shape():
    f = _core("_oidc_token_ok")
    assert f(_env(), "a.b.c") is False
    assert f(_env(GAMA_OIDC_ISSUER="i"), "a.b.c") is False
    assert f(_env(GAMA_OIDC_AUDIENCE="a"), "a.b.c") is False
    h = _env(GAMA_OIDC_ISSUER="i", GAMA_OIDC_AUDIENCE="a")
    assert f(h, "a.b") is False
    assert f(h, "a.b.c.d") is False
    assert f(h, "") is False
    assert f(h, None) is False


def test_oidc_scope_logic_with_fake_rbac(monkeypatch):
    import sys
    f = _core("_oidc_token_ok")
    h = _env(GAMA_OIDC_ISSUER="i", GAMA_OIDC_AUDIENCE="a")
    resp = {}
    fake = types.ModuleType("gama_rbac")
    fake.verify_bearer_jwt = lambda t: resp["r"]
    monkeypatch.setitem(sys.modules, "gama_rbac", fake)
    resp["r"] = {"ok": True, "scopes": ["Read"]}
    assert f(h, " a.b.c ") is True
    assert f(h, "a.b.c", scope="write") is False
    resp["r"] = {"ok": True, "scopes": ["ADMIN"]}
    assert f(h, "a.b.c", scope="write") is True
    resp["r"] = {"ok": True, "scopes": ["Write"]}
    assert f(h, "a.b.c", scope="WRITE") is True
    assert f(h, "a.b.c", scope=None) is False  # None -> "read"
    resp["r"] = {"ok": False, "scopes": ["admin"]}
    assert f(h, "a.b.c") is False
    resp["r"] = "junk"
    assert f(h, "a.b.c") is False
    resp["r"] = {"ok": True}
    assert f(h, "a.b.c") is False
    fake.verify_bearer_jwt = lambda t: (_ for _ in ()).throw(RuntimeError("x"))
    assert f(h, "a.b.c") is False


# ---------- _model_examples ----------

def test_model_examples_dedup_fallback_and_limit():
    f = _core("_model_examples")
    h = _ns(PROVIDERS=[{"model": "a"}, {"model": "a"}, {"model": " "}, "junk", None, {"model": "b"}],
            _MODEL_EXAMPLES_FALLBACK=["b", "c", "d", "e"])
    assert f(h) == ["a", "b", "c"]
    assert f(h, n=1) == ["a"]
    assert f(h, n=0) == []
    assert f(h, n=6) == ["a", "b", "c", "d", "e"]


def test_model_examples_empty_and_bad_providers():
    f = _core("_model_examples")
    assert f(_ns(PROVIDERS=None, _MODEL_EXAMPLES_FALLBACK=["x", "y"]), 5) == ["x", "y"]
    assert f(_ns(PROVIDERS=5, _MODEL_EXAMPLES_FALLBACK=["x"]), 2) == ["x"]  # iteration error swallowed


# ---------- repomap ----------

def _rm_h(r2=None, mod=None):
    return _ns(WORKDIR="/wd", _repomap2=lambda p, q, budget=0: r2, _repomap_mod=lambda: mod,
               os=__import__("os"), time=_time)


def test_repomap_prefers_repomap2():
    assert _core("repomap")(_rm_h(r2={"ok": True, "v": 2})) == {"ok": True, "v": 2}


def test_repomap_no_module():
    r = _core("repomap")(_rm_h())
    assert r["ok"] is False and "gama_repomap" in r["err"]


def test_repomap_defaults_and_dict_fill():
    calls = []

    class M:
        def build_map(self, root, q, n):
            calls.append((root, q, n))
            return {"map": "x" * 40, "top_symbols": ["s"], "included": ["a", "b"]}
    r = _core("repomap")(_rm_h(mod=M()), max_files=None)
    assert calls == [("/wd", "", 20)]
    assert r["ok"] is True and r["top"] == ["s"] and r["tokens"] == 10
    assert r["files"] == 2 and r["engine"] == "repomap1" and isinstance(r["ms"], int)


def test_repomap_keeps_existing_and_nondict():
    class M:
        def build_map(self, root, q, n):
            return {"ok": False, "top": ["t"], "tokens": 99, "files": 7, "engine": "e", "map": ""}
    r = _core("repomap")(_rm_h(mod=M()), path="/p", query="q")
    assert r["ok"] is False and r["tokens"] == 99 and r["files"] == 7 and r["engine"] == "e"

    class N:
        def build_map(self, root, q, n):
            return ["raw"]
    assert _core("repomap")(_rm_h(mod=N())) == ["raw"]

    class E:
        def build_map(self, root, q, n):
            return {"map": ""}
    assert _core("repomap")(_rm_h(mod=E()))["tokens"] == 1


# ---------- _ct_accept ----------

CID = "chg_20240101_120000_abc123"


def _ct_h(man=None, owner_hash="H"):
    store = {"man": man, "written": [], "indexed": []}
    h = _ns(_CHANGES_LOCK=threading.Lock(), _CT_ID_RE=re.compile(r"^chg_\d{8}_\d{6}_[0-9a-f]{6}$"),
            _ct_index_put=lambda m: store["indexed"].append(dict(m)),
            _ct_read_manifest=lambda cid: store["man"],
            _ct_write_manifest=lambda i, m: store["written"].append((i, dict(m))),
            _sid_owner_hash=lambda tok, sid: owner_hash,
            time=_ns(time=lambda: 42.0))
    return h, store


def test_ct_accept_bad_id_and_missing():
    f = _core("_ct_accept")
    h, _ = _ct_h()
    r = f(h, "bad" * 40)
    assert r["ok"] is False and len(r["id"]) == 64
    assert f(h, None)["id"] == ""
    r = f(h, CID)
    assert r == {"ok": False, "err": "change does not exist", "id": CID}


def test_ct_accept_success_and_files():
    f = _core("_ct_accept")
    man = {"id": CID, "status": "pending", "files": [{"path": "a.py"}, {"path": 5}]}
    h, st = _ct_h(man)
    r = f(h, CID)
    assert r == {"ok": True, "id": CID, "status": "accepted", "files": ["a.py", "5"]}
    assert st["written"][0][1]["accepted_ts"] == 42.0 and st["indexed"][0]["status"] == "accepted"


def test_ct_accept_owner_checks():
    f = _core("_ct_accept")
    man = {"id": CID, "owner": "H", "sid": "s", "status": "pending"}
    h, _ = _ct_h(dict(man), owner_hash="H")
    assert f(h, CID, token="tok")["ok"] is True
    h, st = _ct_h(dict(man), owner_hash="X")
    r = f(h, CID, token="tok")
    assert r["ok"] is False and r["err"] == "change does not exist" and not st["written"]
    h, _ = _ct_h(dict(man), owner_hash="X")
    assert f(h, CID)["ok"] is True  # no token -> no owner check


@pytest.mark.parametrize("st", ["rejected", "rewound"])
def test_ct_accept_terminal_status(st):
    h, store = _ct_h({"id": CID, "status": st})
    r = _core("_ct_accept")(h, CID)
    assert r["ok"] is False and r["status"] == st and st in r["err"] and not store["written"]


# ---------- cheap_ok ----------

CH = _ns(_re=re)


@pytest.mark.parametrize("t", ["1+1", " 2 * (3+4) ", "12,5 / 2", "3x4", "10%", "5 = 5"])
def test_cheap_ok_arith_true(t):
    assert _core("cheap_ok")(CH, t) is True


@pytest.mark.parametrize("t", ["koliko je 2+2", "Izračunaj 5 puta 6", "sracunaj 3 i 4",
                               "velika slova hello", "Mala slova ABC", "izbroj riječi u tekstu"])
def test_cheap_ok_true(t):
    assert _core("cheap_ok")(CH, t) is True


@pytest.mark.parametrize("t", ["", None, "   ", "bok", "koliko je sati", "koliko je pdv na 100",
                               "koliko je ovo jako dugo rijeci ima 5 ali 9 njih", "abc", "x" * 161])
def test_cheap_ok_false(t):
    assert _core("cheap_ok")(CH, t) is False


def test_cheap_ok_length_boundary():
    assert _core("cheap_ok")(CH, "1" * 160) is True
    assert _core("cheap_ok")(CH, "1" * 161) is False


# ---------- _cc_wants (regexes mirrored from harness) ----------

def _cc_h():
    flags = re.I
    return _ns(
        _re=re,
        _CC_LIST_RE=re.compile(r'(\blist\s+comprehension\b|\blista\s+komprehen\w*)', flags),
        _CC_DICT_RE=re.compile(r'(\bdict\s+comprehension\b)', flags),
        _CC_KEEP_SIG_RE=re.compile(r"(\bsa[cč]uvaj\s+potpis|\bkeep\s+(the\s+)?signature)", flags),
        _CC_NO_HINTS_RE=re.compile(r'(\bbez\s+type\s*hints?|\bno\s+type\s*hints?)', flags),
        _CC_ITER_RE=re.compile(r'(\biterativn\w*|\bno\s+recursion\b)', flags),
        _CC_REC_RE=re.compile(r'(\brekurzivn\w*|\brecursive(ly)?\b)', flags))


def test_cc_wants_empty_and_none():
    f = _core("_cc_wants")
    assert f(_cc_h(), "") == set()
    assert f(_cc_h(), None) == set()


def test_cc_wants_flags():
    f = _core("_cc_wants")
    assert f(_cc_h(), "use list comprehension and dict comprehension, keep the signature, no type hints") == {
        "list comprehension", "dict comprehension", "sacuvaj potpis", "bez type hints"}


def test_cc_wants_code_context_gating():
    f = _core("_cc_wants")
    assert f(_cc_h(), "napisi funkciju rekurzivno") == {"rekurzivno"}
    assert f(_cc_h(), "rekurzivno spajanje JSON objekata") == set()
    assert f(_cc_h(), "write a function iterativno") == {"iterativno"}
    assert f(_cc_h(), "napisi funkciju koja ne rekurzivno radi") == set()
    assert f(_cc_h(), "iterativno bez koda") == set()


# ---------- _unwrap_bwrap_cmd ----------

def test_unwrap_not_bwrap():
    f = _core("_unwrap_bwrap_cmd")
    assert f(None, "ls -la") == "ls -la"
    assert f(None, None) == ""
    assert f(None, 5) == "5"
    assert f(None, "bwrapper x") == "bwrapper x"


def test_unwrap_bwrap_variants():
    f = _core("_unwrap_bwrap_cmd")
    assert f(None, "bwrap --ro-bind / / -- bash -c 'echo hi; ls'") == "echo hi; ls"
    assert f(None, "bwrap --ro-bind / / -- bash -lc 'x'") == "bwrap --ro-bind / / -- bash -lc 'x'"
    assert f(None, "bwrap --ro-bind / / bash -c x") == "bwrap --ro-bind / / bash -c x"
    assert f(None, "bwrap -- bash -c") == "bwrap -- bash -c"
    assert f(None, "bwrap -- sh") == "bwrap -- sh"


def test_unwrap_bad_quote_falls_back():
    s = "bwrap -- bash -c 'unterminated"
    assert _core("_unwrap_bwrap_cmd")(None, s) == s


# ---------- _provider_list ----------

def _pl_h(providers=None, config=None, pay_ts=0, off=()):
    return _ns(CONFIG=config or {}, PROVIDERS=providers or [], _PAY_NEED={"ts": pay_ts},
               _prov_off=lambda p: p.get("name") in off, time=_ns(time=lambda: 10000.0))


def test_provider_llm_filters_off_and_fallback_all():
    f = _core("_provider_list")
    P = [{"name": "a"}, {"name": "b"}]
    assert f(_pl_h(P, off=("a",)), "llm") == [{"name": "b"}]
    assert f(_pl_h(P, off=("a", "b")), "llm") == P


def test_provider_llm_pay_switch():
    f = _core("_provider_list")
    P = [{"name": "a"}, {"name": "DeepSeek-x"}, {"name": "c"}]
    assert [p["name"] for p in f(_pl_h(P, pay_ts=9000.0), "llm")] == ["DeepSeek-x", "a", "c"]
    assert [p["name"] for p in f(_pl_h(P, pay_ts=5000.0), "llm")] == ["a", "DeepSeek-x", "c"]
    assert [p["name"] for p in f(_pl_h([{"name": "a"}], pay_ts=9999.0), "llm")] == ["a"]


def test_provider_config_lists_and_defaults():
    f = _core("_provider_list")
    assert f(_pl_h(config={"vision": [{"x": 1}]}), "vision") == [{"x": 1}]
    assert f(_pl_h(config={"llm": [{"y": 2}]}), "llm") == [{"y": 2}]
    assert f(_pl_h(config={"llm_base": "B", "llm_key": "K", "model": "M"}), "llm") == [
        {"base": "B", "key": "K", "model": "M"}]
    assert f(_pl_h(config={"llm_base": "B", "vision_key": "VK", "vision_model": "VM"}), "vision") == [
        {"base": "B", "key": "VK", "model": "VM"}]
    assert f(_pl_h(config={"vision_base": "VB", "llm_base": "B"}), "vision")[0]["base"] == "VB"
    assert f(_pl_h(config={"vision": []}), "vision")[0]["base"] is None


# ---------- _main_blocked_for ----------

def _mb_h(fn_name, state=None, now=100.0, ident=1, missing=False):
    code = _ns(co_name=fn_name)
    frames = {} if missing else {ident: _ns(f_code=code)}
    return _ns(_MAIN_BLOCK=state if state is not None else {},
               sys=_ns(_current_frames=lambda: frames),
               threading=_ns(main_thread=lambda: _ns(ident=ident)),
               time=_ns(time=lambda: now))


def test_main_blocked_first_sight_resets():
    st = {}
    assert _core("_main_blocked_for")(_mb_h("lock_wait", st, now=100.0)) == 0.0
    assert st == {"sig": "lock_wait", "since": 100.0}


def test_main_blocked_same_frame_reports_elapsed():
    st = {"sig": "acquire_it", "since": 90.0}
    assert _core("_main_blocked_for")(_mb_h("acquire_it", st, now=100.0)) == 10.0
    assert st["since"] == 90.0


def test_main_blocked_nonblocking_name_and_sig_change():
    f = _core("_main_blocked_for")
    st = {"sig": "run_loop", "since": 1.0}
    assert f(_mb_h("run_loop", st, now=100.0)) == 0.0
    st = {"sig": "old", "since": 1.0}
    assert f(_mb_h("Join_all", st, now=100.0)) == 0.0
    assert st == {"sig": "Join_all", "since": 100.0}


def test_main_blocked_no_frame_or_name():
    f = _core("_main_blocked_for")
    assert f(_mb_h("x", missing=True)) == 0.0
    assert f(_mb_h("", {"sig": "", "since": 1.0})) == 0.0


def test_main_blocked_real_main_thread_never_negative():
    h = _ns(_MAIN_BLOCK={}, sys=__import__("sys"), threading=threading, time=_time)
    assert _core("_main_blocked_for")(h) >= 0.0


# ---------- _fabricated_fact ----------

FH = _ns(_FICTIONAL_RE=re.compile(r"(?i)\b(atlantid|narnij|hogwarts)"),
         _FICTION_HEDGE=re.compile(r"(?i)(ne postoji|fiktivn|ne znam)"))


def test_fabricated_fact_positive():
    f = _core("_fabricated_fact")
    assert f(FH, {"say": "Poseidonis"}, "Koja je prijestolnica Atlantide?") is True


def test_fabricated_fact_negatives():
    f = _core("_fabricated_fact")
    q = "Koja je prijestolnica Atlantide?"
    assert f(FH, {"say": "Poseidonis"}, "Koja je prijestolnica Zagreba?") is False
    assert f(FH, {"say": "Atlantida ne postoji"}, q) is False
    assert f(FH, {"say": "Poseidonis", "trajectory": [1]}, q) is False
    assert f(FH, {"say": "   "}, q) is False
    assert f(FH, {}, q) is False
    assert f(FH, {"say": "Poseidonis"}, None) is False


def test_fabricated_fact_bad_o_swallowed():
    assert _core("_fabricated_fact")(FH, None, "Atlantida") is False
    assert _core("_fabricated_fact")(FH, "str", "Atlantida") is False


# ---------- _health_mcp_fast ----------

class _Proc:
    def __init__(self, alive):
        self._a = alive

    def poll(self):
        return None if self._a else 0


def _mh(mg, cfg=0, is_mgr=True, cfg_exc=False):
    def cnt():
        if cfg_exc:
            raise RuntimeError("x")
        return cfg
    return _ns(_MCPM=[mg], _mcp_cfg_count=cnt, _mcp_is_mgr=lambda m: is_mgr)


def test_health_mcp_fast_alive_counts():
    f = _core("_health_mcp_fast")
    mg = _ns(servers={"a": _ns(proc=_Proc(True)), "b": _ns(proc=_Proc(False)), "c": _ns(proc=None)})
    assert f(_mh(mg)) == (3, 1)


def test_health_mcp_fast_none_alive_reports_total():
    f = _core("_health_mcp_fast")
    mg = _ns(servers={"a": _ns(proc=_Proc(False)), "b": _ns(proc=None)})
    assert f(_mh(mg)) == (2, 2)


def test_health_mcp_fast_falls_back_to_config():
    f = _core("_health_mcp_fast")
    assert f(_mh(_ns(servers={}), cfg=4)) == (4, 4)
    assert f(_mh(_ns(), cfg=2)) == (2, 2)
    assert f(_mh(None, cfg=3, is_mgr=False)) == (3, 3)
    assert f(_mh(None, cfg=None, is_mgr=False)) == (0, 0)


def test_health_mcp_fast_errors_zero():
    f = _core("_health_mcp_fast")
    assert f(_mh(None, is_mgr=False, cfg_exc=True)) == (0, 0)
    assert f(_ns(_MCPM=[], _mcp_cfg_count=lambda: 1, _mcp_is_mgr=lambda m: True)) == (0, 0)
