# -*- coding: utf-8 -*-
"""Characterization tests for extracted gama_try_fast_mail_draft (offline, fake harness)."""
import os
import re
import sys
import time as _time
import types

import pytest

import gama_harness as g
import gama_try_fast_mail_draft as mod

ENV_KEYS = ("GAMA_MAIL_DRAFT_LLM", "GAMA_MAIL_DRAFT_HARD", "GAMA_MAIL_DRAFT_TIMEOUT")


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for k in ENV_KEYS:
        monkeypatch.delenv(k, raising=False)


class Clock:
    def __init__(self, start=1000.0, step=0.0):
        self.t = start
        self.step = step

    def time(self):
        v = self.t
        self.t += self.step
        return v


def make_h(off=False, allowed=True, is_req=True, term="acme", cust=None, rec=None,
           llm=(False, "", "", "boom"), valid=(True, "ok"), clock=None, tmp_path=None,
           cur_sid="SID0", write_exc=None, template_exc=None):
    calls = {"log": [], "llm": [], "validate": [], "write": [], "template": [], "polish": [],
             "term": [], "kupac": [], "ponuda": [], "u8": []}

    def log(msg, *a, **k):
        calls["log"].append((msg, a, k))

    def _mail_draft_customer_term(text):
        calls["term"].append(text)
        return term

    def _mail_draft_kupac(t):
        calls["kupac"].append(t)
        return cust

    def _ponuda_last_get(sid):
        calls["ponuda"].append(sid)
        return rec

    def _mail_draft_template(c, r):
        calls["template"].append((c, r))
        if template_exc:
            raise template_exc
        return "TPL[%s|%s]" % ((c or {}).get("naziv"), (r or {}).get("num"))

    def _mail_draft_polish(s):
        calls["polish"].append(s)
        return "P(" + s + ")"

    def _u8(s):
        calls["u8"].append(s)
        return s

    def _mail_llm_once(sys_p, usr_p, timeout=None):
        calls["llm"].append({"sys": sys_p, "usr": usr_p, "timeout": timeout})
        if isinstance(llm, Exception):
            raise llm
        return llm

    def _mail_draft_validate(txt, c, r):
        calls["validate"].append((txt, c, r))
        return valid

    def _mail_draft_write_files(c, r, body):
        calls["write"].append((c, r, body))
        if write_exc:
            raise write_exc
        base = str(tmp_path) if tmp_path is not None else "/tmp"
        return (base + "/d.md", base + "/d.eml", "subj")

    ns = types.SimpleNamespace(
        _biz_fp_allowed=lambda: allowed,
        _cur_sid_now=lambda: cur_sid,
        _fastpath_off=lambda: off,
        _folda=lambda s: s,
        _is_mail_draft_req=lambda t: is_req,
        _mail_draft_customer_term=_mail_draft_customer_term,
        _mail_draft_kupac=_mail_draft_kupac,
        _mail_draft_polish=_mail_draft_polish,
        _mail_draft_template=_mail_draft_template,
        _mail_draft_validate=_mail_draft_validate,
        _mail_draft_write_files=_mail_draft_write_files,
        _mail_llm_once=_mail_llm_once,
        _ponuda_last_get=_ponuda_last_get,
        _u8=_u8,
        log=log,
        os=os,
        re=re,
        time=clock or _time,
    )
    ns.calls = calls
    return ns


def run(h, text="pripremi mail", sid=None):
    return mod.try_fast_mail_draft(h, text, sid=sid)


# ---- gates ----

def test_fastpath_off_returns_none():
    h = make_h(off=True)
    assert run(h) is None
    assert h.calls["term"] == [] and h.calls["llm"] == []


def test_biz_fp_not_allowed_returns_none():
    h = make_h(allowed=False)
    assert run(h) is None
    assert h.calls["write"] == []


def test_not_mail_draft_request_returns_none():
    h = make_h(is_req=False)
    assert run(h) is None
    assert h.calls["term"] == [] and h.calls["ponuda"] == []


# ---- template only (LLM disabled) ----

@pytest.mark.parametrize("val", ["0", "false", "OFF", " no "])
def test_llm_disabled_variants(monkeypatch, tmp_path, val):
    monkeypatch.setenv("GAMA_MAIL_DRAFT_LLM", val)
    h = make_h(tmp_path=tmp_path, cust={"naziv": "ACME d.o.o.", "konto": "1", "mjesto": "X"})
    r = run(h)
    assert h.calls["llm"] == []
    assert r["engine"] == "template" and r["fallback"] is True
    assert r["say"] == "P(TPL[ACME d.o.o.|None])"
    assert h.calls["log"] == []


