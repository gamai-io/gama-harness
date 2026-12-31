"""Offline characterization tests for gama_ponuda_drop_ctx.ponuda_drop_ctx
and the harness wrapper g._ponuda_drop_ctx."""
import re
import sys
import types

import gama_harness as g
import gama_ponuda_drop_ctx as mod

REC = {"kupac": {"naziv": "ACME"},
       "items": [{"code": "AB12345", "naziv": "Vijak", "qty": 2},
                 {"code": "XY999", "naziv": "Matica", "qty": None},
                 {"code": "", "naziv": "Skip"}]}


def _ns(rec=REC, drop_req=True, execute=None):
    calls = {"log": [], "exec": [], "last": [], "req": []}

    def _req(t):
        calls["req"].append(t)
        return drop_req

    def _last(sid):
        calls["last"].append(sid)
        return rec

    def _exec(c, s, t):
        calls["exec"].append((c, s, t))
        return {"ok": True, "say": "done"} if execute is None else execute

    h = types.SimpleNamespace(
        _cur_sid_now=lambda: "cur", _folda=lambda s: s, _ponuda_drop_req=_req,
        _ponuda_execute=_exec, _ponuda_last_get=_last, _re=re,
        log=lambda *a: calls["log"].append(a))
    h.calls = calls
    return h


def test_gate_false_returns_none():
    h = _ns(drop_req=False)
    assert mod.ponuda_drop_ctx(h, "izbaci 12345") is None
    assert h.calls["last"] == [] and h.calls["exec"] == []


def test_document_keywords_blocked():
    for kw in ("word", "docx", "excel", "xlsx", "dokument", "email", "mejl", "mail", "pdf"):
        h = _ns()
        assert mod.ponuda_drop_ctx(h, "izbaci 12345 u %s" % kw) is None
        assert h.calls["exec"] == []


def test_sid_resolution():
    h = _ns()
    mod.ponuda_drop_ctx(h, "izbaci 12345 iz ponude")
    assert h.calls["last"] == ["cur"]
    h = _ns()
    mod.ponuda_drop_ctx(h, "izbaci 12345 iz ponude", sid="S1")
    assert h.calls["last"] == ["S1"]


def test_execute_success():
    h = _ns()
    r = mod.ponuda_drop_ctx(h, "izbaci 12345 iz ponude", sid="S1")
    assert h.calls["exec"] == [("ACME", "XY999:1", "izbaci 12345 iz ponude")]
    assert r["ok"] is True
    assert r["dropped"] == ["AB12345"]
    assert r["fastpath"] == "ponuda_drop"
    assert r["say"] == "done\n(Iz prethodne ponude izbaceno: AB12345.)"
    assert h.calls["log"][0][0].startswith("PONUDA_DROP_CTX_V1: sid=S1 izbaceno=['AB12345'] ostalo=XY999:1")


def test_execute_failure_keeps_say():
    h = _ns(execute={"ok": False, "say": "bad"})
    r = mod.ponuda_drop_ctx(h, "izbaci 12345 iz ponude")
    assert r["say"] == "bad" and r["dropped"] == ["AB12345"] and r["fastpath"] == "ponuda_drop"


def test_execute_non_dict_passthrough():
    assert mod.ponuda_drop_ctx(_ns(execute="raw"), "izbaci 12345 iz ponude") == "raw"
    assert mod.ponuda_drop_ctx(_ns(execute=["x"]), "izbaci 12345 iz ponude") == ["x"]


def test_exception_logged_returns_none():
    def boom(c, s, t):
        raise RuntimeError("kaboom")
    h = _ns()
    h._ponuda_execute = boom
    assert mod.ponuda_drop_ctx(h, "izbaci 12345 iz ponude") is None
    assert h.calls["log"][-1] == ("PONUDA_DROP_CTX_V1 greska: kaboom", "warn")


def test_no_record_references_last():
    h = _ns(rec=None)
    r = mod.ponuda_drop_ctx(h, "izbaci 12345 iz iste")
    assert r["ok"] is True and r["read_only"] is True and r["steps"] == 0
    assert r["fastpath"] == "ponuda_drop" and r["trajectory"] == []
    assert "no last quote" in r["say"]
    assert h.calls["exec"] == []


def test_no_record_create_or_plain_returns_none():
    assert mod.ponuda_drop_ctx(_ns(rec=None), "napravi novu bez 12345") is None
    assert mod.ponuda_drop_ctx(_ns(rec=None), "izbaci 12345") is None


def test_no_drops_returns_none():
    h = _ns()
    assert mod.ponuda_drop_ctx(h, "izbaci vijak iz ponude") is None
    assert h.calls["exec"] == []


def test_percent_part_skipped():
    assert mod.ponuda_drop_ctx(_ns(), "izbaci 12345% iz ponude") is None


def test_no_match_with_ponuda_word_reports():
    h = _ns()
    r = mod.ponuda_drop_ctx(h, "izbaci 77777 iz ponude")
    assert r["read_only"] is True and r["trajectory"] == []
    assert r["say"] == "The last quote has no item 77777. Nothing was changed."
    assert h.calls["exec"] == []


def test_no_match_without_context_word_none():
    assert mod.ponuda_drop_ctx(_ns(), "izbaci 77777") is None


def test_all_items_dropped_refuses():
    h = _ns()
    r = mod.ponuda_drop_ctx(h, "izbaci 12345, xy999 iz ponude")
    assert r["ok"] is True and r["read_only"] is True
    assert "ne pravim praznu ponudu" in r["say"]
    assert "AB12345, XY999" in r["say"]
    assert h.calls["exec"] == []


def test_match_by_name_and_dedup():
    rec = {"kupac": None, "items": [{"code": "AB12345", "naziv": "Vijak 12345"},
                                    {"code": "ZZ111", "naziv": "x"}]}
    h = _ns(rec=rec)
    r = mod.ponuda_drop_ctx(h, "skini 12345 i 12345 iz ponude")
    assert r["dropped"] == ["AB12345"]
    assert h.calls["exec"][0][:2] == ("", "ZZ111:1")


def test_wrapper_default_and_keyword_sid(monkeypatch):
    seen = []

    def fake(harness, text, sid=None):
        seen.append((harness, text, sid))
        return "R"

    monkeypatch.setattr(g, "_ponuda_drop_ctx_core", fake)
    assert g._ponuda_drop_ctx("t") == "R"
    assert g._ponuda_drop_ctx("t2", sid="S") == "R"
    assert g._ponuda_drop_ctx("t3", "P") == "R"
    assert seen[0][1:] == ("t", None)
    assert seen[1][1:] == ("t2", "S")
    assert seen[2][1:] == ("t3", "P")
    assert seen[0][0] is sys.modules[g.__name__]
