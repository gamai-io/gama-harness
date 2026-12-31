"""Offline characterization tests for gama_ponuda_execute.ponuda_execute_inner and harness wrapper g._ponuda_execute_inner."""
import os
import re
import types
from decimal import Decimal

import gama_ponuda_execute as pe

OUT_OK = ("FILE PDF: /remote/p.pdf\n"
          "TOTAL UKUPNO: 20.00 KM (bez PDV)\n"
          "TOTAL UKUPNO: 23.40 KM (sa PDV 17%)\n"
          "PONUDA ZAVRSENA")
PDF_OK = "PONUDA 12/2026 Test Kupac ABC1 ukupno"


class _SSH:
    def __init__(self, out=OUT_OK, err="", raises=None):
        self.out, self.err, self.raises, self.calls = out, err, raises, []

    def exec(self, host, cmd, timeout=None):
        self.calls.append((host, cmd, timeout))
        if self.raises:
            raise self.raises
        return {"stdout": self.out, "stderr": self.err}


def _plan_ok(nosyspdv=False, rabat=0):
    item = {"code": "ABC1", "qty": 2, "vpc": "10", "naziv": "Item"}
    if rabat:
        item["rabat"] = rabat
    return {"ok": True,
            "kupac": {"naziv": "Test Kupac", "konto": "2020", "mjesto": "Sarajevo", "nosyspdv": nosyspdv},
            "items": [item]}


def _ns(tmp_path, **ov):
    pdf = tmp_path / "p.pdf"
    pdf.write_bytes(b"x")
    st = {"logs": [], "put": [], "retry": [], "script": [], "pulled": []}

    def _pull(host, path):
        st["pulled"].append((host, path))
        return str(pdf)

    def _execute(*a, **k):
        st["retry"].append((a, k))
        return {"ok": True, "retried": True}

    d = dict(
        SSH=_SSH(),
        _cur_sid_now=lambda: "sid1",
        _f2=lambda v: "%.2f" % v,
        _folda=lambda s: s.lower(),
        _ponuda_dec=lambda v: Decimal(str(v)),
        _ponuda_execute=_execute,
        _ponuda_last_put=lambda *a: st["put"].append(a),
        _ponuda_num=lambda s: Decimal(str(s).replace(",", ".")),
        _ponuda_pdf_text=lambda p: PDF_OK,
        _ponuda_plan=lambda k, s, t: _plan_ok(),
        _ponuda_rabat_pct=lambda t: 0,
        _ponuda_terms=lambda t: ("30 dana", "7 dana"),
        _pull_remote=_pull,
        _re=re,
        _sha256_file=lambda p: "deadbeef",
        log=lambda *a, **k: st["logs"].append(a),
        os=os,
        tool_gama_script=lambda *a, **k: st["script"].append(a) or {"ok": True, "out": OUT_OK, "err": ""},
    )
    d.update(ov)
    ns = types.SimpleNamespace(**d)
    ns.st = st
    return ns


def run(ns, text="", **kw):
    return pe.ponuda_execute_inner(ns, "Test Kupac", "ABC1:2", text, **kw)


def test_plan_not_ok(tmp_path):
    ns = _ns(tmp_path, _ponuda_plan=lambda *a: {"ok": False, "err": "no customer"})
    r = run(ns)
    assert r["ok"] is False and r["fastpath"] == "ponuda-guard"
    assert r["err"] == "no customer" and "no customer" in r["say"]
    assert r["steps"] == 0 and r["trajectory"] == []
    assert ns.SSH.calls == []


def test_success_shape_and_amounts(tmp_path):
    ns = _ns(tmp_path)
    r = run(ns)
    assert r["ok"] is True and r["validated"] is True and r["steps"] == 1
    assert r["fastpath"] == "ponuda"
    assert r["file"] == r["files"][0] == str(tmp_path / "p.pdf")
    assert r["sha256"] == "deadbeef"
    assert r["kupac"] == {"naziv": "Test Kupac", "konto": "2020"}
    assert r["ukupno_bez_pdv"] == 20.0 and r["pdv"] == 3.4 and r["ukupno_sa_pdv"] == 23.4
    assert r["trajectory"] == [{"tool": "ponuda", "args": {"kupac": "Test Kupac", "stavke": "ABC1:2"},
                                "ok": True, "file": r["file"], "sha256": "deadbeef"}]
    assert "**Ponuda 12/2026 — Test Kupac (konto 2020)**" in r["say"]
    assert "Kupac: Test Kupac, Sarajevo" in r["say"]
    assert "ABC1 — Item — 2 × 10.00 = 20.00 KM (bez PDV)" in r["say"]
    assert "PDV 17%: **3.40 KM**" in r["say"] and "SHA256: deadbeef" in r["say"]
    assert ns.st["pulled"] == [("remote1", "/remote/p.pdf")]
    host, cmd, to = ns.SSH.calls[0]
    assert host == "remote1" and to == 150
    assert "--kupac 'Test Kupac'" in cmd and "--pdv 17" in cmd and "--rabat" not in cmd
    assert "'30 dana'" in cmd and "'7 dana'" in cmd
    assert ns.st["script"] == []