def test_result_shape_template(monkeypatch, tmp_path):
    monkeypatch.setenv("GAMA_MAIL_DRAFT_LLM", "0")
    h = make_h(tmp_path=tmp_path, term="acme", cust={"naziv": "ACME"})
    r = run(h, sid="S9")
    md, eml = str(tmp_path) + "/d.md", str(tmp_path) + "/d.eml"
    assert r["ok"] is True and r["steps"] == 0
    assert r["fastpath"] == "mail_draft" and r["mail_draft"] is True
    assert r["no_send"] is True and r["sent"] is False
    assert isinstance(r["ms"], int)
    assert r["kupac"] == "ACME" and r["ponuda"] == ""
    assert r["md"] == md and r["eml"] == eml and r["file"] == eml
    assert r["files"] == [eml, md]
    assert r["trajectory"] == [{"tool": "mail_draft", "args": {"kupac": "acme", "sid": "S9"},
                                "ok": True, "engine": "template", "file": eml}]
    assert h.calls["write"][0][2] == r["say"]


def test_file_falls_back_to_md_when_no_eml(monkeypatch):
    monkeypatch.setenv("GAMA_MAIL_DRAFT_LLM", "0")
    h = make_h()
    h._mail_draft_write_files = lambda c, r, b: ("/m.md", "", "s")
    r = run(h)
    assert r["file"] == "/m.md" and r["files"] == ["/m.md"]
    assert r["trajectory"][0]["file"] == "/m.md"


# ---- sid / customer resolution ----

def test_sid_explicit_vs_current(monkeypatch):
    monkeypatch.setenv("GAMA_MAIL_DRAFT_LLM", "0")
    h = make_h(cur_sid="CUR")
    r = run(h, sid="EXP")
    assert h.calls["ponuda"] == ["EXP"] and r["trajectory"][0]["args"]["sid"] == "EXP"
    h = make_h(cur_sid="CUR")
    r = run(h, sid=None)
    assert h.calls["ponuda"] == ["CUR"] and r["trajectory"][0]["args"]["sid"] == "CUR"


def test_no_term_skips_kupac_lookup(monkeypatch):
    monkeypatch.setenv("GAMA_MAIL_DRAFT_LLM", "0")
    h = make_h(term="")
    r = run(h)
    assert h.calls["kupac"] == []
    assert r["kupac"] == "" and r["trajectory"][0]["args"]["kupac"] == ""


def test_rec_without_customer_adopts_rec_kupac(monkeypatch):
    monkeypatch.setenv("GAMA_MAIL_DRAFT_LLM", "0")
    rec = {"num": "P-7", "kupac": {"naziv": "Beta Ltd", "konto": "K5", "mjesto": "Tuzla"}}
    h = make_h(term="", rec=rec)
    r = run(h)
    cust = h.calls["template"][0][0]
    assert cust == {"naziv": "Beta Ltd", "konto": "K5", "mjesto": "Tuzla"}
    assert r["kupac"] == "Beta Ltd" and r["ponuda"] == "P-7"


def test_rec_adopt_missing_konto_mjesto_default_empty(monkeypatch):
    monkeypatch.setenv("GAMA_MAIL_DRAFT_LLM", "0")
    h = make_h(term="", rec={"num": 1, "kupac": {"naziv": "Beta"}})
    run(h)
    assert h.calls["template"][0][0] == {"naziv": "Beta", "konto": "", "mjesto": ""}


def test_rec_matching_customer_kept(monkeypatch):
    monkeypatch.setenv("GAMA_MAIL_DRAFT_LLM", "0")
    rec = {"num": "P-1", "kupac": {"naziv": "ACME Sarajevo"}}
    cust = {"naziv": "Acme d.o.o."}
    h = make_h(cust=cust, rec=rec)
    r = run(h)
    assert h.calls["template"][0] == (cust, rec)
    assert r["ponuda"] == "P-1" and r["kupac"] == "Acme d.o.o."


