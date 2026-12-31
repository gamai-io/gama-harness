"""Offline characterization tests for gama_try_fast_ponuda.try_fast_ponuda and the harness wrapper."""
import os
import re
import sys
import unicodedata
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import gama_try_fast_ponuda as mod  # noqa: E402


def _fold(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def make_h(**over):
    logs = []
    calls = {"execute": [], "plan": [], "ctx_items": [], "check": [], "compare": [], "drop": []}

    def execute(kupac, stav, text):
        calls["execute"].append((kupac, stav, text))
        return {"ok": True, "say": "ponuda gotova", "steps": 2}

    def plan(kupac, a, b):
        calls["plan"].append((kupac, a, b))
        return {"ok": True, "kupac": {"naziv": "ACME"}, "items": [{"code": "A1", "qty": 2}, {"code": "B2", "qty": 5}]}

    def ctx_items(sid, qty):
        calls["ctx_items"].append((sid, qty))
        return None

    def check(t):
        calls["check"].append(t)
        return None

    def drop(t, sid):
        calls["drop"].append((t, sid))
        return None

    def compare(t):
        calls["compare"].append(t)
        return None

    ns = dict(
        _PONUDA_NEG=r"(?i)\bnikako\b",
        _biz_fp_allowed=lambda: True,
        _business_signal=lambda t: True,
        _cur_sid_now=lambda: "S1",
        _fastpath_off=lambda: False,
        _folda=_fold,
        _ponuda_context_req=lambda t: False,
        _ponuda_ctx_items=ctx_items,
        _ponuda_drop_ctx=drop,
        _ponuda_execute=execute,
        _ponuda_has_items_hint=lambda t: True,
        _ponuda_last_get=lambda sid: None,
        _ponuda_plan=plan,
        _ponuda_words=lambda s: s,
        _re=re,
        log=lambda msg, lvl="info": logs.append((msg, lvl)),
        try_fast_ponuda_check=check,
        try_fast_ponuda_compare=compare,
    )
    ns.update(over)
    h = SimpleNamespace(**ns)
    h.logs = logs
    h.calls = calls
    return h


# ---- gates ----

def test_neg_returns_none():
    h = make_h()
    assert mod.try_fast_ponuda(h, "nikako ponuda za acme") is None
    assert h.calls["execute"] == []


def test_neg_regex_error_is_swallowed():
    h = make_h(_PONUDA_NEG="(")
    r = mod.try_fast_ponuda(h, "ponuda za acme A1 x2")
    assert r["ok"] is True


def test_business_gate_none():
    h = make_h(_business_signal=lambda t: False)
    assert mod.try_fast_ponuda(h, "ponuda za acme") is None


def test_fastpath_off_none():
    h = make_h(_fastpath_off=lambda: True)
    assert mod.try_fast_ponuda(h, "ponuda za acme") is None


def test_biz_fp_not_allowed_none():
    h = make_h(_biz_fp_allowed=lambda: False)
    assert mod.try_fast_ponuda(h, "ponuda za acme") is None


def test_none_text_goes_to_ask_or_none_without_crash():
    h = make_h(_ponuda_has_items_hint=lambda t: False)
    # str(None) -> "None": no "ponud" -> returns None
    assert mod.try_fast_ponuda(h, None) is None


# ---- early exits in main block ----

@pytest.mark.parametrize("text", [
    "ponuda posla za karijeru",
    "tender ponuda",
])
def test_job_words_none(text):
    assert mod.try_fast_ponuda(make_h(), text) is None


def test_job_words_with_kupac_not_blocked():
    r = mod.try_fast_ponuda(make_h(), "ponuda posla kupac ACME A1 x2")
    assert r is not None and r["ok"] is True


def test_reminder_none():
    assert mod.try_fast_ponuda(make_h(), "podsjeti me na ponudu za acme") is None


def test_mail_with_address_none():
    assert mod.try_fast_ponuda(make_h(), "ponuda za acme posalji na a@b.ba") is None


def test_two_verbs_none():
    assert mod.try_fast_ponuda(make_h(), "napravi i kreiraj ponudu za acme") is None


def test_doc_words_none():
    h = make_h()
    assert mod.try_fast_ponuda(h, "ponuda za acme u wordu docx") is None
    assert h.calls["execute"] == []


def test_moje_podatke_none():
    assert mod.try_fast_ponuda(make_h(), "ponuda na moje podatke") is None


# ---- delegates ----

def test_check_delegate_wins():
    h = make_h(try_fast_ponuda_check=lambda t: {"ok": True, "say": "chk"})
    assert mod.try_fast_ponuda(h, "ponuda za acme")["say"] == "chk"
    assert h.calls["drop"] == [] and h.calls["compare"] == []


def test_drop_ctx_delegate_second():
    h = make_h()
    h._ponuda_drop_ctx = lambda t, sid: {"ok": True, "say": "drop:" + sid}
    assert mod.try_fast_ponuda(h, "ponuda za acme")["say"] == "drop:S1"
    assert h.calls["compare"] == []


def test_compare_delegate_third():
    h = make_h(try_fast_ponuda_compare=lambda t: {"ok": True, "say": "cmp"})
    assert mod.try_fast_ponuda(h, "ponuda za acme")["say"] == "cmp"


# ---- ctx qty block (top) ----

def _last(qty=2):
    return {"kupac": {"naziv": "ACME"}, "items": [{"code": "A1", "qty": qty}]}


def test_qty_ctx_add():
    h = make_h(_ponuda_last_get=lambda sid: _last(2))
    r = mod.try_fast_ponuda(h, "dodaj 3 komada")
    assert r["fastpath"] == "ponuda_qty_ctx"
    assert h.calls["execute"][0][:2] == ("ACME", "A1:5")


def test_qty_ctx_set_total():
    h = make_h(_ponuda_last_get=lambda sid: _last(2))
    r = mod.try_fast_ponuda(h, "ukupno 7 komada")
    assert r["fastpath"] == "ponuda_qty_ctx"
    assert h.calls["execute"][0][1] == "A1:7"


def test_qty_ctx_increment_default():
    h = make_h(_ponuda_last_get=lambda sid: _last(4))
    # "na" + "komad" matches gate; no digits -> qty+1
    r = mod.try_fast_ponuda(h, "povecaj na komad")
    assert r["fastpath"] == "ponuda_qty_ctx"
    assert h.calls["execute"][0][1] == "A1:5"


def test_qty_ctx_execute_not_ok_falls_through():
    h = make_h(_ponuda_last_get=lambda sid: _last(2))
    h._ponuda_execute = lambda k, s, t: {"ok": False, "err": "x"}
    assert mod.try_fast_ponuda(h, "dodaj 3 komada") is None


def test_qty_ctx_multi_items_skipped():
    last = {"kupac": {"naziv": "A"}, "items": [{"code": "A", "qty": 1}, {"code": "B", "qty": 1}]}
    h = make_h(_ponuda_last_get=lambda sid: last)
    assert mod.try_fast_ponuda(h, "dodaj 3 komada") is None
    assert h.calls["execute"] == []


def test_qty_ctx_error_logged_warn():
    def boom(sid):
        raise RuntimeError("kaboom")
    h = make_h(_ponuda_last_get=boom)
    assert mod.try_fast_ponuda(h, "dodaj 3 komada") is None
    assert any("PONUDA_QTY_CTX_V1 greska: kaboom" in m and lvl == "warn" for m, lvl in h.logs)


# ---- no "ponud" branch ----

def test_no_ponuda_qty_override_ctx_executes():
    h = make_h(_ponuda_context_req=lambda t: True)
    h._ponuda_ctx_items = lambda sid, q: ("ACME", "A1:%d" % q)
    r = mod.try_fast_ponuda(h, "stavi 4 kom")
    assert r["ok"] is True
    assert h.calls["execute"][0][:2] == ("ACME", "A1:4")
    assert any(m.startswith("PONUDA_QTY_CTX_V1: sid=S1 kupac=ACME") for m, _ in h.logs)


def test_no_ponuda_ctx_empty_returns_none():
    h = make_h(_ponuda_context_req=lambda t: True)
    assert mod.try_fast_ponuda(h, "stavi 4 kom") is None
    assert h.calls["ctx_items"] == [("S1", 4)]


def test_no_ponuda_no_qty_returns_none():
    assert mod.try_fast_ponuda(make_h(), "daj mi cijenu za acme") is None


def test_ipak_continues():
    h = make_h()
    r = mod.try_fast_ponuda(h, "ipak za acme A1 x2")
    assert r["ok"] is True
    assert h.calls["plan"]


def test_ipak_without_hint_none():
    h = make_h(_ponuda_has_items_hint=lambda t: False)
    assert mod.try_fast_ponuda(h, "ipak za acme") is None


# ---- ponuda main flow ----

def test_context_req_executes_ctx():
    h = make_h(_ponuda_context_req=lambda t: True)
    h._ponuda_ctx_items = lambda sid, q: ("CTXK", "C1:3")
    r = mod.try_fast_ponuda(h, "ponuda isto kao prosli put")
    assert r["ok"] is True
    assert h.calls["execute"][0][:2] == ("CTXK", "C1:3")
    assert any(m.startswith("PONUDA_CTX_V1: sid=S1") for m, _ in h.logs)
    assert h.calls["plan"] == []


def test_context_req_empty_ctx_falls_to_plan_with_last_kupac():
    h = make_h(_ponuda_context_req=lambda t: True,
               _ponuda_last_get=lambda sid: {"kupac": {"naziv": " LASTK "}})
    mod.try_fast_ponuda(h, "ponuda isto A1 x2")
    assert h.calls["plan"][0][0] == "LASTK"


def test_no_items_hint_asks():
    h = make_h(_ponuda_has_items_hint=lambda t: False)
    r = mod.try_fast_ponuda(h, "napravi ponudu")
    assert r["fastpath"] == "ponuda-ask"
    assert r["ok"] is True and r["steps"] == 1
    assert "kupac i stavke" in r["say"]


def test_plan_not_ok_guard():
    h = make_h()
    h._ponuda_plan = lambda k, a, b: {"ok": False, "err": "nema kupca"}
    r = mod.try_fast_ponuda(h, "ponuda za nikog A1")
    assert r == {"ok": False, "say": "Cannot create offer: nema kupca.", "err": "nema kupca",
                 "steps": 0, "fastpath": "ponuda-guard", "trajectory": []}


def test_plan_success_execute_args():
    h = make_h()
    t = "ponuda za ACME A1 x2, B2 x5"
    r = mod.try_fast_ponuda(h, t)
    assert r == {"ok": True, "say": "ponuda gotova", "steps": 2}
    assert h.calls["execute"] == [("ACME", "A1:2|B2:5", t)]
    assert h.calls["plan"] == [("", t, t)]
    assert h.calls["check"] == [t]


def test_istog_kupca_uses_last_kupac():
    h = make_h(_ponuda_last_get=lambda sid: {"kupac": {"naziv": "PREV"}})
    mod.try_fast_ponuda(h, "ponuda za istog kupca A1 x2")
    assert h.calls["plan"][0][0] == "PREV"


def test_mail_without_address_appends_note():
    h = make_h()
    r = mod.try_fast_ponuda(h, "ponuda za acme A1 x2 i posalji mail")
    assert r["mail_pending_address"] is True
    assert r["say"].startswith("ponuda gotova")
    assert "**Mail nije poslan**" in r["say"]


def test_mail_note_skipped_when_not_ok():
    h = make_h()
    h._ponuda_execute = lambda k, s, t: {"ok": False, "say": "x"}
    r = mod.try_fast_ponuda(h, "ponuda za acme A1 x2 i posalji mail")
    assert r == {"ok": False, "say": "x"}


def test_non_dict_execute_result_passthrough():
    h = make_h()
    h._ponuda_execute = lambda k, s, t: None
    assert mod.try_fast_ponuda(h, "ponuda za acme A1 x2") is None


def test_execute_exception_logs_error_returns_none():
    h = make_h()

    def boom(k, s, t):
        raise ValueError("bad")
    h._ponuda_execute = boom
    assert mod.try_fast_ponuda(h, "ponuda za acme A1 x2") is None
    assert ("try_fast_ponuda greska: bad", "error") in h.logs


# ---- wrapper ----

def test_harness_wrapper_forwards(monkeypatch):
    gh = pytest.importorskip("gama_harness")
    if getattr(gh.try_fast_ponuda, "__name__", "") != "try_fast_ponuda":
        pytest.skip("external profile overrides try_fast_ponuda")
    seen = {}

    def fake(harness, text):
        seen["args"] = (harness, text)
        return {"ok": True, "via": "core"}

    monkeypatch.setattr(gh, "try_fast_ponuda_core", fake)
    r = gh.try_fast_ponuda("ponuda x")
    assert r == {"ok": True, "via": "core"}
    assert seen["args"][0] is sys.modules[gh.__name__]
    assert seen["args"][1] == "ponuda x"
