"""Offline characterization tests for gama_sc_try_basic.sc_try_basic and the harness wrapper."""
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_sc_try_basic import sc_try_basic  # noqa: E402


def make_h(code=False, agent_first=False, numeric=True):
    h = types.SimpleNamespace()
    h.calls = []

    def _is_code_task(raw):
        h.calls.append(("code", raw))
        return code

    def _agent_first():
        h.calls.append(("agent_first",))
        return agent_first

    def _sc_numeric_ok(raw):
        h.calls.append(("numeric", raw))
        return numeric

    h._is_code_task = _is_code_task
    h._agent_first = _agent_first
    h._sc_numeric_ok = _sc_numeric_ok
    h._re = re
    return h


def run(raw, **kw):
    return sc_try_basic(make_h(**kw), raw)


# ---------- gates ----------

def test_code_task_returns_none():
    assert run("20% od 150", code=True) is None


def test_agent_first_without_numeric_returns_none():
    assert run("20% od 150", agent_first=True, numeric=False) is None


def test_agent_first_with_numeric_bypass_works():
    r = run("20% od 150", agent_first=True, numeric=True)
    assert r["shortcircuit"] == "pct"


def test_numeric_not_consulted_when_not_agent_first():
    h = make_h(agent_first=False, numeric=False)
    r = sc_try_basic(h, "20% od 150")
    assert r["shortcircuit"] == "pct"
    assert not any(c[0] == "numeric" for c in h.calls)


def test_code_task_short_circuits_before_agent_first():
    h = make_h(code=True)
    assert sc_try_basic(h, "20% od 150") is None
    assert [c[0] for c in h.calls] == ["code"]


def test_dep_exception_returns_none():
    h = make_h()

    def boom(raw):
        raise RuntimeError("x")

    h._is_code_task = boom
    assert sc_try_basic(h, "20% od 150") is None


@pytest.mark.parametrize("raw", [None, "", "   ", "\n"])
def test_empty_returns_none(raw):
    assert run(raw) is None


def test_length_gate():
    ok = "20% od 150" + " " * 0
    assert run(ok) is not None
    long_q = "20% od 150 " + "x" * 200
    assert run(long_q) is None


def test_length_exactly_200_allowed():
    raw = "20% od 150" + "." * 190  # 200 chars; "150." -> still matches
    assert len(raw) == 200
    assert run(raw)["shortcircuit"] == "pct"


@pytest.mark.parametrize("raw", ["-5% od 100", "koliko je 10 - 5", "x -3 eur u km", "-100 km u eur"])
def test_negative_number_gate(raw):
    assert run(raw) is None


def test_hyphen_between_digits_not_negative_but_no_pattern():
    # "5-3" has digit before '-', so gate passes, but nothing matches
    assert run("5-3") is None


@pytest.mark.parametrize("raw", [
    "koji je 20% od 150 i koliko je 10% od 50",
    "what is 20% od 150 a 10% od 50",
    "šta je 20% od 150 te 10% od 50",
    "sta je 20% od 150 i jos nesto",
])
def test_question_gate(raw):
    assert run(raw) is None


def test_question_word_without_conjunction_passes():
    r = run("koliko je 20% od 150")
    assert r["shortcircuit"] == "pct"


# ---------- percent ----------

def test_percent_basic_shape():
    r = run("20% od 150")
    assert r == {"ok": True, "say": "20% od 150 = **30.00** (ukupno: **180.00**)", "shortcircuit": "pct"}


def test_percent_posto_and_procenata():
    assert run("15 posto od 200")["say"] == "15% od 200 = **30.00** (ukupno: **230.00**)"
    assert run("15 procenata od 200")["say"] == "15% od 200 = **30.00** (ukupno: **230.00**)"


def test_percent_comma_decimal_and_rounding_half_up():
    r = run("12,5% od 99")  # 12.375 -> 12.38 ; total 111.375 -> 111.38
    assert r["say"] == "12,5% od 99 = **12.38** (ukupno: **111.38**)"
    r = run("2.5% od 1")  # 0.025 -> 0.03 (HALF_UP), total 1.025 -> 1.03
    assert r["say"] == "2.5% od 1 = **0.03** (ukupno: **1.03**)"


def test_percent_uppercase_lowercased():
    assert run("20% OD 150")["shortcircuit"] == "pct"


def test_percent_embedded_in_sentence():
    assert run("koliko iznosi 20% od 150 danas")["shortcircuit"] == "pct"


def test_percent_without_od_returns_none():
    assert run("20% 150") is None


# ---------- VAT ----------

def test_vat_default_amount():
    r = run("pdv na 100")
    assert r == {"ok": True, "say": "PDV 17% na 100.00 = **17.00** (ukupno 117.00)", "shortcircuit": "pdv_iznos"}


def test_vat_base_is_amount_not_percentage():
    r = run("17% PDV na 250 KM")
    assert r["say"] == "PDV 17% na 250.00 = **42.50** (ukupno 292.50)"
    assert r["shortcircuit"] == "pdv_iznos"


def test_vat_custom_rate_prefix_and_suffix():
    assert run("10% pdv na 200")["say"] == "PDV 10% na 200.00 = **20.00** (ukupno 220.00)"
    assert run("pdv 10% na 200")["say"] == "PDV 10% na 200.00 = **20.00** (ukupno 220.00)"


def test_vat_bez():
    r = run("100 KM bez pdv")
    assert r == {"ok": True, "say": "100.00 bez PDV (17%) = **85.47**", "shortcircuit": "pdv_bez"}