def test_rec_mismatching_customer_dropped(monkeypatch):
    monkeypatch.setenv("GAMA_MAIL_DRAFT_LLM", "0")
    rec = {"num": "P-1", "kupac": {"naziv": "Zeta"}}
    cust = {"naziv": "Acme d.o.o."}
    h = make_h(cust=cust, rec=rec)
    r = run(h)
    assert h.calls["template"][0] == (cust, None)
    assert r["ponuda"] == ""


def test_rec_without_kupac_name_and_no_customer(monkeypatch):
    monkeypatch.setenv("GAMA_MAIL_DRAFT_LLM", "0")
    rec = {"num": "P-3"}
    h = make_h(term="", rec=rec)
    r = run(h)
    assert h.calls["template"][0] == (None, rec)
    assert r["kupac"] == "" and r["ponuda"] == "P-3"


def test_rec_num_none_ponuda_empty(monkeypatch):
    monkeypatch.setenv("GAMA_MAIL_DRAFT_LLM", "0")
    h = make_h(term="", rec={"num": None, "kupac": {"naziv": "B"}})
    assert run(h)["ponuda"] == ""


# ---- LLM ----

def test_llm_success_valid(tmp_path):
    h = make_h(tmp_path=tmp_path, cust={"naziv": "ACME"},
               llm=(True, "Postovani, tekst", "gpt-x", ""), valid=(True, "ok"))
    r = run(h)
    assert r["engine"] == "litellm:gpt-x" and r["fallback"] is False
    assert r["say"] == "P(Postovani, tekst)"
    assert h.calls["validate"][0][0] == "Postovani, tekst"
    assert h.calls["write"][0][2] == "P(Postovani, tekst)"
    assert h.calls["log"] == []
    assert r["trajectory"][0]["engine"] == "litellm:gpt-x"


def test_llm_success_default_model_name():
    h = make_h(llm=(True, "t", "", ""))
    assert run(h)["engine"] == "litellm:deepseek-flash"


def test_llm_invalid_falls_back_and_logs():
    h = make_h(llm=(True, "bad", "m", ""), valid=(False, "no-greeting"))
    r = run(h)
    assert r["engine"] == "template" and r["fallback"] is True
    assert r["say"].startswith("P(P(TPL") or r["say"].startswith("P(TPL")
    msgs = [m for m, a, k in h.calls["log"]]
    assert len(msgs) == 1
    assert msgs[0].startswith("MAIL_DRAFT_FP_V1 fallback=template err=")
    assert "valid=no-greeting" in msgs[0]


def test_llm_failure_logs_err_truncated_and_llm_fail():
    h = make_h(llm=(False, "", "", "E" * 300))
    r = run(h)
    assert r["engine"] == "template" and r["fallback"] is True
    assert h.calls["validate"] == []
    msg = h.calls["log"][0][0]
    assert "valid=llm-fail" in msg
    assert ("E" * 100) in msg and ("E" * 101) not in msg
    assert re.search(r"ms=\d+$", msg)


def test_llm_failure_none_err():
    h = make_h(llm=(False, "", "", None))
    run(h)
    assert "err= valid=llm-fail" in h.calls["log"][0][0]


def test_llm_exception_returns_error_fallback_dict():
    h = make_h(llm=RuntimeError("net down"))
    r = run(h)
    assert r["ok"] is True and r["engine"] == "template" and r["fallback"] is True
    assert r["trajectory"] == [] and r["mail_draft"] is True and r["no_send"] is True
    assert "sent" not in r and "md" not in r
    assert r["say"] == "P(TPL[None|None])"
    msg, args, kw = h.calls["log"][0]
    assert msg == "MAIL_DRAFT_FP_V1 greska: net down"
    assert args == ("error",)


def test_error_message_truncated_160():
    h = make_h(llm=RuntimeError("x" * 500))
    run(h)
    assert h.calls["log"][0][0] == "MAIL_DRAFT_FP_V1 greska: " + "x" * 160


def test_write_files_exception_gives_fallback():
    h = make_h(write_exc=OSError("disk"), llm=(False, "", "", "e"))
    r = run(h)
    assert r["trajectory"] == [] and r["fallback"] is True
    assert h.calls["log"][-1][0] == "MAIL_DRAFT_FP_V1 greska: disk"


def test_double_failure_returns_none():
    h = make_h(template_exc=ValueError("tpl"))
    assert run(h) is None
    assert h.calls["log"][0][0] == "MAIL_DRAFT_FP_V1 greska: tpl"


