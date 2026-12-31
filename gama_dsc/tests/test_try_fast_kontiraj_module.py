"""Offline characterization tests for gama_try_fast_kontiraj.try_fast_kontiraj and the harness wrapper."""
import re
import sys
import types
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_kontiraj import try_fast_kontiraj  # noqa: E402


def _folda(s):
    return s


def _ponuda_num(x):
    s = str(x).strip().replace(" ", "")
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    return Decimal(s)


def make_h(signal=True, **over):
    ns = dict(_business_signal=lambda t: signal, _folda=_folda, _ponuda_num=_ponuda_num, _re=re)
    ns.update(over)
    return types.SimpleNamespace(**ns)


def run(text, **kw):
    return try_fast_kontiraj(make_h(**kw), text)


def lines(r):
    return r["say"].split("\n")


# ---------- gate ----------

def test_business_gate_false_returns_none():
    assert run("kontiraj 1000 prodaja", signal=False) is None


def test_business_gate_receives_text():
    seen = []
    try_fast_kontiraj(make_h(_business_signal=lambda t: seen.append(t) or False), "kontiraj 5")
    assert seen == ["kontiraj 5"]


# ---------- intent ----------

@pytest.mark.parametrize("text", ["prodaja 1000 KM", "", None, "koliko je 1000 KM", "zdravo"])
def test_no_intent_none(text):
    assert run(text) is None


@pytest.mark.parametrize("text", ["kontiraj 100", "Kontiranje 100", "proknjiži 100", "proknjizi 100",
                                  "proknjizavanje 100", "KONTIRAJ 100 KM"])
def test_intent_variants(text):
    r = run(text)
    assert r and r["ok"] is True and r["fastpath"] == "kontiraj"


# ---------- amounts ----------

@pytest.mark.parametrize("text,neto", [
    ("kontiraj 1000 km prodaja", 1000.0),
    ("kontiraj 1000 BAM", 1000.0),
    ("kontiraj 250 eur", 250.0),
    ("kontiraj 1.000 KM", 1000.0),
    ("kontiraj 1 000 KM", 1000.0),
    ("kontiraj 1.234.567 KM", 1234567.0),
    ("kontiraj 1.234,50 KM", 1234.5),
    ("kontiraj 1 234,50 KM", 1234.5),
    ("kontiraj 99,5 KM", 99.5),
    ("kontiraj 99.5 KM", 99.5),
    ("kontiraj iznos 500", 500.0),
    ("kontiraj prodaja 500", 500.0),
    ("prodaja 700 kontiraj", 700.0),
])
def test_amount_parsing(text, neto):
    r = run(text)
    assert r["trajectory"][0]["args"]["iznos"] == pytest.approx(neto)


def test_no_amount_none():
    assert run("kontiraj prodaju") is None


def test_zero_amount_none():
    assert run("kontiraj 0 KM") is None


def test_ponuda_num_failure_none():
    def boom(x):
        raise ValueError("x")
    assert run("kontiraj 100", _ponuda_num=boom) is None


def test_folda_exception_none():
    def boom(x):
        raise RuntimeError("x")
    assert run("kontiraj 100", _folda=boom) is None


# ---------- sale / purchase ----------

def test_sale_default_net_1000():
    r = run("kontiraj 1000 prodaja")
    L = lines(r)
    assert L[0] == "**Kontiranje (prodaja, PDV 17% BiH):**"
    assert L[1] == "- Osnovica: **1000.00 KM** | PDV: **170.00 KM** | Ukupno: **1170.00 KM**"
    assert L[2] == "- 2011 Kupci — duguje **1000.00 KM**"
    assert L[3] == "- 6110 Prihodi od prodaje — potrazuje **1000.00 KM**"
    assert L[4] == "- 2011 Kupci — duguje **170.00 KM**"
    assert L[5] == "- 2701 PDV obaveza — potrazuje **170.00 KM**"
    assert L[6] == ""
    assert L[7].startswith("Pretpostavka: iznos je **bez PDV-a**")


def test_no_vrsta_defaults_to_prodaja():
    r = run("kontiraj 100")
    assert r["trajectory"][0]["args"]["vrsta"] == "prodaja"


