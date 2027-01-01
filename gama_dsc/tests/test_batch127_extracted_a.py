"""Batch 127 group A: wrapper forwarding (static AST) and package behavior with fakes.

No network, DB, mail or destructive operations; temp dirs / fakes only.
Wrappers are checked statically, so external-profile / _pub_none gating of the
try_fast_* names at import time cannot affect these tests.
"""
import ast
import inspect
import json
import os as _os
import re
import sys
import threading
import types
from decimal import Decimal
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_TREE = ast.parse((ROOT / "gama_harness.py").read_text(encoding="utf-8"))
NODEF = inspect.Parameter.empty

SPEC = {
    "_ponuda_hist_put": ("gama_core.business.ponuda_hist_put", [("sid", NODEF), ("rec", NODEF)]),
    "try_fast_secret_path": ("gama_core.fastpath.try_fast_secret_path", [("text", NODEF)]),
    "_plan_is_complex": ("gama_core.agent.plan_is_complex", [("_txt", NODEF)]),
    "_prose_prefer": ("gama_core.text.prose_prefer", [("text", NODEF)]),
    "try_fast_vision_local": ("gama_core.fastpath.try_fast_vision_local", [("text", NODEF)]),
    "try_fast_changelog": ("gama_core.fastpath.try_fast_changelog", [("text", NODEF)]),
    "_deleted_ok_paths": ("gama_core.validation.deleted_ok_paths", [("text", NODEF), ("sid", NODEF)]),
    "_ponuda_terms": ("gama_core.business.ponuda_terms", [("text", NODEF)]),
    "_ponuda_num": ("gama_core.business.ponuda_num", [("x", NODEF)]),
    "_fetch_page_text": ("gama_core.web.fetch_page_text", [("url", NODEF), ("limit", 3500)]),
    "_named_remote_node": ("gama_core.integrations.named_remote_node", [("text", NODEF)]),
    "_sid_fact_clean": ("gama_core.memory.sid_fact_clean", [("fact", NODEF)]),
    "_model_health_provider": ("gama_core.llm.model_health_provider", [("name", NODEF), ("mid", NODEF)]),
    "_rewind_fs_create": ("gama_core.storage.rewind_fs_create", [("sid", NODEF), ("paths", None)]),
    "_sess_owners_backfill": ("gama_core.sessions.sess_owners_backfill", []),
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
    assert any(isinstance(n, ast.ImportFrom) and n.module == mod for n in ast.walk(HARNESS_TREE))


# bad harness (empty namespace): functions that read attrs outside try raise eagerly
EAGER = {
    "_ponuda_hist_put": (1, {"x": 1}),
    "try_fast_secret_path": ("a",),
    "_plan_is_complex": ("a",),
    "_prose_prefer": ("a",),
    "try_fast_vision_local": ("a",),
    "try_fast_changelog": ("a",),
    "_deleted_ok_paths": ("a", 1),
    "_ponuda_terms": ("a",),
    "_fetch_page_text": ("http://x",),
    "_named_remote_node": ("a",),
    "_sid_fact_clean": ("a",),
    "_model_health_provider": ("a", "b"),
    "_rewind_fs_create": (1,),
    "_sess_owners_backfill": (),
}


@pytest.mark.parametrize("name", list(EAGER))
def test_bad_harness_raises_attribute_error(name):
    with pytest.raises(AttributeError):
        _core(name)(_ns(), *EAGER[name])


def test_ponuda_num_needs_no_harness_attrs():
    assert _core("_ponuda_num")(_ns(), "5") == Decimal("5")


# ---------- _ponuda_hist_put ----------

def _hist_h(tmp_path, slim=None, fail_write=False):
    f = tmp_path / "hist.json"
    loads = []
    h = _ns(
        _PONUDA_HIST=[], _PONUDA_HIST_LOCK=threading.Lock(),
        _ponuda_hist_file=(lambda: str(tmp_path / "nodir" / "x.json")) if fail_write else (lambda: str(f)),
        _ponuda_hist_key=lambda r: (r.get("num"), r.get("sha256")),
        _ponuda_hist_load=lambda: loads.append(1),
        _ponuda_hist_slim=slim or (lambda sid, rec: dict(rec, sid=sid)),
        json=json,
    )
    h._loads = loads
    h._f = f
    return h


def test_hist_put_success_writes_file(tmp_path):
    h = _hist_h(tmp_path)
    assert _core("_ponuda_hist_put")(h, "s1", {"num": "P1"}) is None
    assert h._PONUDA_HIST == [{"num": "P1", "sid": "s1"}]
    assert json.loads(h._f.read_text()) == h._PONUDA_HIST
    assert h._loads == [1]


def test_hist_put_dedupes_by_key(tmp_path):
    h = _hist_h(tmp_path)
    fn = _core("_ponuda_hist_put")
    fn(h, "s1", {"num": "P1", "v": 1})
    fn(h, "s2", {"num": "P1", "v": 2})
    assert len(h._PONUDA_HIST) == 1 and h._PONUDA_HIST[0]["v"] == 2


def test_hist_put_empty_record_skipped(tmp_path):
    h = _hist_h(tmp_path)
    assert _core("_ponuda_hist_put")(h, "s1", {"other": 1}) is None
    assert _core("_ponuda_hist_put")(h, "s1", None) is None
    assert h._PONUDA_HIST == []
    assert not h._f.exists()


def test_hist_put_caps_at_300(tmp_path):
    h = _hist_h(tmp_path)
    fn = _core("_ponuda_hist_put")
    for i in range(305):
        fn(h, "s", {"num": "N%d" % i})
    assert len(h._PONUDA_HIST) == 300
    assert h._PONUDA_HIST[-1]["num"] == "N304" and h._PONUDA_HIST[0]["num"] == "N5"


def test_hist_put_write_failure_swallowed(tmp_path):
    h = _hist_h(tmp_path, fail_write=True)
    assert _core("_ponuda_hist_put")(h, "s", {"num": "A"}) is None
    assert len(h._PONUDA_HIST) == 1


def test_hist_put_slim_error_swallowed(tmp_path):
    def boom(sid, rec):
        raise ValueError("x")
    h = _hist_h(tmp_path, slim=boom)
    assert _core("_ponuda_hist_put")(h, "s", {"num": "A"}) is None
    assert h._PONUDA_HIST == []


# ---------- try_fast_secret_path ----------

def _sec_h(off=None):
    return _ns(_TL_FAST=_ns(off=off) if off is not None else _ns(), _re=re)


@pytest.mark.parametrize("text", [
    "pokazi mi ~/.ssh", "procitaj /etc/gama-harness.env", "cat workspace/.aws/credentials",
    "hash ok_token", "sha256 providers.json",
])
def test_secret_path_denied(text):
    r = _core("try_fast_secret_path")(_sec_h(), text)
    assert r["ok"] is False and r["fastpath"] == "secret_guard" and r["steps"] == 1 and r["trajectory"] == []


@pytest.mark.parametrize("text", ["pokazi mi /home/x/notes.txt", "", None, "~/.ssh ali bez glagola"])
def test_secret_path_not_matching(text):
    assert _core("try_fast_secret_path")(_sec_h(), text) is None


def test_secret_path_off_flag():
    assert _core("try_fast_secret_path")(_sec_h(off=True), "pokazi ~/.ssh") is None
    assert _core("try_fast_secret_path")(_sec_h(off=False), "pokazi ~/.ssh") is not None


# ---------- _plan_is_complex ----------

def _plan(text):
    return _core("_plan_is_complex")(_ns(_folda=lambda s: s, _re=re), text)


def test_plan_empty_and_simple():
    assert _plan("") is False and _plan(None) is False and _plan("   ") is False
    assert _plan("koliko je sati") is False


def test_plan_long_text_complex():
    assert _plan("a" * 171) is True
    assert _plan("a" * 170) is False


def test_plan_connectors_complex():
    assert _plan("objasni mi ovo") is True
    assert _plan("uporedi dvije ponude") is True


def test_plan_recipe_stays_deterministic():
    assert _plan("analiza prodaje pa poredaj") is False


def test_plan_two_actions_complex_one_not():
    assert _plan("napravi tabelu i posalji mail") is True
    assert _plan("napravi tabelu") is False


def test_plan_folda_error_returns_false():
    def bad(s):
        raise RuntimeError
    assert _core("_plan_is_complex")(_ns(_folda=bad, _re=re), "x") is False


# ---------- _prose_prefer ----------

def _prose(text):
    return _core("_prose_prefer")(_ns(_re=re), text)


@pytest.mark.parametrize("t", ["napisi mi pismo", "Explain recursion", "write a poem", "objasni zasto", "prevedi ovo"])
def test_prose_true(t):
    assert _prose(t) is True


@pytest.mark.parametrize("t", ["koliko kosta laptop", "kada je sastanak", "gdje je skladiste", "", None, "hello world"])
def test_prose_false(t):
    assert _prose(t) is False


def test_prose_factual_overrides_prose_stem():
    assert _prose("koliko kosta napisati knjigu") is False


# ---------- try_fast_vision_local ----------

def _vis_h(result=None, raises=False):
    calls, logs = [], []

    def exec_tool(name, args):
        calls.append((name, args))
        if raises:
            raise RuntimeError("boom")
        return result

    h = _ns(_re=re, exec_tool=exec_tool, log=logs.append, os=_os)
    h._calls, h._logs = calls, logs
    return h


def test_vision_success(tmp_path):
    p = tmp_path / "a.png"
    p.write_bytes(b"x")
    h = _vis_h({"ok": True, "description": "  hello  "})
    r = _core("try_fast_vision_local")(h, "procitaj tekst sa slike %s" % p)
    assert r == {"ok": True, "say": "hello", "steps": 1, "fastpath": "vision"}
    assert h._calls[0][0] == "vision" and h._calls[0][1]["path"] == str(p)


def test_vision_text_fallback_field(tmp_path):
    p = tmp_path / "a.jpeg"
    p.write_bytes(b"x")
    h = _vis_h({"ok": True, "text": "T"})
    assert _core("try_fast_vision_local")(h, "opisi %s" % p)["say"] == "T"


def test_vision_negative_cases(tmp_path):
    p = tmp_path / "a.png"
    p.write_bytes(b"x")
    h = _vis_h({"ok": True, "description": "d"})
    fn = _core("try_fast_vision_local")
    assert fn(h, "nema putanje, procitaj") is None
    assert fn(h, "procitaj /nonexistent_dir_zz/a.png") is None
    assert fn(h, "%s" % p) is None  # no keyword
    assert h._calls == []
    assert fn(h, None) is None


def test_vision_tool_not_ok_and_error(tmp_path):
    p = tmp_path / "a.png"
    p.write_bytes(b"x")
    assert _core("try_fast_vision_local")(_vis_h({"ok": False}), "opisi %s" % p) is None
    h = _vis_h(raises=True)
    assert _core("try_fast_vision_local")(h, "opisi %s" % p) is None
    assert h._logs and "try_fast_vision_local" in h._logs[0]


# ---------- try_fast_changelog ----------

class _Resp:
    def __init__(self, data):
        self._d = data

    def json(self):
        return self._d


def _cl_h(events=None, off=False, raises=False):
    urls, logs = [], []

    def get(url, timeout=None):
        urls.append((url, timeout))
        if raises:
            raise RuntimeError("net")
        return _Resp({"events": events})

    h = _ns(_fastcheck=lambda s: s, _fastpath_off=lambda: off, _re=re, log=logs.append,
            requests=_ns(get=get))
    h._urls, h._logs = urls, logs
    return h


def test_changelog_lists_events_reversed():
    h = _cl_h([{"t": "t2", "where": "w", "what": "b"}, {"t": "t1", "what": "a"}])
    r = _core("try_fast_changelog")(h, "sta se mijenja")
    assert r["fastpath"] == "changelog" and r["engine"] == "events"
    lines = r["say"].split("\n")
    assert "(zadnjih 2)" in lines[0]
    assert "`t1` [?] a" in lines[1] and "`t2` [w] b" in lines[2]
    assert h._urls == [("http://127.0.0.1:7123/events?n=15", 10)]


def test_changelog_no_events():
    r = _core("try_fast_changelog")(_cl_h([]), "koje su izmjene")
    assert r["say"] == "No changes recorded."


def test_changelog_truncates_what():
    r = _core("try_fast_changelog")(_cl_h([{"t": "x", "where": "w", "what": "z" * 300}]), "changelog")
    assert "z" * 120 in r["say"] and "z" * 121 not in r["say"]


def test_changelog_off_business_and_unrelated():
    fn = _core("try_fast_changelog")
    h = _cl_h([{}], off=True)
    assert fn(h, "sta se mijenja") is None and h._urls == []
    h = _cl_h([{}])
    assert fn(h, "zadnje izmjene na fakturi") is None and h._urls == []
    assert fn(h, "hello") is None and h._urls == []


def test_changelog_error_logged():
    h = _cl_h(raises=True)
    assert _core("try_fast_changelog")(h, "changelog") is None
    assert h._logs and "try_fast_changelog" in h._logs[0]


# ---------- _deleted_ok_paths ----------

def _del_h(intent=True, artifacts=()):
    return _ns(_artifacts_for=lambda sid: list(artifacts), _delete_intent=lambda t: intent,
               _path_in_text=lambda t, p: p in t, _re=re, os=_os)


def test_deleted_no_intent():
    assert _core("_deleted_ok_paths")(_del_h(intent=False), "obrisi /tmp/zz_nope_1", "s") == []


def test_deleted_missing_path_in_text(tmp_path):
    missing = str(tmp_path / "gone.txt")
    assert _core("_deleted_ok_paths")(_del_h(), "obrisi %s." % missing, "s") == [missing]


def test_deleted_existing_path_excluded(tmp_path):
    p = tmp_path / "here.txt"
    p.write_text("x")
    assert _core("_deleted_ok_paths")(_del_h(), "obrisi %s" % p, "s") == []


def test_deleted_short_and_duplicate_paths():
    r = _core("_deleted_ok_paths")(_del_h(), "rm /a /zz_missing_dir_q /zz_missing_dir_q", "s")
    assert r == ["/zz_missing_dir_q"]


def test_deleted_artifacts_without_explicit_path(tmp_path):
    gone = str(tmp_path / "art.txt")
    here = tmp_path / "keep.txt"
    here.write_text("x")
    arts = [{"path": gone}, {"path": str(here)}, {"path": ""}, None]
    assert _core("_deleted_ok_paths")(_del_h(artifacts=arts), "obrisi fajl", "s") == [gone]


def test_deleted_artifacts_filtered_when_explicit(tmp_path):
    a, b = str(tmp_path / "a.txt"), str(tmp_path / "b.txt")
    r = _core("_deleted_ok_paths")(_del_h(artifacts=[{"path": a}, {"path": b}]), "obrisi %s" % a, "s")
    assert r == [a]


def test_deleted_error_returns_empty():
    h = _del_h()
    h._delete_intent = lambda t: 1 / 0
    assert _core("_deleted_ok_paths")(h, "x", "s") == []


# ---------- _ponuda_terms ----------

def _terms(text):
    return _core("_ponuda_terms")(_ns(_folda=lambda s: s, _re=re), text)


def test_terms_defaults():
    assert _terms("") == ("po dogovoru", "po dogovoru")
    assert _terms(None) == ("po dogovoru", "po dogovoru")
    assert _terms("napravi ponudu za kupca") == ("po dogovoru", "po dogovoru")


def test_terms_delivery_and_payment():
    assert _terms("rok isporuke 5 radnih dana, placanje 30 dana") == ("30 dana", "5 radnih dana")
    assert _terms("isporuka 2-3 tjedna") == ("po dogovoru", "2-3 tjedna")


def test_terms_delivery_immediate():
    assert _terms("isporuka odmah")[1] == "odmah"
    assert _terms("dostava na stanju")[1] == "na stanju"


def test_terms_payment_variants():
    assert _terms("avans 30%")[0] == "avans 30%"
    assert _terms("uz avans")[0] == "avans"
    assert _terms("placanje pouzecem")[0] == "pouzecem"
    assert _terms("gotovinom")[0] == "gotovinom"


def test_terms_bare_duration_only_without_placanje():
    assert _terms("dobavljivo u 7 radnih dana")[1] == "7 radnih dana"
    assert _terms("placanje 15 dana")[1] == "po dogovoru"


# ---------- _ponuda_num ----------

@pytest.mark.parametrize("raw,exp", [
    ("13.200,00", "13200.00"), ("13200.0", "13200.0"), ("1.234.567", "1234567"),
    ("1,5", "1.5"), ("1,234.56", "1234.56"), (" 1 000 ", "1000"), (12, "12"),
    ("", "0"), (None, "0"), ("abc", "0"), ("1.2.x", "0"), ("-5,5", "-5.5"),
])
def test_ponuda_num(raw, exp):
    assert _core("_ponuda_num")(_ns(), raw) == Decimal(exp)


def test_ponuda_num_returns_decimal():
    assert isinstance(_core("_ponuda_num")(_ns(), "x"), Decimal)


# ---------- _fetch_page_text ----------

def _fp_h(ex=("", None), c4="", environ=None, requests="unset"):
    calls = {"ex": [], "c4": [], "get": []}

    def fex(url, limit=None):
        calls["ex"].append((url, limit))
        return ex

    def c4f(url, limit):
        calls["c4"].append((url, limit))
        if isinstance(c4, Exception):
            raise c4
        return c4

    if requests == "unset":
        def get(url, headers=None, timeout=None):
            calls["get"].append(url)
            return _ns(ok=True, text="J" * 100)
        requests = _ns(get=get)
    h = _ns(_crawl4ai_extract=c4f, _fetch_page_text_ex=fex, os=_ns(environ=environ or {}), requests=requests)
    h._calls = calls
    return h


def test_fetch_returns_direct_text_with_limit():
    h = _fp_h(ex=("hello", None))
    assert _core("_fetch_page_text")(h, "http://x", 99) == "hello"
    assert h._calls["ex"] == [("http://x", 99)] and h._calls["c4"] == []


def test_fetch_default_limit():
    h = _fp_h(ex=("t", None))
    _core("_fetch_page_text")(h, "http://x")
    assert h._calls["ex"] == [("http://x", 3500)]


def test_fetch_ssrf_block_no_fallback():
    h = _fp_h(ex=("", "SSRF_BLOCK: private"), c4="SHOULD NOT")
    assert _core("_fetch_page_text")(h, "http://127.0.0.1") == ""
    assert h._calls["c4"] == []


def test_fetch_crawl4ai_fallback():
    h = _fp_h(ex=("", "err"), c4="crawled")
    assert _core("_fetch_page_text")(h, "http://x", 10) == "crawled"
    assert h._calls["c4"] == [("http://x", 10)] and h._calls["get"] == []


def test_fetch_jina_disabled_by_default():
    h = _fp_h(ex=("", "err"), c4="")
    assert _core("_fetch_page_text")(h, "http://x") == ""
    assert h._calls["get"] == []


def test_fetch_jina_enabled_truncates():
    h = _fp_h(ex=("", "err"), c4="", environ={"GAMA_WEB_JINA_ALLOW": "YES"})
    assert _core("_fetch_page_text")(h, "http://x", 40) == "J" * 40
    assert h._calls["get"] == ["https://r.jina.ai/http://x"]


def test_fetch_jina_short_or_no_requests_or_error():
    def short_get(url, headers=None, timeout=None):
        return _ns(ok=True, text="short")
    env = {"GAMA_WEB_JINA_ALLOW": "1"}
    assert _core("_fetch_page_text")(_fp_h(ex=("", "e"), environ=env, requests=_ns(get=short_get)), "u") == ""
    assert _core("_fetch_page_text")(_fp_h(ex=("", "e"), environ=env, requests=None), "u") == ""
    assert _core("_fetch_page_text")(_fp_h(ex=("", "e"), c4=RuntimeError("x")), "u") == ""


# ---------- _named_remote_node ----------

def _nr(text, local=(), raising=False):
    def il(c):
        if raising:
            raise RuntimeError
        return c in local
    return _core("_named_remote_node")(_ns(_folda=lambda s: s, _is_local_target=il), text)


@pytest.mark.parametrize("text,exp", [
    ("pokazi ekran nodeb", "nodeb"), ("kuc racunar", "kuca"), ("na serveru", "server"),
    ("disp", "workstation"), ("telefon", "tablet"), ("moto", "moto"), ("VAST", "vast"),
])
def test_named_node_found(text, exp):
    assert _nr(text) == exp


def test_named_node_none_cases():
    assert _nr("") is None and _nr(None) is None and _nr("nista ovdje") is None


def test_named_node_local_skipped_next_candidate():
    assert _nr("nodeb i server", local=("nodeb",)) == "server"
    assert _nr("nodeb", local=("nodeb",)) is None


def test_named_node_local_check_error_still_returns():
    assert _nr("nodeb", raising=True) == "nodeb"


# ---------- _sid_fact_clean ----------

def _sf(x):
    return _core("_sid_fact_clean")(_ns(_re=re), x)


def test_sid_fact_strips_meta_prefix():
    assert _sf("u ovoj sesiji: moja boja je plava") == "moja boja je plava"
    assert _sf("Samo za ovu sesiju: X je 5") == "X je 5"


def test_sid_fact_keeps_nonmeta_prefix():
    assert _sf("boja: plava") == "boja: plava"
    assert _sf("u ovoj sesiji:   ") == "u ovoj sesiji:"


def test_sid_fact_strips_suffix():
    assert _sf("moja boja je plava. Samo mi potvrdi kratko") == "moja boja je plava"
    assert _sf("ime je Ana, nemoj ovo upisivati globalno") == "ime je Ana"


def test_sid_fact_plain_empty_and_truncate():
    assert _sf("plain") == "plain"
    assert _sf(None) == "" and _sf("") == ""
    assert len(_sf("x" * 900)) == 500


def test_sid_fact_suffix_only_falls_back_to_original():
    assert _sf("samo mi potvrdi") == "samo mi potvrdi"


# ---------- _model_health_provider ----------

def _mh(name, providers=(), mm=None, mm_raises=False):
    def models_map():
        if mm_raises:
            raise RuntimeError
        return mm or {}
    h = _ns(PROVIDERS=list(providers), _models_map=models_map,
            _resolve_provider_key=lambda k: "K:%s" % k)
    return _core("_model_health_provider")(h, name, "m")


def test_model_health_provider_match():
    r = _mh("a", [{"name": "b", "base": "x"}, {"name": "a", "base": "http://h/v1//", "key": "k", "tier": "free"}])
    assert r == {"base": "http://h/v1", "key": "K:k", "tier": "free"}


def test_model_health_models_map_fallback():
    r = _mh("m1", [{"name": "a", "base": "x"}], mm={"m1": {"base": "http://b/", "key": "z"}})
    assert r == {"base": "http://b", "key": "K:z", "tier": ""}


def test_model_health_none_cases():
    assert _mh("zz") is None
    assert _mh("zz", mm={"zz": {"base": ""}}) is None
    assert _mh("zz", mm_raises=True) is None
    assert _mh(None) is None


def test_model_health_provider_missing_fields_defaults():
    assert _mh("a", [{"name": "a"}]) == {"base": "", "key": "K:None", "tier": ""}


def test_model_health_bad_providers_falls_to_map():
    h = _ns(PROVIDERS=None, _models_map=lambda: {"q": {"base": "b", "key": "k"}}, _resolve_provider_key=lambda k: k)
    assert _core("_model_health_provider")(h, "q", "m") == {"base": "b", "key": "k", "tier": ""}


# ---------- _rewind_fs_create ----------

def _rw_h(environ=None, paths=("/p1",)):
    return _ns(_rewind_fs_paths=lambda sid: list(paths), os=_ns(environ=environ or {}))


def _fake_fu(monkeypatch, result):
    calls = []

    def create(sid, paths, max_mb=None):
        calls.append((sid, paths, max_mb))
        if isinstance(result, Exception):
            raise result
        return result
    mod = types.ModuleType("gama_fsundo")
    mod.create = create
    monkeypatch.setitem(sys.modules, "gama_fsundo", mod)
    return calls


@pytest.mark.parametrize("v", ["0", "false", "OFF", " no "])
def test_rewind_disabled_by_env(v, monkeypatch):
    calls = _fake_fu(monkeypatch, {"ok": True})
    assert _core("_rewind_fs_create")(_rw_h({"GAMA_REWIND_FS": v}), "s") is None
    assert calls == []


def test_rewind_success_default_paths_and_limits(monkeypatch):
    calls = _fake_fu(monkeypatch, {"ok": True, "id": 7, "files": ("a", "b")})
    r = _core("_rewind_fs_create")(_rw_h(), None)
    assert r == {"id": "7", "files": ["a", "b"]}
    assert calls == [("default", ["/p1"], 20.0)]


def test_rewind_explicit_paths_and_max_mb(monkeypatch):
    calls = _fake_fu(monkeypatch, {"ok": True, "id": "i"})
    r = _core("_rewind_fs_create")(_rw_h({"GAMA_REWIND_FS_MAX_MB": "5.5"}), "sid", paths=("/x",))
    assert r == {"id": "i", "files": []}
    assert calls == [("sid", ["/x"], 5.5)]


def test_rewind_bad_max_mb_defaults(monkeypatch):
    calls = _fake_fu(monkeypatch, {"ok": True})
    _core("_rewind_fs_create")(_rw_h({"GAMA_REWIND_FS_MAX_MB": "abc"}), "s")
    assert calls[0][2] == 20.0


def test_rewind_empty_paths_none(monkeypatch):
    calls = _fake_fu(monkeypatch, {"ok": True})
    assert _core("_rewind_fs_create")(_rw_h(paths=()), "s") is None
    assert _core("_rewind_fs_create")(_rw_h(), "s", paths=[]) is None
    assert calls == []


@pytest.mark.parametrize("res", [{"ok": False}, None, "str", RuntimeError("x")])
def test_rewind_failed_create_none(res, monkeypatch):
    _fake_fu(monkeypatch, res)
    assert _core("_rewind_fs_create")(_rw_h(), "s") is None


# ---------- _sess_owners_backfill ----------

def _bf_h(token="tok", sessions=("s1", "s2"), owners=None):
    saves, logs = [], []
    h = _ns(CONFIG={"token": token}, SESSIONS={k: {} for k in sessions}, SESSIONS_LOCK=threading.Lock(),
            SESS_OWNERS=owners if owners is not None else {}, SESS_OWNERS_LOCK=threading.Lock(),
            _sess_owners_save=lambda: saves.append(1), _sid_owner_hash=lambda t, s: "%s|%s" % (t, s),
            log=logs.append, time=_ns(time=lambda: 1234.9))
    h._saves, h._logs = saves, logs
    return h


def test_backfill_binds_unowned_sessions():
    h = _bf_h()
    assert _core("_sess_owners_backfill")(h) is None
    assert h.SESS_OWNERS == {
        "s1": {"h": "tok|s1", "ts": 1234, "backfill": True},
        "s2": {"h": "tok|s2", "ts": 1234, "backfill": True},
    }
    assert h._saves == [1] and "2 sesija" in h._logs[0]


def test_backfill_keeps_existing_owner():
    h = _bf_h(owners={"s1": {"h": "old"}})
    _core("_sess_owners_backfill")(h)
    assert h.SESS_OWNERS["s1"] == {"h": "old"} and "s2" in h.SESS_OWNERS
    assert "1 sesija" in h._logs[0]


def test_backfill_no_token_noop():
    h = _bf_h(token="")
    assert _core("_sess_owners_backfill")(h) is None
    assert h.SESS_OWNERS == {} and h._saves == []


def test_backfill_nothing_to_do_no_save():
    h = _bf_h(owners={"s1": {}, "s2": {}})
    _core("_sess_owners_backfill")(h)
    assert h._saves == [] and h._logs == []


def test_backfill_error_swallowed():
    h = _bf_h()
    h._sess_owners_save = lambda: 1 / 0
    assert _core("_sess_owners_backfill")(h) is None
