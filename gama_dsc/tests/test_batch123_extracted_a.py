"""Offline tests for batch 123 group A extractions (gama_harness wrappers -> gama_core packages).

Only temp files / fakes are used: no network, DB, mail or destructive operations.
"""
import inspect
import os
import re
import subprocess
import sys
import threading
import time
import types

import pytest

import gama_harness as g
from gama_core.sessions.sess_files_update import _sess_files_update as c_sess_files
from gama_core.validation.fix_until_green import _fix_until_green as c_fix_green
from gama_core.tools.code_index import _code_index as c_code_index
from gama_core.security.approval_consume import _approval_consume as c_ap_consume
from gama_core.security.approval_record import _approval_record as c_ap_record
from gama_core.business.ponuda_drop_hint import _ponuda_drop_hint as c_ponuda
from gama_core.validation.auto_verify_traj_entry import _auto_verify_traj_entry as c_av_traj
from gama_core.tools.node_tokens import _node_tokens as c_node_tokens
from gama_core.integrations.mail_draft_kupac import _mail_draft_kupac as c_mail_kupac
from gama_core.fastpath.try_fast_baze import try_fast_baze as c_fast_baze
from gama_core.llm.claude_limit_ttl import _claude_limit_ttl as c_ttl
from gama_core.text.fmt_bs_num import _fmt_bs_num as c_fmt
from gama_core.sessions.chat_hist_save import _chat_hist_save as c_hist_save
from gama_core.plugins.plugin_run_killpg import _plugin_run_killpg as c_killpg
from gama_core.tools.lsp_overview_rows import _lsp_overview_rows as c_lsp_rows


def NS(**kw):
    return types.SimpleNamespace(**kw)


def _raiser(exc):
    def f(*a, **k):
        raise exc
    return f


# ---------------------------------------------------------------- wrapper forwarding
WRAPPERS = [
    ("_sess_files_update", "_sess_files_update_core", ("s", "t", {}), {}, ("s", "t", {}), {}),
    ("_fix_until_green", "_fix_until_green_core", ({},), {}, ({},), {}),
    ("_code_index", "_code_index_core", ({},), {}, ({},), {}),
    ("_approval_consume", "_approval_consume_core", ("t", {}, "s"), {}, ("t", {}, "s"), {}),
    ("_approval_record", "_approval_record_core", ("t", {}, "s"), {}, ("t", {}, "s"), {"rule": ""}),
    ("_ponuda_drop_hint", "_ponuda_drop_hint_core", ("t",), {}, ("t",), {"sid": None}),
    ("_auto_verify_traj_entry", "_auto_verify_traj_entry_core", ("p", {}), {}, ("p", {}), {}),
    ("_node_tokens", "_node_tokens_core", ("t",), {}, ("t",), {}),
    ("_mail_draft_kupac", "_mail_draft_kupac_core", ("t",), {}, ("t",), {}),
    ("try_fast_baze", "try_fast_baze_core", ("t",), {}, ("t",), {}),
    ("_claude_limit_ttl", "_claude_limit_ttl_core", ("t",), {}, ("t",), {}),
    ("_fmt_bs_num", "_fmt_bs_num_core", (1,), {}, (1,), {"dec": 2}),
    ("_chat_hist_save", "_chat_hist_save_core", ("s", "t", "a"), {}, ("s", "t", "a"), {}),
    ("_plugin_run_killpg", "_plugin_run_killpg_core", (["x"], "/", {}, "p", 1), {},
     (["x"], "/", {}, "p", 1), {}),
    ("_lsp_overview_rows", "_lsp_overview_rows_core", ("/p",), {}, ("/p",), {}),
]