@pytest.mark.parametrize("word", ["nabavka", "nabavku", "ulazni racun", "kupovina", "troskovi", "troškovi"])
def test_purchase_words(word):
    r = run("kontiraj 1000 KM %s" % word)
    assert r["trajectory"][0]["args"]["vrsta"] == "nabavka"
    L = lines(r)
    assert L[0] == "**Kontiranje (nabavka, PDV 17% BiH):**"
    assert "- 6500 Nabavna vrijednost — duguje **1000.00 KM**" in L
    assert "- 2201 Dobavljaci — potrazuje **1000.00 KM**" in L
    assert "- 2700 PDV u ulaznim racunima — duguje **170.00 KM**" in L
    assert "- 2201 Dobavljaci — potrazuje **170.00 KM**" in L
    assert not any("2011" in x for x in L)


# ---------- VAT rates / bruto ----------

def test_bruto_sa_pdv():
    r = run("kontiraj 1170 KM sa pdv prodaja")
    L = lines(r)
    assert L[1] == "- Osnovica: **1000.00 KM** | PDV: **170.00 KM** | Ukupno: **1170.00 KM**"
    assert not any(x.startswith("Pretpostavka") for x in L)
    assert r["trajectory"][0]["args"]["iznos"] == pytest.approx(1000.0)


@pytest.mark.parametrize("kw", ["bruto", "ukupno sa"])
def test_bruto_keywords(kw):
    r = run("kontiraj 1170 KM %s" % kw)
    assert "Pretpostavka" not in r["say"]


def test_rate_pdv_stopa_percent():
    r = run("kontiraj 1000 KM pdv stopa 10%")
    assert "PDV 10% BiH" in r["say"]
    assert "PDV: **100.00 KM**" in r["say"]


def test_rate_pdv_percent_direct():
    r = run("kontiraj 1000 KM pdv 5%")
    assert "PDV 5% BiH" in r["say"]


def test_rate_percent_before_pdv():
    r = run("kontiraj 1000 KM 7% pdv")
    assert "PDV 7% BiH" in r["say"]
    assert "PDV: **70.00 KM**" in r["say"]


@pytest.mark.parametrize("w", ["oslobodjeno", "oslobođeno", "nulti"])
def test_zero_rate(w):
    r = run("kontiraj 1000 KM " + w)
    L = lines(r)
    assert L[0] == "**Kontiranje (prodaja, PDV 0% BiH):**"
    assert not any("2701" in x for x in L)
    assert sum("2011" in x for x in L) == 1


def test_zero_rate_purchase_skips_vat_lines():
    r = run("kontiraj 1000 KM nabavka nulti")
    L = lines(r)
    assert not any("2700" in x for x in L)
    assert sum("2201" in x for x in L) == 1


def test_bruto_with_rate_rounding():
    r = run("kontiraj 100 KM bruto pdv 17%")
    assert "Osnovica: **85.47 KM** | PDV: **14.53 KM** | Ukupno: **100.00 KM**" in r["say"]


def test_rounding_net_amount():
    r = run("kontiraj 33,33 KM")
    assert "PDV: **5.67 KM**" in r["say"]


# ---------- shape ----------

def test_result_shape():
    r = run("kontiraj 1000 KM")
    assert set(r) == {"ok", "say", "steps", "fastpath", "trajectory"}
    assert r["steps"] == 1
    assert r["trajectory"] == [{"tool": "kontiraj", "args": {"iznos": 1000.0, "vrsta": "prodaja"}, "ok": True}]


# ---------- wrapper ----------

def test_wrapper_source_delegates():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    assert "from gama_try_fast_kontiraj import try_fast_kontiraj as try_fast_kontiraj_core" in src
    assert ("def try_fast_kontiraj(text):\n"
            "    return try_fast_kontiraj_core(sys.modules[__name__], text)") in src


def test_wrapper_forwarding_behaviour():
    h = make_h()
    mod = types.ModuleType("fake_harness_kontiraj")
    mod.__dict__.update(vars(h))
    mod.sys = sys
    mod.try_fast_kontiraj_core = try_fast_kontiraj
    exec("def try_fast_kontiraj(text):\n    return try_fast_kontiraj_core(sys.modules[__name__], text)\n",
         mod.__dict__)
    sys.modules[mod.__name__] = mod
    try:
        r = mod.try_fast_kontiraj("kontiraj 1000 KM")
        assert r["fastpath"] == "kontiraj" and r["ok"] is True
        assert mod.try_fast_kontiraj("zdravo") is None
        mod._business_signal = lambda t: False
        assert mod.try_fast_kontiraj("kontiraj 1000 KM") is None
    finally:
        sys.modules.pop(mod.__name__, None)
