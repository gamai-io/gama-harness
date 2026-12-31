"""Offline characterization tests for gama_session_recap_build.session_recap_build and harness wrapper."""
import re
import types
from collections import deque

import gama_session_recap_build as m
import gama_harness as g


def make_harness(msgs=None, rec=None, logs=None, deque_exc=None, ponuda_exc=None, os_mod=None):
    logs = logs if logs is not None else []

    def sess_deque(sid):
        if deque_exc:
            raise deque_exc
        return deque(msgs or [])

    def ponuda_get(sid):
        if ponuda_exc:
            raise ponuda_exc
        return rec

    fake_os = os_mod or types.SimpleNamespace(path=types.SimpleNamespace(isfile=lambda p: False),
                                              isfile=None)
    if not hasattr(fake_os, "isfile") or fake_os.isfile is None:
        fake_os = types.SimpleNamespace(path=fake_os.path)
    # module calls os.path.isfile
    h = types.SimpleNamespace(_ponuda_last_get=ponuda_get, _re=re, _sess_deque=sess_deque,
                              log=logs.append, os=fake_os)
    h.logs = logs
    return h


def U(t):
    return {"role": "user", "content": t}


def A(t):
    return {"role": "assistant", "content": t}


def say(h, msgs, **kw):
    hh = make_harness(msgs, **kw)
    r = m.session_recap_build(hh, "s1")
    return r, hh


def test_fewer_than_two_users_returns_none():
    assert say(None, [])[0] is None
    assert say(None, [U("x"), A("y")])[0] is None


def test_non_user_roles_ignored_for_count():
    assert say(None, [A("a"), A("b"), U("one")])[0] is None


def test_shape_and_trajectory():
    r, _ = say(None, [U("a"), U("b")])
    assert r["ok"] is True and r["steps"] == 1 and r["engine"] == "recap"
    assert r["fastpath"] == "session_recap" and r["session_steps"] == 2
    assert r["trajectory"] == [{"tool": "session_recap", "args": {"sid": "s1"}, "ok": True}]


def test_no_business_steps_still_has_flow_line():
    r, _ = say(None, [U("a"), U("b")])
    lines = r["say"].split("\n")
    assert lines[0] == "**Rezime sesije (svi ključni koraci):**"
    assert lines[-1] == "- Tok (2 koraka): a → b"


def test_empty_user_contents_only_placeholder():
    r, _ = say(None, [U(""), {"role": "user", "content": None}])
    assert r["say"].endswith("- (u sesiji nema zapisanih poslovnih koraka)")
    assert r["session_steps"] == 2


def test_customer_from_record():
    r, _ = say(None, [U("a"), U("b")], rec={"kupac": {"naziv": "  Acme d.o.o. "}})
    assert "- Kupac: **Acme d.o.o.**" in r["say"]


def test_customer_regex_from_text_and_unicode():
    r, _ = say(None, [U("ponuda za kupca Čačak Trade, molim"), U("ok")])
    assert "- Kupac: **Čačak Trade**" in r["say"]
    r, _ = say(None, [U("kupcu Šumar; hvala"), U("ok")])
    assert "- Kupac: **Šumar**" in r["say"]


def test_customer_regex_requires_uppercase_and_min_len():
    r, _ = say(None, [U("za kupca acme"), U("ok")])
    assert "Kupac" not in r["say"]
    r, _ = say(None, [U("kupac Ab,"), U("ok")])
    assert "Kupac" not in r["say"]


def test_items_from_record_filters_no_code_and_default_qty():
    rec = {"items": [{"code": "AB123", "qty": 3}, {"code": "", "qty": 5}, {"code": "ZZ99"}]}
    r, _ = say(None, [U("a"), U("b")], rec=rec)
    assert "- Artikal/količina: AB123 × 3, ZZ99 × 1" in r["say"]


def test_items_regex_code_then_qty():
    r, _ = say(None, [U("treba ab123 5 kom"), U("x")])
    assert "- Artikal/količina: AB123 × 5" in r["say"]


def test_items_regex_qty_then_code_and_setdefault():
    r, _ = say(None, [U("10 kos od xy77"), U("xy77 2 pcs")])
    # first pattern finds xy77=2, second only setdefault -> stays 2
    assert "XY77 × 2" in r["say"]
    r, _ = say(None, [U("7 komada od cd55")])
    assert r is None  # only one user
    r, _ = say(None, [U("7 komada od cd55"), U("ok")])
    assert "CD55 × 7" in r["say"]


def test_record_items_without_code_falls_back_to_regex():
    r, _ = say(None, [U("QQ12, 4 kom"), U("x")], rec={"items": [{"qty": 1}]})
    assert "QQ12 × 4" in r["say"]


def test_prices_from_text():
    txt = "Ukupno bez PDV: **100,00**\nPDV 17%: 17,00\nUkupno sa PDV: **117,00**"
    r, _ = say(None, [U("a"), U("b"), A(txt)])
    assert "- Cijena: neto **100,00 KM**, PDV 17% **17,00 KM**, ukupno **117,00 KM**" in r["say"]


def test_prices_partial_question_marks():
    r, _ = say(None, [U("a"), U("b"), A("pdv 17%: 5.5")])
    assert "neto **? KM**, PDV 17% **5.5 KM**, ukupno **? KM**" in r["say"]


def test_prices_from_record_including_zero():
    rec = {"net": 0, "pdv": 0, "gross": 0}
    r, _ = say(None, [U("a"), U("b")], rec=rec)
    assert "neto **0 KM**, PDV 17% **0 KM**, ukupno **0 KM**" in r["say"]