def test_last_put_called(tmp_path):
    ns = _ns(tmp_path)
    run(ns)
    sid, cust, items, meta = ns.st["put"][0]
    assert sid == "sid1" and cust == {"naziv": "Test Kupac", "konto": "2020", "mjesto": "Sarajevo"}
    assert meta["pdf"].endswith("p.pdf") and meta["sha256"] == "deadbeef" and meta["num"] == "12/2026"
    assert meta["net"] == 20.0 and meta["gross"] == 23.4 and meta["stavke_raw"] == "ABC1:2"
    assert meta["placanje"] == "30 dana" and meta["isporuka"] == "7 dana" and meta["rabat"] == 0


def test_last_put_failure_ignored(tmp_path):
    def boom(*a):
        raise RuntimeError("x")
    r = run(_ns(tmp_path, _ponuda_last_put=boom))
    assert r["ok"] is True


def test_nosyspdv_zero_vat(tmp_path):
    out = OUT_OK.replace("23.40", "20.00")
    ns = _ns(tmp_path, _ponuda_plan=lambda *a: _plan_ok(nosyspdv=True), SSH=_SSH(out=out))
    r = run(ns)
    assert r["ok"] is True and r["pdv"] == 0.0 and r["ukupno_sa_pdv"] == 20.0
    assert "--pdv 0" in ns.SSH.calls[0][1]
    assert "PDV 0%: **0.00 KM**" in r["say"]


def test_global_rabat(tmp_path):
    out = OUT_OK.replace("20.00 KM (bez", "18.00 KM (bez").replace("23.40", "21.06")
    ns = _ns(tmp_path, _ponuda_rabat_pct=lambda t: 10, SSH=_SSH(out=out))
    r = run(ns, "rabat 10")
    assert r["ok"] is True and r["ukupno_bez_pdv"] == 18.0 and r["pdv"] == 3.06
    assert "--rabat 10" in ns.SSH.calls[0][1]
    assert "Rabat 10% primijenjen." in r["say"]
    assert ns.st["put"][0][3]["rabat"] == 10


def test_item_rabat_from_text_and_stav(tmp_path):
    out = OUT_OK.replace("20.00 KM (bez", "10.00 KM (bez").replace("23.40", "11.70")
    ns = _ns(tmp_path, SSH=_SSH(out=out))
    r = run(ns, "ABC1:2:50")
    assert r["ok"] is True and r["ukupno_bez_pdv"] == 10.0
    assert r["stavke"][0]["rabat"] == 50.0
    assert "ABC1:2:50" in ns.SSH.calls[0][1]
    assert ", rabat 50%" in r["say"]


def test_item_rabat_clamped_and_existing_kept(tmp_path):
    ns = _ns(tmp_path, SSH=None, tool_gama_script=lambda *a, **k: {"ok": True, "out": "FILE PDF: /r/p.pdf", "err": ""})
    r = run(ns, "ABC1:2:150")
    assert r["stavke"][0]["rabat"] == 100.0
    ns2 = _ns(tmp_path, _ponuda_plan=lambda *a: _plan_ok(rabat=5), SSH=None,
              tool_gama_script=lambda *a, **k: {"ok": True, "out": "FILE PDF: /r/p.pdf", "err": ""})
    r2 = run(ns2, "ABC1:2:50")
    assert r2["stavke"][0]["rabat"] == 5


def test_total_mismatch(tmp_path):
    r = run(_ns(tmp_path, SSH=_SSH(out=OUT_OK.replace("20.00", "25.00"))))
    assert r["ok"] is False and r["err"] == "total mismatch"


def test_pdv_mismatch(tmp_path):
    r = run(_ns(tmp_path, SSH=_SSH(out=OUT_OK.replace("23.40", "30.00"))))
    assert r["ok"] is False and r["err"] == "pdv mismatch"


def test_no_totals_in_output_skips_check(tmp_path):
    r = run(_ns(tmp_path, SSH=_SSH(out="FILE PDF: /remote/p.pdf")))
    assert r["ok"] is True


def test_ssh_none_uses_script_fallback(tmp_path):
    ns = _ns(tmp_path, SSH=None)
    r = run(ns)
    assert r["ok"] is True
    args = ns.st["script"][0]
    assert args[0] == "brza_ponuda.py" and args[2] == "workstation"
    assert '--kupac "Test Kupac"' in args[1] and "--desktop" in args[1] and "--pdv 17" in args[1]


def test_ssh_exception_falls_back(tmp_path):
    ns = _ns(tmp_path, SSH=_SSH(raises=RuntimeError("down")))
    r = run(ns)
    assert r["ok"] is True and len(ns.st["script"]) == 1
    assert any("remote1 greska" in a[0] for a in ns.st["logs"])


def test_ssh_unrecognized_output_falls_back(tmp_path):
    ns = _ns(tmp_path, SSH=_SSH(out="nothing useful"))
    run(ns)
    assert len(ns.st["script"]) == 1