@pytest.mark.parametrize("raw", ["iznos bez pdv 117", "osnovica pdv 117"])
def test_vat_bez_variants(raw):
    r = run(raw)
    assert r["shortcircuit"] == "pdv_bez"
    assert r["say"] == "117.00 bez PDV (17%) = **100.00**"


@pytest.mark.parametrize("raw", ["100 sa pdv", "100 s pdv", "100 + pdv", "100 plus pdv", "ukupno s pdv 100"])
def test_vat_sa(raw):
    r = run(raw)
    assert r == {"ok": True, "say": "100.00 + PDV 17% = **117.00**", "shortcircuit": "pdv_sa"}


def test_vat_comma_amount():
    r = run("pdv na 99,99")
    assert r["say"] == "PDV 17% na 99.99 = **17.00** (ukupno 116.99)"


def test_vat_multiple_distinct_numbers_returns_none():
    assert run("pdv na 100 i 200") is None


def test_vat_no_number_returns_none():
    assert run("koliki je pdv") is None


def test_vat_same_repeated_number_ok():
    assert run("pdv na 100 od 100")["say"].startswith("PDV 17% na 100.00")


def test_vat_percent_pre_empts_pdv_branch():
    # percent branch runs first
    assert run("17% od 100 pdv")["shortcircuit"] == "pct"


# ---------- EUR <-> KM ----------

def test_eur_to_km():
    r = run("100 eur u km")
    assert r == {"ok": True, "say": "100.00 EUR = **195.58 KM** (kurs 1 EUR = 1,95583 KM)", "shortcircuit": "eur_km"}


@pytest.mark.parametrize("raw", ["100 eura na bam", "100 euro u maraka", "100 EUR => KM", "100 eur -> marak"])
def test_eur_to_km_variants(raw):
    assert run(raw)["shortcircuit"] == "eur_km"


def test_eur_euro_sign_and_rounding():
    assert run("5 € u km")["say"] == "5.00 EUR = **9.78 KM** (kurs 1 EUR = 1,95583 KM)"
    assert run("10 eur u km")["say"] == "10.00 EUR = **19.56 KM** (kurs 1 EUR = 1,95583 KM)"


def test_eur_comma_decimal():
    assert run("10,5 eur u km")["say"] == "10.50 EUR = **20.54 KM** (kurs 1 EUR = 1,95583 KM)"


def test_km_to_eur():
    r = run("100 km u eur")
    assert r == {"ok": True, "say": "100.00 KM = **51.13 EUR** (kurs 1 EUR = 1,95583 KM)", "shortcircuit": "km_eur"}


@pytest.mark.parametrize("raw", ["100 bam na eura", "100 maraka u euro", "100 marak => €", "100 KM -> EUR"])
def test_km_to_eur_variants(raw):
    assert run(raw)["shortcircuit"] == "km_eur"


def test_km_eur_roundtrip_value():
    assert run("195.58 km u eur")["say"] == "195.58 KM = **100.00 EUR** (kurs 1 EUR = 1,95583 KM)"


def test_currency_without_connector_returns_none():
    assert run("100 eur km") is None


# ---------- date ----------

DATE_RE = re.compile(r"^Danas je \*\*(ponedjeljak|utorak|srijeda|četvrtak|petak|subota|nedjelja), "
                     r"\d{2}\.\d{2}\.\d{4}\*\*\.$")


@pytest.mark.parametrize("raw", [
    "datum", "dan", "danas datum", "dan danas", "koji je datum", "koji je danas datum",
    "koji je danas dan", "koji je danas datum?", "datum?!", "Koji je danas dan.",
])
def test_date_variants(raw):
    r = run(raw)
    assert r is not None
    assert r["ok"] is True and r["shortcircuit"] == "date"
    assert DATE_RE.match(r["say"]), r["say"]


def test_date_uses_datetime_now(monkeypatch):
    import datetime as real_dt

    class FakeDT(real_dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 3, 7, 10, 0, 0)  # Saturday

    monkeypatch.setattr(real_dt, "datetime", FakeDT)
    assert run("datum")["say"] == "Danas je **subota, 07.03.2026**."


@pytest.mark.parametrize("raw", ["datum sutra", "koji je datum juče", "datum juce", "datum prekosutra"])
def test_relative_dates_return_none(raw):
    assert run(raw) is None


# ---------- unsupported ----------

@pytest.mark.parametrize("raw", [
    "zdravo", "kako si", "napiši pjesmu", "2+2", "koliko je 5 puta 6", "100 usd u km", "koji je grad glavni",
])
def test_unsupported_returns_none(raw):
    assert run(raw) is None


# ---------- wrapper ----------

def test_wrapper_source_delegates():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    assert "from gama_sc_try_basic import sc_try_basic as _sc_try_basic_core" in src
    assert "def _sc_try_basic(raw):" in src
    assert "return _sc_try_basic_core(sys.modules[__name__], raw)" in src


def test_wrapper_forwards_module_and_raw():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    i = src.index("def _sc_try_basic(raw):")
    body = src[i:i + 200].split("\n\n")[0]
    ns = {"sys": sys, "__name__": "fake_harness_mod"}
    seen = {}

    def core(mod, raw):
        seen["mod"], seen["raw"] = mod, raw
        return {"ok": True}

    ns["_sc_try_basic_core"] = core
    fake = types.ModuleType("fake_harness_mod")
    sys.modules["fake_harness_mod"] = fake
    try:
        exec(body, ns)
        assert ns["_sc_try_basic"]("abc") == {"ok": True}
    finally:
        sys.modules.pop("fake_harness_mod", None)
    assert seen == {"mod": fake, "raw": "abc"}