def test_record_overrides_text_prices():
    rec = {"net": 1, "pdv": 2, "gross": 3}
    r, _ = say(None, [U("a"), U("b"), A("Ukupno sa PDV: 999")], rec=rec)
    assert "ukupno **3 KM**" in r["say"]


def test_pdf_from_record_exists_flag():
    os_m = types.SimpleNamespace(path=types.SimpleNamespace(isfile=lambda p: p == "/t/p.pdf"))
    r, _ = say(None, [U("a"), U("b")], rec={"pdf": "/t/p.pdf"}, os_mod=os_m)
    assert "- Ponuda PDF: `/t/p.pdf` (postoji)" in r["say"]
    r, _ = say(None, [U("a"), U("b")], rec={"pdf": "/t/q.pdf"}, os_mod=os_m)
    assert "- Ponuda PDF: `/t/q.pdf`\n" in r["say"] + "\n"
    assert "(postoji)" not in r["say"]


def test_pdf_from_text():
    r, _ = say(None, [U("a"), U("b"), A("FILE PDF: /x/o 1.pdf'")])
    # path stops at whitespace
    assert "- Ponuda PDF: `" not in r["say"]
    r, _ = say(None, [U("a"), U("b"), A("PDF: /x/ponuda.pdf gotovo")])
    assert "- Ponuda PDF: `/x/ponuda.pdf`" in r["say"]


def test_word_last_docx_wins():
    os_m = types.SimpleNamespace(path=types.SimpleNamespace(isfile=lambda p: p == "b.DOCX"))
    r, _ = say(None, [U("a.docx"), U("b"), A("saved `b.DOCX`")], os_mod=os_m)
    assert "- Word dokument: `b.DOCX` (postoji)" in r["say"]
    assert "a.docx`" not in r["say"].split("Tok")[0]


def test_word_missing_file():
    r, _ = say(None, [U("a"), U("b"), A("doc.docx")])
    assert "- Word dokument: `doc.docx`" in r["say"]
    assert "(postoji)" not in r["say"]


def test_mail_requires_both_keywords_in_users():
    r, _ = say(None, [U("napravi nacrt"), U("za mail")])
    assert "- Mail nacrt: pripremljen, **nije poslan**" in r["say"]
    r, _ = say(None, [U("Follow-up e-mail"), U("x")])
    assert "Mail nacrt" in r["say"]
    r, _ = say(None, [U("nacrt"), U("x")])
    assert "Mail nacrt" not in r["say"]
    r, _ = say(None, [U("mejl"), U("x")])
    assert "Mail nacrt" not in r["say"]
    r, _ = say(None, [U("x"), U("y"), A("draft mail")])
    assert "Mail nacrt" not in r["say"]


def test_sql_count():
    r, _ = say(None, [U("a"), U("b"), A("Kupaca u appdb: 1234")])
    assert "- SQL/baza: 1234 kupaca u appdb (SQL COUNT)" in r["say"]


def test_steps_truncated_and_whitespace_collapsed():
    long = "x" * 80
    r, _ = say(None, [U("a   \n b"), U(long)])
    flow = r["say"].split("\n")[-1]
    assert flow == "- Tok (2 koraka): a b → " + "x" * 70 + "…"
    r, _ = say(None, [U("y" * 70), U("z")])
    assert "…" not in r["say"]


def test_blank_steps_skipped_in_flow_count():
    r, _ = say(None, [U("   "), U("a"), U("b")])
    assert "Tok (2 koraka): a → b" in r["say"]
    assert r["session_steps"] == 3


def test_line_order():
    rec = {"kupac": {"naziv": "K"}, "items": [{"code": "A1", "qty": 1}], "net": 1, "pdv": 2, "gross": 3,
           "pdf": "p.pdf"}
    r, _ = say(None, [U("nacrt mail docx d.docx"), U("b"), A("Kupaca u appdb: 2 w.docx")], rec=rec)
    keys = [l.split(":")[0] for l in r["say"].split("\n")]
    assert keys == ["**Rezime sesije (svi ključni koraci)", "- Kupac", "- Artikal/količina", "- Cijena",
                    "- Ponuda PDF", "- Word dokument", "- Mail nacrt", "- SQL/baza", "- Tok (2 koraka)"]


def test_none_record_treated_as_empty():
    r, _ = say(None, [U("a"), U("b")], rec=None)
    assert r is not None


def test_sess_deque_exception_returns_none_and_logs():
    r, h = say(None, None, deque_exc=RuntimeError("boom"))
    assert r is None
    assert h.logs == ["SESSION_RECAP_V1 greska: boom"]


def test_error_log_truncated_to_140():
    r, h = say(None, [U("a"), U("b")], ponuda_exc=ValueError("e" * 300))
    assert r is None
    assert h.logs == ["SESSION_RECAP_V1 greska: " + "e" * 140]


def test_malformed_message_logged():
    r, h = say(None, [U("a"), U("b"), "notadict"])
    assert r is None and len(h.logs) == 1


def test_wrapper_forwarding(monkeypatch):
    seen = {}

    def fake(harness, sid):
        seen["a"] = (harness, sid)
        return "R"

    monkeypatch.setattr(g, "_session_recap_build_core", fake)
    assert g._session_recap_build("sidX") == "R"
    assert seen["a"][0] is g and seen["a"][1] == "sidX"