def test_script_failure(tmp_path):
    ns = _ns(tmp_path, SSH=None,
             tool_gama_script=lambda *a, **k: {"ok": False, "out": "", "err": "boom"})
    r = run(ns)
    assert r["ok"] is False and r["err"] == "boom" and "boom" in r["say"]
    assert r["fastpath"] == "ponuda" and r["steps"] == 0


def test_script_ok_but_no_marker(tmp_path):
    ns = _ns(tmp_path, SSH=None,
             tool_gama_script=lambda *a, **k: {"ok": True, "out": "garbage", "err": ""})
    r = run(ns)
    assert r["ok"] is False and r["err"] == ""
    assert "garbage" in r["say"]


def test_pdf_not_downloaded(tmp_path):
    for pull in (lambda h, p: None, lambda h, p: str(tmp_path / "missing.pdf")):
        r = run(_ns(tmp_path, _pull_remote=pull))
        assert r["ok"] is False and r["err"] == "PDF not downloaded"


def test_no_pdf_path_in_output(tmp_path):
    ns = _ns(tmp_path, SSH=_SSH(out="PONUDA ZAVRSENA"))
    r = run(ns)
    assert r["err"] == "PDF not downloaded" and ns.st["pulled"] == []


def test_empty_pdf_retries_once(tmp_path):
    ns = _ns(tmp_path, _ponuda_pdf_text=lambda p: "  ")
    r = run(ns, "txt")
    assert r == {"ok": True, "retried": True}
    assert ns.st["retry"] == [(("Test Kupac", "ABC1:2", "txt"), {"_retried": True})]


def test_empty_pdf_after_retry(tmp_path):
    ns = _ns(tmp_path, _ponuda_pdf_text=lambda p: "")
    r = run(ns, _retried=True)
    assert r["ok"] is False and r["err"] == "PDF empty after retry" and ns.st["retry"] == []


def test_wrong_customer(tmp_path):
    r = run(_ns(tmp_path, _ponuda_pdf_text=lambda p: "PONUDA 1/2026 Other Firm ABC1"))
    assert r["ok"] is False and r["err"] == "PDF kupac ne odgovara"


def test_customer_stopwords_ignored(tmp_path):
    plan = _plan_ok()
    plan["kupac"]["naziv"] = "Doo Acme"
    r = run(_ns(tmp_path, _ponuda_plan=lambda *a: plan, _ponuda_pdf_text=lambda p: "PONUDA 1/2026 acme ABC1"))
    assert r["ok"] is True


def test_missing_item(tmp_path):
    r = run(_ns(tmp_path, _ponuda_pdf_text=lambda p: "PONUDA 1/2026 Test Kupac"))
    assert r["ok"] is False and r["err"] == "PDF stavke ne odgovaraju" and "ABC1" in r["say"]


def test_placeholder(tmp_path):
    r = run(_ns(tmp_path, _ponuda_pdf_text=lambda p: PDF_OK + " +387 00 000 000"))
    assert r["ok"] is False and r["err"] == "placeholder podaci firme"
    r = run(_ns(tmp_path, _ponuda_pdf_text=lambda p: PDF_OK + " 2000000000"))
    assert r["err"] == "placeholder podaci firme"


def test_no_number_in_pdf(tmp_path):
    ns = _ns(tmp_path, _ponuda_pdf_text=lambda p: "Test Kupac ABC1")
    r = run(ns)
    assert r["ok"] is True and r["say"].startswith("**Ponuda — Test Kupac")
    assert ns.st["put"][0][3]["num"] == ""


def test_unexpected_exception(tmp_path):
    def boom(*a):
        raise ValueError("kaboom")
    ns = _ns(tmp_path, _ponuda_terms=boom)
    r = run(ns)
    assert r["ok"] is False and r["err"] == "kaboom" and "kaboom" in r["say"]
    assert r["fastpath"] == "ponuda" and r["trajectory"] == []
    assert any("PONUDA_EXEC greska" in a[0] for a in ns.st["logs"])


def test_wrapper_forwarding(monkeypatch):
    import gama_harness as g
    seen = {}

    def fake(h, k, s, text="", _retried=False):
        seen.update(h=h, k=k, s=s, text=text, r=_retried)
        return {"ok": "fwd"}

    monkeypatch.setattr(g, "_ponuda_execute_inner_core", fake)
    assert g._ponuda_execute_inner("a", "b", "t", _retried=True) == {"ok": "fwd"}
    assert seen["h"] is g and (seen["k"], seen["s"], seen["text"], seen["r"]) == ("a", "b", "t", True)
    seen.clear()
    g._ponuda_execute_inner("a", "b")
    assert seen["text"] == "" and seen["r"] is False


def test_outer_wrapper_forwards(monkeypatch):
    import gama_harness as g
    calls = []
    monkeypatch.setattr(g, "_ponuda_execute_inner", lambda *a, **k: calls.append((a, k)) or "R")
    assert g._ponuda_execute("k", "s", "t", _retried=True) == "R"
    assert calls == [(("k", "s", "t"), {"_retried": True})]