@pytest.mark.parametrize("name,core,args,kwargs,exp_args,exp_kwargs", WRAPPERS, ids=[w[0] for w in WRAPPERS])
def test_wrapper_forwards_harness_and_defaults(monkeypatch, name, core, args, kwargs, exp_args, exp_kwargs):
    wrapper = getattr(g, name, None)
    if wrapper is None or not hasattr(g, core) or getattr(wrapper, "__name__", "") in ("<lambda>", "_pub_none"):
        pytest.skip("%s gated/absent under the current profile" % name)
    seen = {}

    def rec(h, *a, **k):
        seen["h"], seen["a"], seen["k"] = h, a, k
        return "SENTINEL"

    monkeypatch.setattr(g, core, rec)
    assert wrapper(*args, **kwargs) == "SENTINEL"
    assert seen["h"] is sys.modules[g.__name__]
    assert seen["a"] == exp_args
    assert seen["k"] == exp_kwargs


def test_wrapper_passes_explicit_kwargs(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_fmt_bs_num_core", lambda h, x, **k: seen.update(k, x=x) or "X")
    assert g._fmt_bs_num(5, dec=0) == "X"
    assert seen == {"dec": 0, "x": 5}
    monkeypatch.setattr(g, "_approval_record_core", lambda h, t, a, s, **k: seen.update(k) or "Y")
    assert g._approval_record("t", {}, "s", rule="r") == "Y"
    assert seen["rule"] == "r"
    monkeypatch.setattr(g, "_ponuda_drop_hint_core", lambda h, t, **k: seen.update(k) or "Z")
    assert g._ponuda_drop_hint("t", sid="S") == "Z"
    assert seen["sid"] == "S"


CORE_SIGS = [
    (c_sess_files, ["harness", "sid", "text", "out"], {}),
    (c_fix_green, ["harness", "args"], {}),
    (c_code_index, ["harness", "args"], {}),
    (c_ap_consume, ["harness", "tool", "args", "sid"], {}),
    (c_ap_record, ["harness", "tool", "args", "sid", "rule"], {"rule": ""}),
    (c_ponuda, ["harness", "text", "sid"], {"sid": None}),
    (c_av_traj, ["harness", "proj", "vr"], {}),
    (c_node_tokens, ["harness", "text"], {}),
    (c_mail_kupac, ["harness", "term"], {}),
    (c_fast_baze, ["harness", "text"], {}),
    (c_ttl, ["harness", "text"], {}),
    (c_fmt, ["harness", "x", "dec"], {"dec": 2}),
    (c_hist_save, ["harness", "sid", "text", "say"], {}),
    (c_killpg, ["harness", "cmd", "cwd", "env", "payload", "tmo"], {}),
    (c_lsp_rows, ["harness", "path"], {}),
]


@pytest.mark.parametrize("fn,params,defaults", CORE_SIGS, ids=[c[0].__name__ for c in CORE_SIGS])
def test_core_signature_and_defaults(fn, params, defaults):
    sig = inspect.signature(fn)
    assert list(sig.parameters) == params
    for k, v in defaults.items():
        assert sig.parameters[k].default == v
    for p in params:
        if p not in defaults:
            assert sig.parameters[p].default is inspect.Parameter.empty


# ---------------------------------------------------------------- _sess_files_update
def _sf_h():
    return NS(_SESS_FILES={}, _re=re, os=os)


def test_sess_files_collects_paths_and_dedupes():
    h = _sf_h()
    out = {"trajectory": [
        {"args": {"path": "/a/x.py"}},
        {"args": {"file": "/a/y.py"}, "ok": False},
        {"args": {"path": "rel.py"}},
    ]}
    c_sess_files(h, "s1", "see /b/z.txt and /a/x.py", out)
    # x.py from trajectory, then text matches b/z.txt and a/x.py (moved to end)
    assert h._SESS_FILES["s1"] == ["/b/z.txt", "/a/x.py"]


def test_sess_files_keeps_last_five_and_default_key():
    h = _sf_h()
    text = " ".join("/d/f%d.py" % i for i in range(8))
    c_sess_files(h, None, text, None)
    assert h._SESS_FILES["default"] == ["/d/f%d.py" % i for i in range(3, 8)]


def test_sess_files_no_files_no_entry_and_swallows_errors():
    h = _sf_h()
    c_sess_files(h, "s", "nothing here", {"trajectory": None})
    assert h._SESS_FILES == {}
    c_sess_files(h, "s", "x", {"trajectory": [5]})  # .get on int -> swallowed
    assert h._SESS_FILES == {}


def test_sess_files_bad_harness_eager_attribute_error():
    with pytest.raises(AttributeError):
        c_sess_files(NS(_re=re, os=os), "s", "t", {})


# ---------------------------------------------------------------- _fix_until_green
def test_fix_until_green_uses_gama_coding_and_llm(monkeypatch):
    calls = {}

    def fake_fug(repo, test_cmd=None, llm_call=None, max_iters=3, timeout=300):
        calls.update(repo=repo, test_cmd=test_cmd, max_iters=max_iters, timeout=timeout,
                     r1=llm_call("p"))
        return {"ok": True}

    monkeypatch.setitem(sys.modules, "gama_coding", NS(fix_until_green=fake_fug))
    seen = {}

    def llm_chat(msgs, model=None, timeout=None):
        seen.update(msgs=msgs, model=model, timeout=timeout)
        return {"content": "patch"}

    h = NS(llm_chat=llm_chat)
    assert c_fix_green(h, {"repo": "/r", "test_cmd": "pytest", "model": " m "}) == {"ok": True}
    assert calls["r1"] == "patch" and calls["max_iters"] == 3 and calls["timeout"] == 300
    assert calls["repo"] == "/r" and seen["model"] == "m" and seen["timeout"] == 180


def test_fix_until_green_llm_call_variants(monkeypatch):
    captured = {}

    def fake_fug(repo, **k):
        captured["f"] = k["llm_call"]
        return {"ok": True}

    monkeypatch.setitem(sys.modules, "gama_coding", NS(fix_until_green=fake_fug))
    resp = [{"ok": False, "content": "x"}, "plain", {"text": "tt"}, RuntimeError("boom")]

    def llm_chat(*a, **k):
        r = resp.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    c_fix_green(NS(llm_chat=llm_chat), None)
    f = captured["f"]
    assert [f("a"), f("a"), f("a"), f("a")] == ["", "plain", "tt", ""]


def test_fix_until_green_error_returns_err(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_coding", NS(fix_until_green=_raiser(ValueError("bad thing"))))
    r = c_fix_green(NS(llm_chat=lambda *a, **k: ""), {})
    assert r["ok"] is False and r["err"].startswith("fix_until_green: bad thing")
    monkeypatch.setitem(sys.modules, "gama_coding", NS(fix_until_green=lambda *a, **k: {}))
    assert c_fix_green(NS(llm_chat=None), {"max_iters": "zzz"})["ok"] is False  # int() fails -> err


def test_fix_until_green_bad_harness():
    with pytest.raises(AttributeError):
        c_fix_green(NS(), {})


# ---------------------------------------------------------------- _code_index
def test_code_index_unknown_action_fails():
    r = c_code_index(NS(_default_tool_cwd=lambda: "/tmp"), {"action": "Nope"})
    assert r["ok"] is False and r["err"]


def test_code_index_dispatch_with_fake_module(monkeypatch):
    log = []
    fake = NS(
        index_repo=lambda p, max_files: log.append(("index", p, max_files)) or {"ok": True},
        search=lambda p, q, k, include, exclude, symbol: log.append(("search", p, q, k, symbol)) or {"ok": True},
        stats=lambda db: log.append(("stats", db)) or {"ok": True},
        prune=lambda db, keep_files, max_db_mb: log.append(("prune", db, keep_files, max_db_mb)) or {"ok": True},
    )
    monkeypatch.setitem(sys.modules, "gama_codeindex", fake)
    h = NS(_default_tool_cwd=lambda: "/cwd")
    c_code_index(h, {"action": "index"})
    c_code_index(h, {"query": "foo", "path": "/p", "symbol": "S"})
    c_code_index(h, {"action": "stats", "db": "d"})
    c_code_index(h, {"action": "prune"})
    assert log == [("index", "/cwd", 500), ("search", "/p", "foo", 10, "S"),
                   ("stats", "d"), ("prune", None, 0, 200)]


def test_code_index_module_error_and_bad_harness(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_codeindex", NS(stats=_raiser(RuntimeError("kaput"))))
    r = c_code_index(NS(_default_tool_cwd=lambda: "/"), {"action": "stats"})
    assert r == {"ok": False, "err": "code_index: kaput"}
    with pytest.raises(AttributeError):
        c_code_index(NS(), {})


# ---------------------------------------------------------------- approvals
def _ap_h(enabled=True, ttl=100, now=1000):
    store = {"items": {}}
    h = NS(
        _APPROVALS_LOCK=threading.RLock(),
        _approvals_enabled=lambda: enabled,
        _approvals_hash=lambda tool, args: "H:%s:%s" % (tool, sorted((args or {}).items())),
        _approvals_prune=lambda d, n: d,
        _approvals_read=lambda: store,
        _approvals_write=lambda d: store.update(d),
        _approvals_public=lambda it: dict(it),
        _approvals_ttl=lambda: ttl,
        os=os,
        time=NS(time=lambda: now),
    )
    h.store = store
    return h


def test_approval_record_creates_and_reuses_pending():
    h = _ap_h()
    r1 = c_ap_record(h, "bash", {"a": 1}, "sid", rule="R")
    assert r1["id"].startswith("ap-") and r1["approved"] is False
    assert r1["rule"] == "R" and r1["expires"] == 1100 and r1["sid"] == "sid"
    r2 = c_ap_record(h, "bash", {"a": 1}, "sid")
    assert r2["id"] == r1["id"] and len(h.store["items"]) == 1
    r3 = c_ap_record(h, "bash", {"a": 2}, "sid")
    assert r3["id"] != r1["id"]


def test_approval_record_disabled_or_no_sid():
    assert c_ap_record(_ap_h(enabled=False), "t", {}, "s") is None
    assert c_ap_record(_ap_h(), "t", {}, "") is None
    assert c_ap_record(_ap_h(), "t", {}, None) is None


def test_approval_record_sid_truncated_and_expired_not_reused():
    h = _ap_h()
    r = c_ap_record(h, "t", {}, "x" * 300)
    assert len(r["sid"]) == 200
    h.store["items"][r["id"]]["expires"] = 1000  # boundary: expires == now -> expired
    r2 = c_ap_record(h, "t", {}, "x" * 300)
    assert r2["id"] != r["id"]


def test_approval_consume_flow():
    h = _ap_h()
    assert c_ap_consume(h, "bash", {}, "s") is False  # nothing recorded
    r = c_ap_record(h, "bash", {}, "s")
    assert c_ap_consume(h, "bash", {}, "s") is False  # not approved yet
    h.store["items"][r["id"]]["approved"] = True
    assert c_ap_consume(h, "bash", {}, "other") is False  # other sid
    assert c_ap_consume(h, "other", {}, "s") is False  # other tool
    assert c_ap_consume(h, "bash", {}, "s") is True
    it = h.store["items"][r["id"]]
    assert it["used"] is True and it["used_ts"] == 1000
    assert c_ap_consume(h, "bash", {}, "s") is False  # single use


def test_approval_consume_expired_disabled_and_nosid():
    h = _ap_h()
    r = c_ap_record(h, "t", {}, "s")
    h.store["items"][r["id"]].update(approved=True, expires=1000)
    assert c_ap_consume(h, "t", {}, "s") is False
    assert c_ap_consume(_ap_h(enabled=False), "t", {}, "s") is False
    assert c_ap_consume(h, "t", {}, "") is False


def test_approval_bad_harness():
    with pytest.raises(AttributeError):
        c_ap_consume(NS(), "t", {}, "s")
    with pytest.raises(AttributeError):
        c_ap_record(NS(), "t", {}, "s")


# ---------------------------------------------------------------- _ponuda_drop_hint
def _pd_h(req=True, rec=None):
    return NS(
        _cur_sid_now=lambda: "cur",
        _folda=lambda s: s,
        _ponuda_drop_req=lambda t: req,
        _ponuda_last_get=lambda sid: rec,
        _re=re,
    )


REC = {"items": [{"code": "ABC-123", "naziv": "kabal 3x2"}, {"code": "", "naziv": "nocode 999"},
                 {"code": "XYZ9", "naziv": "vijak m80"}]}


def test_ponuda_hint_true_on_code_and_name_token():
    h = _pd_h(rec=REC)
    assert c_ponuda(h, "ponudu bez abc-123") is True
    assert c_ponuda(h, "izbaci xyz9 iz ponude") is True
    assert c_ponuda(h, "ukloni m80") is True  # in naziv, has digit and >=3 chars


def test_ponuda_hint_false_cases():
    assert c_ponuda(_pd_h(rec=REC), "bez vijak") is False  # no digit token
    assert c_ponuda(_pd_h(rec=REC), "bez 999") is False  # item without code skipped
    assert c_ponuda(_pd_h(rec=REC), "ponudu molim") is False  # no verb
    assert c_ponuda(_pd_h(req=False, rec=REC), "bez abc-123") is False
    assert c_ponuda(_pd_h(rec=None), "bez abc-123") is False
    assert c_ponuda(_pd_h(rec=REC), None) is False


def test_ponuda_hint_sid_and_errors_swallowed():
    seen = []
    h = _pd_h(rec=REC)
    h._ponuda_last_get = lambda sid: seen.append(sid) or REC
    c_ponuda(h, "bez abc-123", sid="given")
    c_ponuda(h, "bez abc-123")
    assert seen == ["given", "cur"]
    h._ponuda_last_get = _raiser(RuntimeError("x"))
    assert c_ponuda(h, "bez abc-123") is False
    with pytest.raises(AttributeError):
        c_ponuda(NS(), "t")


# ---------------------------------------------------------------- _auto_verify_traj_entry
def test_auto_verify_entry_success_variants():
    e = c_av_traj(NS(), "/proj", {"ok": True, "rc": 0, "cmd": ["pytest", "-q"], "out": "3 passed", "ms": 12})
    assert e == {"tool": "test_run", "args": {"cmd": "pytest -q", "cwd": "/proj"}, "ok": True,
                 "rc": 0, "out": "3 passed", "ms": 12, "auto_verified": True}
    e2 = c_av_traj(NS(), None, {"ok": True, "cmd": " make test "})
    assert e2["args"] == {"cmd": "make test", "cwd": ""} and e2["out"] == "" and e2["ms"] is None


@pytest.mark.parametrize("vr", [
    None, "str", [], {"ok": False, "cmd": "x"}, {"ok": 1, "cmd": "x"}, {"ok": True, "rc": 1, "cmd": "x"},
    {"ok": True, "cmd": ""}, {"ok": True, "cmd": "   "}, {"ok": True}, {"ok": True, "cmd": []},
])
def test_auto_verify_entry_negative(vr):
    assert c_av_traj(NS(), "p", vr) is None


# ---------------------------------------------------------------- _node_tokens
def _nt_h():
    return NS(_HOST_PREP_RE=re.compile(r"\b(?:on|in|via)\s+(\S+)", re.I),
              _HOST_STOPWORDS={"the", "it"}, _folda=lambda s: s, _re=re)


def test_node_tokens_filters_hosts():
    h = _nt_h()
    assert c_node_tokens(h, "run on Server1 and via web-01 on server1") == ["server1", "web-01"]
    assert c_node_tokens(h, "edit in test_calc and on foo.py and in /tmp/x.py") == []
    assert c_node_tokens(h, "on it") == []  # stopword
    assert c_node_tokens(h, "on 9host") == []  # must start with letter
    assert c_node_tokens(h, "on a") == []  # too short (min 2 chars)


def test_node_tokens_empty_and_errors():
    h = _nt_h()
    assert c_node_tokens(h, "") == [] and c_node_tokens(h, None) == [] and c_node_tokens(h, "   ") == []
    h._HOST_PREP_RE = None
    assert c_node_tokens(h, "on box") == []  # exception swallowed
    with pytest.raises(AttributeError):
        c_node_tokens(NS(), "t")


# ---------------------------------------------------------------- _mail_draft_kupac
def _mk_h(rows_by_call):
    queries = []

    def local_sql(q, db):
        queries.append((q, db))
        return rows_by_call(q)

    h = NS(_folda=lambda s: s, _local_sql=local_sql, re=re)
    h._mail_draft_kupac = lambda term: c_mail_kupac(h, term)
    h.queries = queries
    return h


def test_mail_kupac_picks_preferred_shortest():
    rows = [["K1 ", "ACME DOO Sarajevo", "Sa", "123"], ["K2", "ACME", " Tz", None], ["K3", "XACME", "M", "1"]]
    h = _mk_h(lambda q: {"rows": rows})
    r = c_mail_kupac(h, "acme")
    assert r == {"konto": "K2", "naziv": "ACME", "mjesto": "Tz", "matbroj": ""}
    assert h.queries[0][1] == "appdb"


def test_mail_kupac_escapes_quote_and_retries_first_word():
    def rows(q):
        return {"rows": [["K", "Bosna Trade", "S", "1"]]} if "'%Bosna%'" in q else {"rows": []}
    h = _mk_h(rows)
    r = c_mail_kupac(h, "Bosna d'o")
    assert r["naziv"] == "Bosna Trade"
    assert "d''o" in h.queries[0][0] and len(h.queries) == 2


def test_mail_kupac_negative():
    assert c_mail_kupac(_mk_h(lambda q: {"rows": []}), "") is None
    assert c_mail_kupac(_mk_h(lambda q: {"rows": []}), None) is None
    assert c_mail_kupac(_mk_h(lambda q: {"rows": []}), "single") is None
    assert c_mail_kupac(_mk_h(lambda q: None), "two words") is None
    assert c_mail_kupac(_mk_h(_raiser(RuntimeError("db"))), "x") is None


def test_mail_kupac_bad_harness():
    with pytest.raises(AttributeError):
        c_mail_kupac(NS(_folda=None, _local_sql=None, re=re), "x")  # lacks _mail_draft_kupac


# ---------------------------------------------------------------- try_fast_baze
def _bz_h(rows=None, biz=True, exc=None):
    logs, calls = [], []

    def mcp_call(name, payload):
        calls.append((name, payload))
        if exc:
            raise exc
        return {"result": {"rows": rows}} if rows is not None else {}

    return NS(_business_signal=lambda t: biz, _folda=lambda s: s, _re=re, log=logs.append,
              mcp_call=mcp_call, logs=logs, calls=calls)


def test_fast_baze_success():
    h = _bz_h(rows=[["master "], ["appdb"], []])
    r = c_fast_baze(h, "Koje sve baze postoje?")
    assert r["ok"] is True and r["engine"] == "db" and r["fastpath"] == "baze"
    assert "**2 baze**" in r["say"] and "- master" in r["say"] and "- appdb" in r["say"]
    assert h.calls[0][0] == "sql" and h.calls[0][1]["db"] == "appdb"


def test_fast_baze_top_level_rows_fallback():
    h = _bz_h()
    h.mcp_call = lambda n, p: {"rows": [["a"]]}
    assert c_fast_baze(h, "popis baza")["say"].startswith("Na SQL serveru postoje **1 baze**")


@pytest.mark.parametrize("text,biz", [
    ("koje baze postoje", False), ("koji je dan", True), ("koje baze su u bazi", True),
    ("podaci iz baze", True), ("baza", True), ("", True), (None, True),
])
def test_fast_baze_gated_out(text, biz):
    h = _bz_h(rows=[["x"]], biz=biz)
    assert c_fast_baze(h, text) is None
    assert h.calls == []


def test_fast_baze_empty_and_error():
    assert c_fast_baze(_bz_h(rows=[]), "koje baze") is None
    h = _bz_h(exc=RuntimeError("net"))
    assert c_fast_baze(h, "koje baze") is None
    assert "try_fast_baze greska: net" in h.logs[0]
    with pytest.raises(AttributeError):
        c_fast_baze(NS(), "x")


# ---------------------------------------------------------------- _claude_limit_ttl
def _ttl_h(now):
    return NS(_re=re, os=os, time=NS(localtime=lambda: time.localtime(now), mktime=time.mktime,
                                      time=lambda: now))


def _local_ts(hour, minute=0):
    lt = time.localtime()
    return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, hour, minute, 0, 0, 0, -1))


def test_ttl_default_and_clamps(monkeypatch):
    h = _ttl_h(_local_ts(10))
    monkeypatch.delenv("GAMA_CLAUDE_LIMIT_TTL", raising=False)
    assert c_ttl(h, "rate limited") == 600.0
    monkeypatch.setenv("GAMA_CLAUDE_LIMIT_TTL", "10")
    assert c_ttl(h, None) == 60.0
    monkeypatch.setenv("GAMA_CLAUDE_LIMIT_TTL", "99999")
    assert c_ttl(h, "") == 3600.0
    monkeypatch.setenv("GAMA_CLAUDE_LIMIT_TTL", "junk")
    assert c_ttl(h, "x") == 600.0


def test_ttl_parses_reset_time(monkeypatch):
    monkeypatch.delenv("GAMA_CLAUDE_LIMIT_TTL", raising=False)
    h = _ttl_h(_local_ts(10))
    assert c_ttl(h, "limit reached, resets 10:30am") == pytest.approx(1830.0)
    assert c_ttl(h, "Resets at 10:30 AM") == pytest.approx(1830.0)
    assert c_ttl(h, "resets 11am") == 3600.0  # 3630 clamped
    assert c_ttl(h, "resets 9am") == 3600.0  # passed -> next day -> clamped
    assert c_ttl(h, "resets 10:00am") == 3600.0  # target <= now -> tomorrow
    assert c_ttl(h, "reset 10:01am") == pytest.approx(90.0)


def test_ttl_pm_and_bad_harness(monkeypatch):
    monkeypatch.delenv("GAMA_CLAUDE_LIMIT_TTL", raising=False)
    h = _ttl_h(_local_ts(13))
    assert c_ttl(h, "resets 1:10pm") == pytest.approx(630.0)
    with pytest.raises(AttributeError):
        c_ttl(NS(), "x")


# ---------------------------------------------------------------- _fmt_bs_num
@pytest.mark.parametrize("x,dec,exp", [
    (1234567.891, 2, "1.234.567,89"),
    (0, 2, "0,00"),
    (999, 2, "999,00"),
    (1000, 2, "1.000,00"),
    (-1234.5, 2, "-1.234,50"),
    (-999.999, 2, "-1.000,00"),
    (1234567, 0, "1.234.567"),
    (12.3456, 3, "12,346"),
    ("1500.5", 1, "1.500,5"),
    (1e6, 2, "1.000.000,00"),
])
def test_fmt_bs_num_values(x, dec, exp):
    assert c_fmt(NS(), x, dec) == exp


def test_fmt_bs_num_default_and_invalid():
    assert c_fmt(NS(), 1234.5) == "1.234,50"
    assert c_fmt(NS(), "abc") == "abc"
    assert c_fmt(NS(), None) == "None"
    assert c_fmt(NS(), 5, "zz") == "5"


# ---------------------------------------------------------------- _chat_hist_save
def _hs_h(utext=None):
    rec, persist = [], []
    return NS(_hist_record=lambda sid, u, s: rec.append((sid, u, s)),
              _hist_user_text=(lambda t: t) if utext is None else utext,
              _sess_persist=lambda: persist.append(1), rec=rec, persist=persist)


def test_hist_save_records_and_persists():
    h = _hs_h()
    c_hist_save(h, "s", "hello", "  world ")
    assert h.rec == [("s", "hello", "world")] and h.persist == [1]


@pytest.mark.parametrize("sid,text,say", [
    ("", "t", "a"), ("  ", "t", "a"), (None, "t", "a"), ("s", "", "a"), ("s", "  ", "a"),
    ("s", "/clear now", "a"), ("s", "  /CLEAR", "a"), ("s", "t", ""), ("s", "t", None), ("s", "t", "  "),
])
def test_hist_save_skips(sid, text, say):
    h = _hs_h()
    c_hist_save(h, sid, text, say)
    assert h.rec == [] and h.persist == []


def test_hist_save_persist_error_swallowed_and_user_text_transform():
    h = _hs_h(utext=lambda t: "U:" + str(t))
    h._sess_persist = _raiser(RuntimeError("disk"))
    c_hist_save(h, "s", "x", "y")
    assert h.rec == [("s", "U:x", "y")]
    h2 = _hs_h()
    h2._hist_record = _raiser(RuntimeError("e"))
    c_hist_save(h2, "s", "x", "y")  # swallowed
    with pytest.raises(AttributeError):
        c_hist_save(NS(), "s", "x", "y")


# ---------------------------------------------------------------- _plugin_run_killpg
def _kp_h():
    return NS(os=os, subprocess=subprocess)


def test_killpg_success_with_stdin(tmp_path):
    code = "import sys;d=sys.stdin.read();print(d.upper());sys.stderr.write('E')"
    rc, out, err = c_killpg(_kp_h(), [sys.executable, "-c", code], str(tmp_path), dict(os.environ), "hello", 20)
    assert rc == 0 and out.strip() == "HELLO" and err == "E"


def test_killpg_nonzero_rc(tmp_path):
    rc, out, err = c_killpg(_kp_h(), [sys.executable, "-c", "import sys;sys.exit(3)"],
                            str(tmp_path), dict(os.environ), "", 20)
    assert rc == 3 and out == ""


def test_killpg_timeout_kills_and_propagates(tmp_path):
    t0 = time.time()
    with pytest.raises(subprocess.TimeoutExpired):
        c_killpg(_kp_h(), [sys.executable, "-c", "import time;time.sleep(30)"],
                 str(tmp_path), dict(os.environ), "", 0.5)
    assert time.time() - t0 < 15


def test_killpg_missing_binary_and_bad_harness(tmp_path):
    with pytest.raises(OSError):
        c_killpg(_kp_h(), ["/nonexistent/binary-xyz"], str(tmp_path), dict(os.environ), "", 1)
    with pytest.raises(AttributeError):
        c_killpg(NS(os=os), ["x"], "/", {}, "", 1)


# ---------------------------------------------------------------- _lsp_overview_rows
def test_lsp_rows_ast(tmp_path):
    p = tmp_path / "m.py"
    p.write_text("class A:\n    def m(self):\n        pass\n\nasync def af():\n    pass\n\ndef f():\n    pass\n")
    rows = c_lsp_rows(NS(_re=re), str(p))
    got = {(r["name"], r["kind"], r["line"]) for r in rows}
    assert got == {("A", "Class", 1), ("m", "Function", 2), ("af", "Function", 5), ("f", "Function", 8)}


def test_lsp_rows_regex_fallback_on_syntax_error(tmp_path):
    p = tmp_path / "bad.py"
    p.write_text("def ok(:\n  x\nclass Z\nfunction foo() {}\nprint(1)\n")
    rows = c_lsp_rows(NS(_re=re), str(p))
    assert [r["line"] for r in rows] == [1, 3, 4]
    assert rows[0]["name"] == "def ok(:" and all(r["kind"] == "Function" for r in rows)


def test_lsp_rows_missing_and_empty(tmp_path):
    assert c_lsp_rows(NS(_re=re), str(tmp_path / "nope.py")) == []
    e = tmp_path / "e.py"
    e.write_text("")
    assert c_lsp_rows(NS(_re=re), str(e)) == []
    with pytest.raises(AttributeError):
        c_lsp_rows(NS(), str(e))