# ---- LLM prompt / timeout ----

def test_facts_without_rec():
    h = make_h(llm=(False, "", "", "e"))
    run(h)
    usr = h.calls["llm"][0]["usr"]
    assert "- Kupac: nepoznat" in usr
    assert "Zadnja ponuda" not in usr
    assert usr.startswith("Cinjenice:\n- ")
    assert usr.endswith("Napisi follow-up email (samo tekst).")
    assert "bosanskom" in h.calls["llm"][0]["sys"]


def test_facts_with_rec_items_first_three_and_names():
    rec = {"num": "P-9", "kupac": {"naziv": "Acme"},
           "items": [{"naziv": "A"}, {"code": "C2"}, {"naziv": ""}, {"naziv": "D"}]}
    h = make_h(cust={"naziv": "Acme"}, rec=rec, llm=(False, "", "", "e"))
    run(h)
    usr = h.calls["llm"][0]["usr"]
    assert "- Kupac: Acme" in usr
    assert "- Zadnja ponuda broj: P-9" in usr
    assert "- Stavke iz ponude: A, C2" in usr  # 3rd empty dropped; 4th beyond slice


def test_facts_rec_without_num_or_items():
    h = make_h(term="", rec={"kupac": {"naziv": "Q"}}, llm=(False, "", "", "e"))
    run(h)
    usr = h.calls["llm"][0]["usr"]
    assert "Zadnja ponuda broj: bez broja" in usr
    assert "Stavke iz ponude" not in usr


def test_timeout_default_cap_8():
    h = make_h()
    run(h)
    assert h.calls["llm"][0]["timeout"] == pytest.approx(8.0, abs=0.5)


def test_timeout_env_lower(monkeypatch):
    monkeypatch.setenv("GAMA_MAIL_DRAFT_TIMEOUT", "3")
    h = make_h()
    run(h)
    assert h.calls["llm"][0]["timeout"] == pytest.approx(3.0, abs=0.5)


def test_timeout_bounded_by_hard(monkeypatch):
    monkeypatch.setenv("GAMA_MAIL_DRAFT_HARD", "5")
    h = make_h(clock=Clock(step=0.0))
    run(h)
    # min(8, max(2, 5-0-1)) == 4
    assert h.calls["llm"][0]["timeout"] == pytest.approx(4.0)


def test_timeout_floor_two(monkeypatch):
    monkeypatch.setenv("GAMA_MAIL_DRAFT_HARD", "1")
    h = make_h(clock=Clock(step=0.0))
    run(h)
    assert h.calls["llm"][0]["timeout"] == pytest.approx(2.0)


def test_ms_uses_clock():
    clk = Clock(start=0.0, step=0.5)
    h = make_h(clock=clk, llm=(True, "t", "m", ""))
    r = run(h)
    assert isinstance(r["ms"], int) and r["ms"] >= 500


def test_llm_log_ms_reported():
    clk = Clock(start=0.0, step=1.0)
    h = make_h(clock=clk, llm=(False, "", "", "e"))
    run(h)
    msg = h.calls["log"][0][0]
    assert int(msg.rsplit("ms=", 1)[1]) >= 1000


# ---- wrapper ----

def _wrapper_is_core():
    return getattr(g.try_fast_mail_draft, "__name__", "") == "try_fast_mail_draft"


def test_wrapper_default_sid_none(monkeypatch):
    if not _wrapper_is_core():
        pytest.skip("external profile overrides wrapper")
    seen = {}

    def fake(harness, text, sid=None):
        seen.update(h=harness, text=text, sid=sid)
        return {"ok": True}

    monkeypatch.setattr(g, "try_fast_mail_draft_core", fake)
    assert g.try_fast_mail_draft("T") == {"ok": True}
    assert seen["h"] is sys.modules[g.__name__]
    assert seen["text"] == "T" and seen["sid"] is None


def test_wrapper_forwards_sid_keyword_and_positional(monkeypatch):
    if not _wrapper_is_core():
        pytest.skip("external profile overrides wrapper")
    seen = []

    def fake(harness, text, sid=None):
        seen.append(sid)
        return None

    monkeypatch.setattr(g, "try_fast_mail_draft_core", fake)
    assert g.try_fast_mail_draft("T", sid="A") is None
    g.try_fast_mail_draft("T", "B")
    assert seen == ["A", "B"]
